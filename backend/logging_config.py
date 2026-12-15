"""
HukukMind — Loglama Yapılandırması
===================================
Daha önce `logging.basicConfig()` hiçbir yerde çağrılmadığı için tüm
`logger.info()` çağrıları hiçbir yere yazılmıyordu. Bu modül tek bir
`setup_logging()` çağrısıyla kök logger'ı yapılandırır.

Ek olarak, her isteğe bir `request_id` atanır ve log satırlarına eklenir
(contextvar üzerinden), böylece bir isteğin tüm izleri birlikte okunabilir.
"""

from __future__ import annotations

import json
import logging
import sys
from contextvars import ContextVar

# İstek başına korelasyon kimliği. Middleware doldurur, formatter okur.
request_id_var: ContextVar[str] = ContextVar("request_id", default="-")


class RequestIdFilter(logging.Filter):
    """Aktif request_id'yi her log kaydına iliştirir."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get()
        return True


class JsonFormatter(logging.Formatter):
    """Tek satırlık JSON log — log toplayıcılar (Loki, CloudWatch) için."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "request_id": getattr(record, "request_id", "-"),
            "message": record.getMessage(),
        }
        # Ekstra alanlar (logger.info(..., extra={...}))
        for key, value in record.__dict__.items():
            if key.startswith("_") or key in _RESERVED_LOGRECORD_KEYS:
                continue
            if key not in payload:
                payload[key] = value
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


_RESERVED_LOGRECORD_KEYS = {
    "args", "asctime", "created", "exc_info", "exc_text", "filename", "funcName",
    "levelname", "levelno", "lineno", "module", "msecs", "message", "msg", "name",
    "pathname", "process", "processName", "relativeCreated", "stack_info",
    "taskName", "thread", "threadName",
}


def setup_logging(level: str = "INFO", json_output: bool = False) -> None:
    """Kök logger'ı yapılandırır. Uygulama başlangıcında bir kez çağrılmalı."""
    handler = logging.StreamHandler(sys.stdout)
    handler.addFilter(RequestIdFilter())

    if json_output:
        handler.setFormatter(JsonFormatter())
    else:
        handler.setFormatter(
            logging.Formatter(
                "%(asctime)s [%(levelname)s] %(name)s (%(request_id)s): %(message)s",
                datefmt="%H:%M:%S",
            )
        )

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level.upper())

    # Gürültülü kütüphaneleri kıs
    for noisy in ("httpx", "httpcore", "chromadb", "sentence_transformers", "urllib3"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
