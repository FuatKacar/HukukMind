"""
HukukMind — Veritabanı Katmanı
===============================
Oturum meta verisi için SQLAlchemy ORM (senkron, threadpool'da çalışır) ve
LangChain sohbet belleği için asenkron psycopg bağlantı havuzu.

Tablolar:
    chat_sessions   — Oturum meta verisi (başlık, oluşturma/son aktiflik)
    message_store   — LangChain PostgresChatMessageHistory tablosu

Şema oluşturma şu an `create_all()` ile yapılıyor; şema evrimi gerektiğinde
Alembic'e geçilmeli (yol haritası O10).
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Iterator, Optional

from langchain_core.messages import BaseMessage
from langchain_postgres import PostgresChatMessageHistory
from psycopg_pool import ConnectionPool
from sqlalchemy import Column, DateTime, Integer, String, Text, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from config import settings

logger = logging.getLogger(__name__)

DATABASE_URL = settings.database_url

# pool_pre_ping: kopmuş bağlantıları kullanmadan önce doğrular.
engine = create_engine(
    DATABASE_URL,
    echo=False,
    pool_pre_ping=True,
    pool_size=settings.db_pool_max_size,
)
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)


# ──────────────────────────────────────────────
# ORM
# ──────────────────────────────────────────────
class Base(DeclarativeBase):
    pass


class ChatSession(Base):
    """
    Her sohbet oturumunun meta verisi. Mesajların kendisi LangChain'in
    PostgresChatMessageHistory sınıfı tarafından `message_store` tablosunda tutulur.
    """

    __tablename__ = "chat_sessions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(String(64), unique=True, nullable=False, index=True)
    title = Column(String(256), nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    last_active = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    summary = Column(Text, nullable=True)

    def __repr__(self) -> str:
        return f"<ChatSession(session_id={self.session_id!r}, title={self.title!r})>"


# ──────────────────────────────────────────────
# Kurulum
# ──────────────────────────────────────────────
def init_db() -> None:
    """Tablolar yoksa oluşturur."""
    Base.metadata.create_all(bind=engine)
    logger.info("Veritabanı tabloları hazır (chat_sessions).")


def get_db() -> Iterator[Session]:
    """FastAPI bağımlılığı — istek başına bir SQLAlchemy oturumu."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ──────────────────────────────────────────────
# Bağlantı havuzu + sohbet belleği (LangChain)
# ──────────────────────────────────────────────
def create_pool() -> ConnectionPool:
    """
    LangChain sohbet belleğinin kullandığı bağlantı havuzu.

    Eskiden tüm istekler tek bir global `psycopg.Connection` paylaşıyordu:
    thread-safe değildi, kopma durumunda kendini toparlamıyordu ve istekleri
    birbirine kilitliyordu.

    Senkron havuz bilinçli bir tercih: psycopg'nin async modu Windows'un
    varsayılan ProactorEventLoop'u ile çalışmıyor. Havuz çağrıları FastAPI'nin
    threadpool'unda yapıldığı için event loop yine bloke olmuyor.
    """
    return ConnectionPool(
        conninfo=DATABASE_URL,
        min_size=settings.db_pool_min_size,
        max_size=settings.db_pool_max_size,
        open=False,  # açılışı lifespan yönetir
    )


def _history(conn, session_id: str) -> PostgresChatMessageHistory:
    return PostgresChatMessageHistory(settings.message_table, session_id, sync_connection=conn)


def create_message_tables(pool: ConnectionPool) -> None:
    """LangChain'in mesaj tablosunu oluşturur (varsa dokunmaz)."""
    with pool.connection() as conn:
        PostgresChatMessageHistory.create_tables(conn, settings.message_table)


def history_messages(pool: ConnectionPool, session_id: str) -> list[BaseMessage]:
    """Oturumun mesaj geçmişini okur. (Threadpool'dan çağrılmalı.)"""
    with pool.connection() as conn:
        return _history(conn, session_id).get_messages()


def history_append(pool: ConnectionPool, session_id: str, messages: list[BaseMessage]) -> None:
    """Oturum geçmişine mesaj ekler. (Threadpool'dan çağrılmalı.)"""
    with pool.connection() as conn:
        _history(conn, session_id).add_messages(messages)


def history_clear(pool: ConnectionPool, session_id: str) -> None:
    """Oturumun tüm mesaj geçmişini siler. (Threadpool'dan çağrılmalı.)"""
    with pool.connection() as conn:
        _history(conn, session_id).clear()


def ping(pool: ConnectionPool) -> None:
    """Havuzdan bir bağlantı alıp veritabanının ayakta olduğunu doğrular."""
    with pool.connection() as conn:
        conn.execute("SELECT 1")


# ──────────────────────────────────────────────
# Oturum yardımcıları
# ──────────────────────────────────────────────
def get_or_create_session(
    db: Session,
    session_id: str,
    title: Optional[str] = None,
) -> ChatSession:
    """
    Oturumu getirir, yoksa oluşturur. `title` verilirse ve oturumun başlığı
    henüz boşsa başlığı da yazar.

    Başlık burada da yazılabildiği için frontend'in "önce PUT, sonra POST"
    yarışı ortadan kalkar (oturum satırı henüz yokken PUT 404 dönüyordu).
    """
    trimmed_title = title.strip()[: settings.max_title_length] if title else None

    session = db.query(ChatSession).filter_by(session_id=session_id).first()
    if session is None:
        session = ChatSession(session_id=session_id, title=trimmed_title)
        db.add(session)
    else:
        session.last_active = datetime.now(timezone.utc)
        if trimmed_title and not session.title:
            session.title = trimmed_title

    db.commit()
    db.refresh(session)
    return session
