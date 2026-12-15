"""
HukukMind — FastAPI Sunucusu v4.0
==================================
RAG destekli Türk hukuku asistanı: semantic routing, PostgreSQL sohbet belleği
ve SSE token akışı.

Endpoint'ler:
    POST   /chat                        → RAG + bellek + SSE token akışı
    POST   /ask                         → Tek seferlik soru (SemanticRouter)
    POST   /retrieve                    → LLM'siz retrieval
    GET    /sessions                    → Oturum listesi
    GET    /sessions/{id}/history       → Oturum geçmişi
    PUT    /sessions/{id}               → Oturum başlığını güncelle (upsert)
    DELETE /sessions/{id}               → Oturumu ve geçmişini sil
    GET    /health                      → Readiness kontrolü
    GET    /stats                       → Vektör deposu istatistikleri

Kurulum ve yapılandırma için .env.example ve README'ye bakın.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Optional

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from langchain_core.messages import AIMessage, HumanMessage
from pydantic import BaseModel, Field
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from slowapi.util import get_remote_address
from sqlalchemy.orm import Session

import chat_service
from case_index import case_counts
from config import settings
from database import (
    ChatSession,
    create_message_tables,
    create_pool,
    get_db,
    get_or_create_session,
    history_append,
    history_clear,
    history_messages,
    init_db,
    ping,
)
from logging_config import request_id_var, setup_logging
from retrieval import count_chunks, docs_to_source_dicts, docs_to_citations, get_vectorstore, search
from semantic_router import SemanticRouter, is_contract_review

setup_logging(settings.log_level, settings.log_json)
logger = logging.getLogger("server")

SESSION_ID_PATTERN = r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"


# ──────────────────────────────────────────────────────────────────────────
# Şemalar
# ──────────────────────────────────────────────────────────────────────────
class ChatRequest(BaseModel):
    session_id: str = Field(
        default_factory=lambda: str(uuid.uuid4()),
        description="Oturum kimliği (UUID). Verilmezse üretilir.",
        # Büyük harfli UUID'ler de kabul edilir (eskiden 422 dönüyordu).
        pattern=SESSION_ID_PATTERN,
    )
    user_message: str = Field(
        ..., min_length=1, max_length=settings.max_message_length, description="Kullanıcı mesajı"
    )
    title: Optional[str] = Field(
        None, max_length=settings.max_title_length,
        description="Oturumun ilk mesajından üretilen başlık (yalnızca oturum yeniyse yazılır).",
    )


class QuestionRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=settings.max_message_length)
    source: Optional[str] = Field(None, description="Filtre: 'Anayasa' veya 'Yargı Kararları'")
    top_k: int = Field(settings.retriever_k, ge=1, le=20)


class SourceDoc(BaseModel):
    content: str
    source: str
    doc_type: str
    score: Optional[float] = None
    metadata: dict[str, Any]


class AnswerResponse(BaseModel):
    question: str
    answer: str
    intent: str
    sources: list[SourceDoc]
    model_used: str
    fallback_used: bool
    duration_ms: int


class RetrieveResponse(BaseModel):
    question: str
    results: list[SourceDoc]
    duration_ms: int


class StatsResponse(BaseModel):
    total_chunks: int
    vector_chunks: int
    case_documents: int
    case_chunks: int
    collection_name: str
    persist_directory: str
    embedding_model: str


class SessionInfo(BaseModel):
    session_id: str
    title: Optional[str]
    created_at: str
    last_active: str


class SessionUpdateRequest(BaseModel):
    # max_length YOKTU: 256+ karakterlik başlık DB kolonunu taşırıp 500 veriyordu.
    title: Optional[str] = Field(None, max_length=settings.max_title_length)


class Citation(BaseModel):
    law_article_ref: str
    article_title: str
    article_text: str
    source_url: str | None = None


class MessageInfo(BaseModel):
    type: str
    content: str
    citations: list[Citation] = Field(default_factory=list)


# ──────────────────────────────────────────────────────────────────────────
# Uygulama durumu (global değişkenler yerine app.state)
# ──────────────────────────────────────────────────────────────────────────
def get_router(request: Request) -> SemanticRouter:
    router = getattr(request.app.state, "router", None)
    if router is None:
        raise HTTPException(status_code=503, detail="Semantic router hazır değil.")
    return router


def get_pool(request: Request):
    pool = getattr(request.app.state, "pool", None)
    if pool is None:
        raise HTTPException(status_code=503, detail="Veritabanı havuzu hazır değil.")
    return pool


# ──────────────────────────────────────────────────────────────────────────
# Lifespan
# ──────────────────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Açılış adımları tek tek try/except ile sarılı: eskiden PostgreSQL kapalıysa
    sunucu ham traceback ile çöküyor ve hangi adımda patladığı belli olmuyordu.
    """
    app.state.pool = None
    app.state.router = None
    app.state.ready = False

    try:
        settings.require_gemini_key()
    except RuntimeError as exc:
        logger.error("Yapılandırma hatası: %s", exc)
        raise

    # 1. PostgreSQL
    try:
        logger.info("PostgreSQL hazırlanıyor...")
        await run_in_threadpool(init_db)
        pool = create_pool()
        await run_in_threadpool(pool.open, True, 15)  # wait=True, timeout=15
        await run_in_threadpool(create_message_tables, pool)
        app.state.pool = pool
        logger.info("PostgreSQL hazır (sohbet belleği aktif).")
    except Exception as exc:
        logger.error(
            "PostgreSQL'e bağlanılamadı (%s). DATABASE_URL doğru mu ve sunucu çalışıyor mu? "
            "Geliştirmede: npm run dev:db",
            exc,
        )
        raise

    # 2. Embedding modeli + vektör deposu
    try:
        logger.info("Embedding modeli ve vektör deposu yükleniyor...")
        vectorstore = await run_in_threadpool(get_vectorstore)
        chunk_count = await run_in_threadpool(count_chunks, vectorstore)
        if chunk_count == 0:
            logger.warning(
                "Vektör deposu BOŞ (%s). RAG yanıtları kaynaksız kalır — "
                "`python ingest.py` çalıştırın.",
                settings.chroma_persist_dir,
            )
        else:
            logger.info("Vektör deposu hazır — %d chunk.", chunk_count)
        if settings.case_index_enabled:
            cases, parts = await run_in_threadpool(case_counts)
            if cases:
                logger.info("Karar araması hazır: %d metin, %d kesit.", cases, parts)
            else:
                logger.warning("Ek karar indeksi bulunamadı. Kurulum: python ingest.py --cases-only")
    except Exception as exc:
        logger.error("Vektör deposu yüklenemedi (%s): %s", settings.chroma_persist_dir, exc)
        raise

    # 3. Semantic Router (paylaşılan retrieval'i kullanır, ikinci model yüklemez)
    try:
        app.state.router = await run_in_threadpool(SemanticRouter)
    except Exception as exc:
        logger.error("Semantic Router kurulamadı: %s", exc)
        raise

    app.state.ready = True
    logger.info("Sunucu yayında (ortam: %s).", settings.environment)

    try:
        yield
    finally:
        app.state.ready = False
        if app.state.pool is not None:
            await run_in_threadpool(app.state.pool.close)
        logger.info("Sunucu kapatıldı.")


