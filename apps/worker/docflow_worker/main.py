"""ARQ worker entrypoint: `arq docflow_worker.main.WorkerSettings`."""

from arq.connections import RedisSettings

from docflow_core.config import get_settings
from docflow_core.logging import configure_logging
from docflow_core.session import init_db, reset_engine
from docflow_worker.pipeline.processor import process_document


async def process_document_task(ctx: dict, document_id: str) -> dict[str, str]:
    """ARQ background task executing PDF render, RapidOCR, AegisGate extraction & grounding."""
    result = await process_document(document_id)
    return {"document_id": document_id, "outcome": result}


async def startup(ctx: dict) -> None:
    """Initialize structured logging and database tables."""
    configure_logging()
    await init_db()


async def shutdown(ctx: dict) -> None:
    """Dispose SQLAlchemy engine gracefully on worker exit."""
    await reset_engine()


def _build_redis_settings() -> RedisSettings:
    settings = get_settings()
    dsn = settings.redis_url or "redis://localhost:6381/0"
    return RedisSettings.from_dsn(dsn)


class WorkerSettings:
    """ARQ configuration discovered by `arq docflow_worker.main.WorkerSettings`."""

    functions = [process_document_task]
    on_startup = startup
    on_shutdown = shutdown
    redis_settings = _build_redis_settings()
    max_jobs = 8
    job_timeout = 180
