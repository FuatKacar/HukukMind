"""
HukukMind — Merkezi Yapılandırma
=================================
Tüm ayarlar tek yerde, `pydantic-settings` ile .env'den okunur.

Daha önce EMBEDDING_MODEL / COLLECTION_NAME / CHROMA_PERSIST_DIR gibi sabitler
server.py, ingest.py, query.py ve semantic_router.py içinde ayrı ayrı
tanımlıydı; bir tanesini değiştirmek diğerlerini sessizce bozuyordu.

Kullanım:
    from config import settings
    settings.chroma_persist_dir
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent


class Settings(BaseSettings):
    """Uygulama genelindeki tüm yapılandırma. Ortam değişkenleri büyük/küçük harf duyarsız."""

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Ortam ─────────────────────────────────────────────────────────────
    environment: str = Field("development", description="development | production")
    log_level: str = Field("INFO")
    log_json: bool = Field(False, description="Yapılandırılmış (JSON) log çıktısı")

    # ── LLM sağlayıcıları ─────────────────────────────────────────────────
    # Varsayılan YOK: anahtar tanımsızsa uygulama açılışta net hata verir,
    # eskisi gibi "dummy-key" ile sessizce yanlış yapılandırmaya düşmez.
    gemini_api_key: str | None = Field(None)
    gemini_model: str = Field("gemini-2.5-flash")
    gemini_base_url: str = Field("https://generativelanguage.googleapis.com/v1beta/openai/")

    antigravity_api_key: str | None = Field(None)
    antigravity_base_url: str | None = Field(None)
    antigravity_model: str = Field("antigravity-opus")

    llm_temperature: float = Field(0.3, ge=0.0, le=2.0)
    llm_max_tokens: int = Field(8192, gt=0)
    llm_timeout_seconds: int = Field(60, gt=0)

    # ── Veritabanı ────────────────────────────────────────────────────────
    database_url: str = Field("postgresql://postgres@localhost:5432/hukukmind")
    db_pool_min_size: int = Field(1, ge=1)
    db_pool_max_size: int = Field(10, ge=1)
    message_table: str = Field("message_store")

    # ── Vektör deposu ─────────────────────────────────────────────────────
    # OneDrive senkronizasyonu DB dosyalarını bozabildiği için varsayılan yol
    # .env üzerinden repo dışına alınabilir.
    chroma_persist_dir: Path = Field(BASE_DIR / "chroma_legal_db")
    collection_name: str = Field("legal_rag")
    embedding_model: str = Field("sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")
    embedding_device: str = Field("cpu")
    case_index_enabled: bool = True

    @property
    def case_index_path(self) -> Path:
        # Chroma'dan ayrı tut. Mevcut koleksiyonu yeniden oluşturmadan devreye alınabilir.
        return self.chroma_persist_dir.with_name(self.chroma_persist_dir.name + "_cases.sqlite3")

    # ── RAG ───────────────────────────────────────────────────────────────
    retriever_k: int = Field(5, ge=1, le=50)
    # LLM'e gönderilen geçmiş mesaj sayısı üst sınırı. Sınırsız geçmiş,
    # her turda token maliyetini karesel büyütüyordu.
    max_history_messages: int = Field(20, ge=2, le=200)
    # Chroma cosine benzerliğinde relevance skoru [0,1]; bu eşiğin altındaki
    # sonuçlar bağlama alınmaz (halüsinasyona karşı koruma).
    #
    # İlk korpusla (yalnızca Anayasa) ölçülen dağılım:
    #   korpusta cevabı olan soru : 0.68 – 0.79
    #   korpus dışı hukuk sorusu  : 0.30 – 0.43   (ör. "TCK 81 nedir")
    #   günlük konuşma            : 0.15 – 0.36
    # 0.45 bu üç grubu ayırıyor. Korpus büyüdükçe yeniden ölçülmeli.
    retrieval_score_threshold: float = Field(0.45, ge=0.0, le=1.0)

    # ── API güvenliği / limitleri ─────────────────────────────────────────
    # NoDecode: değeri JSON olarak çözmeye çalışma; virgüllü listeyi
    # aşağıdaki validator ayrıştırsın.
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://127.0.0.1:3000"]
    )
    max_message_length: int = Field(4000, gt=0)
    max_title_length: int = Field(200, gt=0)
    rate_limit_chat: str = Field("20/minute")
    rate_limit_default: str = Field("120/minute")
    expose_error_details: bool = Field(
        False, description="True ise iç hata mesajları istemciye döner (yalnız geliştirmede)"
    )

    @field_validator("gemini_api_key", "antigravity_api_key", "antigravity_base_url", mode="after")
    @classmethod
    def _reject_placeholders(cls, value: str | None) -> str | None:
        """
        `your-antigravity-api-key-here` gibi şablon değerleri tanımsız say.
        Aksi halde yanlış yapılandırma sessizce fallback'e düşüyor ve
        her istekte gereksiz bir hatalı LLM çağrısı yapılıyordu.
        """
        if value is None:
            return None
        cleaned = value.strip()
        lowered = cleaned.lower()
        if not cleaned or lowered.startswith("your-") or lowered.endswith("-here") or lowered == "dummy-key":
            return None
        return cleaned

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        """CORS_ORIGINS'i virgülle ayrılmış tek satır olarak da kabul et."""
        if isinstance(value, str):
            stripped = value.strip()
            if stripped.startswith("["):  # JSON listesi — pydantic kendi ayrıştırsın
                return value
            return [origin.strip() for origin in stripped.split(",") if origin.strip()]
        return value

    @field_validator("chroma_persist_dir", mode="after")
    @classmethod
    def _absolute_chroma_dir(cls, value: Path) -> Path:
        return value if value.is_absolute() else (BASE_DIR / value).resolve()

    @property
    def is_production(self) -> bool:
        return self.environment.lower() in {"production", "prod"}

    @property
    def antigravity_enabled(self) -> bool:
        """Antigravity yalnızca hem anahtar hem URL tanımlıysa devrede."""
        return bool(self.antigravity_api_key and self.antigravity_base_url)

    def require_gemini_key(self) -> str:
        if not self.gemini_api_key:
            raise RuntimeError(
                "GEMINI_API_KEY tanımlı değil. backend/.env dosyasına ekleyin "
                "(örnek için .env.example)."
            )
        return self.gemini_api_key


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