# ──────────────────────────────────────────────────────────────────────────
# Uygulama
# ──────────────────────────────────────────────────────────────────────────
limiter = Limiter(key_func=get_remote_address, default_limits=[settings.rate_limit_default])

app = FastAPI(
    title="HukukMind Legal RAG API",
    description="Semantic routing, PostgreSQL sohbet belleği ve SSE akışı ile "
                "RAG tabanlı Türk hukuku asistanı.",
    version="4.0.0",
    lifespan=lifespan,
    # Üretimde interaktif dokümanları kapat.
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None,
)
app.state.limiter = limiter
# Middleware olmadan `default_limits` yalnızca dekore edilmiş rotalara uygulanır;
# bu olmadan /retrieve, /sessions gibi uçlar limitsiz kalıyordu.
app.add_middleware(SlowAPIMiddleware)

# CORS: `allow_origins=["*"]` + `allow_credentials=True` spec'e aykırıydı ve
# kimlik doğrulama eklendiğinde doğrudan veri sızıntısı vektörü olurdu.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)


@app.middleware("http")
async def request_context(request: Request, call_next):
    """Her isteğe korelasyon kimliği atar, süresini loglar, güvenlik başlıkları ekler."""
    request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
    token = request_id_var.set(request_id)
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        logger.exception("İşlenmeyen hata: %s %s", request.method, request.url.path)
        raise
    finally:
        request_id_var.reset(token)

    duration_ms = int((time.perf_counter() - started) * 1000)
    logger.info(
        "%s %s → %d (%dms)", request.method, request.url.path, response.status_code, duration_ms
    )

    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    if settings.is_production:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


