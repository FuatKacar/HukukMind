"""
HukukMind — Retrieval Katmanı (TEK kaynak)
===========================================
Embedding modeli, vektör deposu, retriever kurulumu ve doküman formatlama
daha önce server.py / semantic_router.py / query.py / ingest.py içinde
dört ayrı kopya halindeydi. Hepsi buraya toplandı.

Öne çıkanlar:
    * Embedding modeli süreç başına TEK kez yüklenir (~2× RAM tasarrufu).
    * `langchain_chroma.Chroma` kullanılır (langchain_community sürümü deprecated).
    * Private `_collection` erişimi tek bir yardımcıya hapsedildi.
    * Karar kesitleri BM25 ile bulunur, aynı modelle yeniden sıralanır.
"""

from __future__ import annotations

import logging
import re
from typing import Any, Iterable, Optional

from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_huggingface import HuggingFaceEmbeddings

from case_index import CASE_SOURCE, candidates, focused_query, fold, query_terms
from config import settings

logger = logging.getLogger(__name__)

# Süreç genelinde tek embedding örneği (torch modeli ~1-2 GB RAM).
_embeddings: HuggingFaceEmbeddings | None = None
_vectorstore: Chroma | None = None


def get_embeddings() -> HuggingFaceEmbeddings:
    """Embedding modelini yükler (ilk çağrıda) ve tekrar kullanır."""
    global _embeddings
    if _embeddings is None:
        logger.info("Embedding modeli yükleniyor: %s", settings.embedding_model)
        _embeddings = HuggingFaceEmbeddings(
            model_name=settings.embedding_model,
            model_kwargs={"device": settings.embedding_device},
            encode_kwargs={"normalize_embeddings": True},
        )
    return _embeddings


def get_vectorstore(create: bool = False) -> Chroma:
    """
    Chroma vektör deposunu açar (süreç başına tek örnek).

    create=True yalnızca ingest sırasında kullanılır; koleksiyon yoksa oluşturur
    ve cosine mesafesini zorlar (relevance skorlarının [0,1] aralığında ve
    eşiklenebilir olması için).
    """
    global _vectorstore
    if _vectorstore is None:
        persist_dir = settings.chroma_persist_dir
        if create:
            persist_dir.mkdir(parents=True, exist_ok=True)
        logger.info("Vektör deposu açılıyor: %s", persist_dir)
        _vectorstore = Chroma(
            persist_directory=str(persist_dir),
            embedding_function=get_embeddings(),
            collection_name=settings.collection_name,
            collection_metadata={"hnsw:space": "cosine"},
        )
    return _vectorstore


def reset_cache() -> None:
    """Testler ve ingest sonrası yeniden açma için önbelleği temizler."""
    global _vectorstore
    _vectorstore = None


def count_chunks(vectorstore: Chroma) -> int:
    """
    Koleksiyondaki chunk sayısı.

    Chroma'nın LangChain sarmalayıcısı sayım için public API sunmuyor;
    private erişim bilerek tek bir yere hapsedildi.
    """
    try:
        return int(vectorstore._collection.count())  # noqa: SLF001
    except Exception:  # pragma: no cover — koleksiyon henüz yoksa
        logger.warning("Chunk sayısı okunamadı", exc_info=True)
        return 0


# ──────────────────────────────────────────────────────────────────────────
# Arama
# ──────────────────────────────────────────────────────────────────────────
def _case_search(queries: list[str], k: int, threshold: float) -> list[tuple[Document, float]]:
    limit = min(50, max(12, 2 * k))
    # Aynı kesiti iki kez gömmeyelim. Farklı kesitleri puanladıktan sonra
    # her kaynak metinden yalnızca en iyi eşleşmeyi döndürüyoruz.
    hits = list(dict.fromkeys(
        hit for q in queries for hit in candidates(q, limit=limit, focus=queries[0])
    ))
    if not hits:
        return []

    # get_embeddings() her iki vektörü de normalize eder. Skaler çarpım = kosinüs.
    model = get_embeddings()
    query_vectors = [model.embed_query(q) for q in queries]
    vectors = model.embed_documents([hit[1] for hit in hits])
    results = []
    for (ref, text, coverage, strong_match), vector in zip(hits, vectors, strict=True):
        cosine = max(sum(a * b for a, b in zip(qv, vector, strict=True)) for qv in query_vectors)
        # Çok sözcüklü terimler birebir eşleştiğinde genel dil modelinin
        # düşük puanladığı kısa soruları da yakala. Tek sözcük yeterli değil.
        strong_match = strong_match and coverage >= 2 / 3
        if cosine < (min(threshold, 0.30) if strong_match else threshold):
            continue
        weight = 0.35 if strong_match else 0.15
        score = (1 - weight) * cosine + weight * coverage
        if score >= threshold:
            doc = Document(page_content=text, metadata={
                "source": CASE_SOURCE, "type": "Karar kesiti", "metin_kimligi": ref,
            })
            results.append((doc, score))
    return results


