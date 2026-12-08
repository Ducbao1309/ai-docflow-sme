"""Structured JSON logging with document & tenant trace context."""

import json
import logging
from contextvars import ContextVar, Token
from datetime import UTC, datetime

doc_trace_ctx: ContextVar[dict[str, str] | None] = ContextVar("doc_trace_ctx", default=None)


def bind_doc_context(**fields: str) -> Token[dict[str, str] | None]:
    """Attach doc_id, tenant_id, doc_type, and stage fields to log lines."""
    current = dict(doc_trace_ctx.get() or {})
    for key, value in fields.items():
        if value:
            current[key] = str(value)
    return doc_trace_ctx.set(current)


def reset_doc_context(token: Token[dict[str, str] | None]) -> None:
    """Reset log correlation context cleanly."""
    doc_trace_ctx.reset(token)


class JsonLogFormatter(logging.Formatter):
    """Render structured single-line JSON logs for container observability."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "service": "ai-docflow-sme",
            "logger": record.name,
            "message": record.getMessage(),
        }
        trace = doc_trace_ctx.get()
        if trace:
            payload.update(trace)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(level: int = logging.INFO) -> None:
    """Attach structured JSON formatter to root docflow loggers."""
    for name in ("docflow_core", "docflow_api", "docflow_worker"):
        logger = logging.getLogger(name)
        logger.setLevel(level)
        if not logger.handlers:
            handler = logging.StreamHandler()
            handler.setFormatter(JsonLogFormatter())
            logger.addHandler(handler)
        logger.propagate = False