# ──────────────────────────────────────────────────────────────────────────
# Hata yönetimi — iç detaylar istemciye sızmaz, loga gider
# ──────────────────────────────────────────────────────────────────────────
def _client_error(message: str, exc: BaseException | None = None) -> str:
    """Geliştirmede detay, üretimde genel mesaj."""
    if settings.expose_error_details and exc is not None:
        return f"{message} ({type(exc).__name__}: {exc})"
    return message


@app.exception_handler(RateLimitExceeded)
def rate_limit_handler(request: Request, exc: RateLimitExceeded):
    # Bilerek senkron: SlowAPIMiddleware coroutine handler'ları çağıramadığı
    # için async tanımlanırsa kendi İngilizce varsayılan yanıtına düşüyor.
    logger.warning("Hız limiti aşıldı: %s %s", request.client.host if request.client else "?", request.url.path)
    return JSONResponse(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        content={"detail": "Çok fazla istek gönderdiniz. Lütfen biraz bekleyip tekrar deneyin."},
    )


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    logger.info("Geçersiz istek: %s %s → %s", request.method, request.url.path, exc.errors())
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={"detail": "İstek doğrulanamadı. Alan sınırlarını kontrol edin."},
    )


@app.exception_handler(Exception)
async def unhandled_handler(request: Request, exc: Exception):
    logger.exception("Beklenmeyen hata: %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "detail": _client_error("Sunucuda beklenmeyen bir hata oluştu.", exc),
            "request_id": request_id_var.get(),
        },
    )


# ──────────────────────────────────────────────────────────────────────────
# POST /chat — RAG + bellek + SSE
# ──────────────────────────────────────────────────────────────────────────
def _sse(payload: dict[str, Any]) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