def search(
    query: str,
    k: Optional[int] = None,
    source: Optional[str] = None,
    score_threshold: Optional[float] = None,
    *,
    contract_review: bool = False,
) -> list[tuple[Document, float]]:
    """
    Sorguya en yakın chunk'ları skorlarıyla döndürür.

    Skoru `score_threshold`in altında kalan sonuçlar elenir — hukuki yanıtta
    zayıf bağlam, bağlamsız yanıttan daha tehlikelidir.
    """
    contract_subject = None
    if contract_review:
        # Bir belgenin taraf, adres, numara ve teslim hükümlerini arama sorgusu
        # gibi kullanmak ilgisiz eşleşmeler üretiyor. Konu belirgin değilse
        # yalnızca kullanıcının verdiği metin incelenir.
        heading = re.search(
            r"(?im)^[ \t#*]*([^\r\n]{2,100}?)[ \t]+(?:sözleşmesi|kontratı|protokolü)\b[ \t*:]*\r?$",
            query,
        )
        if not heading:
            return []
        # Beş harflik arama önekleri "yazılı" ile "yazılım"ı karıştırabilir.
        # Sonuçta başlığın konusunu tam sözcüklerle ve aynı sırada ara.
        subject = re.findall(r"[a-z0-9]+", fold(heading[1]))
        if not subject:
            return []
        contract_subject = " " + " ".join(subject) + " "
        query = heading[0].strip(" \t#*:\r")
        source = CASE_SOURCE

    vectorstore = get_vectorstore()
    top_k = k or settings.retriever_k
    threshold = settings.retrieval_score_threshold if score_threshold is None else score_threshold

    normalized = fold(query)
    constitution = "anayasa" in normalized
    wants_cases = any(term in normalized for term in ("emsal", "ictihat", "yargi karar", "mahkeme karar"))
    include_cases = source == CASE_SOURCE or (not source and (not constitution or wants_cases))
    focus = focused_query(query)
    queries = [focus] if focus == query else [focus, query]
    cases = _case_search(queries, top_k, threshold) if include_cases else []

    kwargs: dict[str, Any] = {"k": top_k}
    if source:
        kwargs["filter"] = {"source": source}
    elif constitution and not wants_cases:
        kwargs["filter"] = {"source": "Anayasa"}

    # Net madde isteklerinde anlamsal olarak yakın ama numarası farklı maddeleri ele.
    article = re.search(
        r"\banayasa\w*\s+(?:(?:gecici|ek)\s+)?(?:m(?:adde)?\.?\s*)?(\d{1,3})\b", normalized
    )
    supplemental = bool(re.search(r"\b(?:gecici|ek)\s+(?:m(?:adde)?\.?\s*)?\d", normalized))
    exact_article = article and source in (None, "Anayasa")
    if exact_article:
        kwargs["filter"] = {"$and": [{"source": "Anayasa"}, {"madde_no": f"Madde {article[1]}"}]}
        # Aynı numara ek/geçici hükümlerde de geçer. Önce farklı bölümleri ayır.
        kwargs["k"] = max(top_k, 20)

    scored = [
        hit for q in ([query] if exact_article else queries)
        for hit in vectorstore.similarity_search_with_relevance_scores(q, **kwargs)
    ]
    kept = []
    terms = query_terms(focus)
    for doc, score in scored:
        if exact_article:
            if _is_supplemental(doc) != supplemental:
                continue
            # Metadata filtresiyle madde numarası kesin eşleşti.
            score = 1.0
        if score < threshold:
            continue
        if cases and terms and not constitution and not source:
            # Bir talimat veya tek bir genel sözcük konu eşleşmesi sayılmasın.
            words = re.findall(r"[a-z0-9]+", fold(doc.page_content))
            matches = sum(any(word.startswith(t) for word in words) for t in terms)
            if matches < min(2, len(terms)):
                continue
        kept.append((doc, score))
    kept.extend(cases)
    kept.sort(key=lambda item: item[1], reverse=True)
    unique = {}
    for doc, score in kept:
        if contract_subject:
            words = re.findall(r"[a-z0-9]+", fold(doc.page_content))
            if contract_subject not in " " + " ".join(words) + " ":
                continue
            if not any(word.startswith(("sozlesme", "kontrat", "protokol")) for word in words):
                continue
        key = doc.metadata.get("metin_kimligi") or (doc.metadata.get("source"), doc.page_content)
        unique.setdefault(key, (doc, score))
        if len(unique) == top_k:
            break

    logger.info(
        "Arama: %d Chroma adayı, %d ek karar, %d sonuç (eşik %.2f)",
        len(scored), len(cases), len(unique), threshold,
    )
    return list(unique.values())