@app.post("/chat")
@limiter.limit(settings.rate_limit_chat)
async def chat(request: Request, req: ChatRequest, db: Session = Depends(get_db)):
    """
    Sohbet: retrieval + oturum belleği + token akışı.

    SSE olayları:
        {"type":"sources","citations":[...]}      — yanıttan önce, atıf kartları
        {"type":"token","token":"...","done":false}
        {"type":"done","done":true,"session_id":"..."}
        {"type":"error","error":"...","done":true}
    """
    pool = get_pool(request)

    # Oturum satırını (varsa başlığıyla) oluştur — senkron ORM threadpool'da.
    await run_in_threadpool(get_or_create_session, db, req.session_id, req.title)

    async def event_generator() -> AsyncIterator[str]:
        answer_parts: list[str] = []
        try:
            # 1. Retrieval (CPU-bound embedding → threadpool)
            review = is_contract_review(req.user_message)
            scored = await run_in_threadpool(search, req.user_message, contract_review=review)
            context, docs = chat_service.build_context(scored)

            citations = docs_to_citations(docs)
            if citations:
                yield _sse({"type": "sources", "citations": citations})
            else:
                logger.info("Eşiği geçen kaynak bulunamadı — kaynaksız mod.")

            # 2. Geçmişi oku
            past_messages = await run_in_threadpool(history_messages, pool, req.session_id)
            messages = chat_service.build_messages(
                req.user_message, past_messages, context, contract_review=review
            )

            # 3. Yanıtı akıt
            async for token in chat_service.stream_tokens(messages):
                answer_parts.append(token)
                yield _sse({"type": "token", "token": token, "done": False})

            # 4. Belleğe yaz (yalnızca bir yanıt üretebildiysek)
            answer = "".join(answer_parts)
            if answer.strip():
                await run_in_threadpool(
                    history_append,
                    pool,
                    req.session_id,
                    [
                        HumanMessage(content=req.user_message),
                        # Aynı JSON mesajında, gösterilen sırayı ve metni aynen koru.
                        AIMessage(content=answer, response_metadata={"hukukmind_citations": citations}),
                    ],
                )

            yield _sse({"type": "done", "token": "", "done": True, "session_id": req.session_id})

        except asyncio.CancelledError:
            # İstemci bağlantıyı kapattı (ör. "Durdur"). Sessizce bitir.
            logger.info("Akış istemci tarafından iptal edildi (oturum %s).", req.session_id)
            raise
        except Exception as exc:
            logger.exception("Akış hatası (oturum %s)", req.session_id)
            yield _sse({
                "type": "error",
                "error": _client_error("Yanıt üretilirken bir hata oluştu.", exc),
                "done": True,
            })

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# ──────────────────────────────────────────────────────────────────────────
# Oturum yönetimi
# ──────────────────────────────────────────────────────────────────────────
@app.get("/sessions", response_model=list[SessionInfo])
def list_sessions(db: Session = Depends(get_db)):
    """Tüm oturumlar, son aktifliğe göre sıralı. (Senkron endpoint → threadpool.)"""
    sessions = db.query(ChatSession).order_by(ChatSession.last_active.desc()).all()
    return [
        SessionInfo(
            session_id=s.session_id,
            title=s.title,
            created_at=s.created_at.isoformat(),
            last_active=s.last_active.isoformat(),
        )
        for s in sessions
    ]


@app.get("/sessions/{session_id}/history", response_model=list[MessageInfo])
async def get_history(request: Request, session_id: str):
    """Bir oturumun tüm mesaj geçmişi."""
    pool = get_pool(request)
    messages = await run_in_threadpool(history_messages, pool, session_id)
    return [
        MessageInfo(
            type=msg.type,
            content=str(msg.content),
            citations=msg.response_metadata.get("hukukmind_citations", []) if msg.type == "ai" else [],
        )
        for msg in messages
    ]


@app.delete("/sessions/{session_id}")
async def delete_session(request: Request, session_id: str, db: Session = Depends(get_db)):
    """Oturumu ve mesaj geçmişini siler."""
    pool = get_pool(request)
    await run_in_threadpool(history_clear, pool, session_id)

    def _delete_metadata() -> bool:
        session = db.query(ChatSession).filter_by(session_id=session_id).first()
        if session is None:
            return False
        db.delete(session)
        db.commit()
        return True

    await run_in_threadpool(_delete_metadata)
    return {"status": "deleted", "session_id": session_id}


@app.put("/sessions/{session_id}")
def update_session(session_id: str, req: SessionUpdateRequest, db: Session = Depends(get_db)):
    """
    Oturum başlığını günceller; oturum satırı henüz yoksa oluşturur (upsert).

    Eskiden 404 dönüyordu: frontend başlığı ilk mesajla birlikte gönderiyor,
    ama oturum satırı ancak POST /chat sırasında oluşuyordu → başlıklar hiçbir
    zaman kalıcı olmuyordu.
    """
    session = get_or_create_session(db, session_id, req.title)
    if req.title is not None and session.title != req.title:
        session.title = req.title.strip()[: settings.max_title_length]
        db.commit()
    return {"status": "updated", "session_id": session_id, "title": session.title}