# ──────────────────────────────────────────────────────────────────────────
# Formatlama
# ──────────────────────────────────────────────────────────────────────────
_HIDDEN_METADATA_KEYS = {"source", "type", "record_index", "source_url", "chunk_index"}


def _is_supplemental(doc: Document) -> bool:
    return str(doc.metadata.get("kisim", "")).startswith("Ek ve Geçici Hükümler")


def format_docs(docs: Iterable[Document]) -> str:
    """Retrieved dokümanları kaynak etiketli tek bir bağlam metnine çevirir."""
    blocks: list[str] = []
    for i, doc in enumerate(docs, 1):
        src = doc.metadata.get("source", "Bilinmiyor")
        dtype = doc.metadata.get("type", "Bilinmiyor")
        extras = {
            k: v for k, v in doc.metadata.items()
            if k not in _HIDDEN_METADATA_KEYS and v not in (None, "")
        }
        extra_str = ", ".join(f"{k}: {v}" for k, v in extras.items())
        header = f"[Kaynak {i} | {src} / {dtype}]"
        if extra_str:
            header += f" ({extra_str})"
        blocks.append(f"{header}\n{doc.page_content}")

    separator = "\n\n" + "─" * 40 + "\n\n"
    return separator.join(blocks)


def doc_to_citation(doc: Document) -> dict[str, Any]:
    """
    Bir Document'i frontend'in `Citation` tipine çevirir.
    (law_article_ref / article_title / article_text / source_url)
    """
    meta = doc.metadata
    kanun_adi = meta.get("kanun_adi") or meta.get("source") or "Kaynak"
    if _is_supplemental(doc):
        kanun_adi = f"{kanun_adi} · {meta['kisim']}"
    madde_no = str(meta.get("madde_no") or "").strip()

    if madde_no:
        # "Madde 36" / "36" / "BAŞLANGIÇ" biçimlerini tek forma indir.
        normalized = madde_no if madde_no.lower().startswith("madde") else (
            f"Madde {madde_no}" if madde_no.isdigit() else madde_no
        )
        ref = f"{kanun_adi}, {normalized}"
    else:
        ref = str(kanun_adi)

    # Başlık yoksa doküman türünü ("Mevzuat") başlık gibi göstermek yanıltıcı;
    # sırayla madde başlığı → daire → bölüm, hiçbiri yoksa boş bırakılır.
    title = meta.get("madde_baslik") or meta.get("daire") or meta.get("bolum") or ""
    if meta.get("metin_kimligi"):
        ref = "Yargı kararı · Metin kesiti"
        title = f"Veri seti kimliği: {meta['metin_kimligi']}"

    return {
        "law_article_ref": ref,
        "article_title": str(title),
        "article_text": doc.page_content,
        "source_url": meta.get("source_url"),
    }


def docs_to_citations(docs: Iterable[Document]) -> list[dict[str, Any]]:
    """Yinelenen atıfları eleyerek Citation listesi üretir."""
    seen: set[str] = set()
    citations: list[dict[str, Any]] = []
    for doc in docs:
        citation = doc_to_citation(doc)
        key = doc.metadata.get("metin_kimligi") or f"{citation['law_article_ref']}|{citation['article_text']}"
        if key in seen:
            continue
        seen.add(key)
        citations.append(citation)
    return citations


def docs_to_source_dicts(scored: Iterable[tuple[Document, float]]) -> list[dict[str, Any]]:
    """/ask ve /retrieve yanıtları için kaynak sözlükleri."""
    return [
        {
            "content": doc.page_content,
            "source": doc.metadata.get("source", "?"),
            "doc_type": doc.metadata.get("type", "?"),
            "score": round(float(score), 4),
            "metadata": {
                k: v for k, v in doc.metadata.items() if k not in ("source", "type", "record_index")
            },
        }
        for doc, score in scored
    ]