# ──────────────────────────────────────────────────────────────────────────
# POST /ask — tek seferlik, router üzerinden
# ──────────────────────────────────────────────────────────────────────────
@app.post("/ask", response_model=AnswerResponse)
@limiter.limit(settings.rate_limit_chat)
async def ask(request: Request, req: QuestionRequest):
    """Bellek olmadan tek seferlik hukuki soru. Sohbet için /chat tercih edin."""
    router = get_router(request)
    try:
        # Senkron LLM/retrieval zinciri → threadpool (event loop bloke olmasın).
        result = await run_in_threadpool(router.route, req.question, req.source)
    except Exception as exc:
        logger.exception("Router hatası")
        raise HTTPException(
            status_code=502, detail=_client_error("Yanıt üretilemedi.", exc)
        ) from exc

    return AnswerResponse(
        question=result.question,
        answer=result.answer,
        intent=result.intent,
        sources=[SourceDoc(**s) for s in result.sources],
        model_used=result.model_used,
        fallback_used=result.fallback_used,
        duration_ms=result.duration_ms,
    )


# ──────────────────────────────────────────────────────────────────────────
# POST /retrieve — yalnızca retrieval
# ──────────────────────────────────────────────────────────────────────────
@app.post("/retrieve", response_model=RetrieveResponse)
async def retrieve(request: Request, req: QuestionRequest):
    """LLM çağırmadan ilgili chunk'ları döndürür."""
    start = time.perf_counter()
    try:
        scored = await run_in_threadpool(search, req.question, req.top_k, req.source)
    except Exception as exc:
        logger.exception("Retrieval hatası")
        raise HTTPException(
            status_code=503, detail=_client_error("Arama yapılamadı.", exc)
        ) from exc

    return RetrieveResponse(
        question=req.question,
        results=[SourceDoc(**s) for s in docs_to_source_dicts(scored)],
        duration_ms=int((time.perf_counter() - start) * 1000),
    )


# ──────────────────────────────────────────────────────────────────────────
# Servis endpoint'leri
# ──────────────────────────────────────────────────────────────────────────
@app.get("/health")
@limiter.exempt  # izleme/uptime kontrolleri hız limitine takılmasın
async def health(request: Request):
    """
    Gerçek readiness kontrolü: vektör deposu + veritabanı canlı mı?
    Bileşenlerden biri düşükse 503 döner (eskiden her durumda 'healthy' diyordu).
    """
    components: dict[str, str] = {}
    healthy = True

    try:
        vectorstore = get_vectorstore()
        chunks = await run_in_threadpool(count_chunks, vectorstore)
        components["vector_store"] = "ok" if chunks > 0 else "empty"
        healthy = healthy and chunks > 0
    except Exception:
        logger.exception("Sağlık kontrolü: vektör deposu")
        components["vector_store"] = "error"
        chunks = 0
        healthy = False

    pool = getattr(request.app.state, "pool", None)
    if pool is None:
        components["database"] = "disconnected"
        healthy = False
    else:
        try:
            await run_in_threadpool(ping, pool)
            components["database"] = "ok"
        except Exception:
            logger.exception("Sağlık kontrolü: veritabanı")
            components["database"] = "error"
            healthy = False

    cases, parts = await run_in_threadpool(case_counts)
    components["case_index"] = ("ok" if cases else "unavailable") if settings.case_index_enabled else "disabled"
    body = {
        "status": "healthy" if healthy else "degraded",
        "chunks": chunks,
        "case_documents": cases,
        "case_chunks": parts,
        "database": components["database"],
        "components": components,
    }
    return JSONResponse(
        status_code=status.HTTP_200_OK if healthy else status.HTTP_503_SERVICE_UNAVAILABLE,
        content=body,
    )


@app.get("/stats", response_model=StatsResponse)
async def stats():
    """Chroma ve ek karar indeksindeki aranabilir metinler."""
    vectorstore = get_vectorstore()
    vector_chunks = await run_in_threadpool(count_chunks, vectorstore)
    cases, parts = await run_in_threadpool(case_counts)
    return StatsResponse(
        total_chunks=vector_chunks + parts,
        vector_chunks=vector_chunks,
        case_documents=cases,
        case_chunks=parts,
        collection_name=settings.collection_name,
        persist_directory=str(settings.chroma_persist_dir),
        embedding_model=settings.embedding_model,
    )


# ──────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn

    # Geliştirmede yalnızca loopback'e bağlan; dışa açmak için HOST=0.0.0.0.
    import os

    uvicorn.run(
        "server:app",
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "8000")),
        reload=not settings.is_production,
    )
