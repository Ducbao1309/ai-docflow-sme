"""Redis + ARQ background queue dispatcher with local asyncio fallback for dev."""

import asyncio
import importlib
import logging

from arq import create_pool
from arq.connections import RedisSettings

from docflow_core.config import get_settings

logger = logging.getLogger("docflow_api.queue")

_background_tasks: set[asyncio.Task[None]] = set()


async def _run_local_worker(document_id: str) -> None:
    """Invoke worker processor directly when running without an external Redis ARQ broker."""
    module = importlib.import_module("docflow_worker.pipeline.processor")
    await module.process_document(document_id)


async def enqueue_document_job(document_id: str, *, wait: bool = False) -> str:
    """Dispatch document processing job to Redis ARQ or local asyncio worker."""
    settings = get_settings()
    if settings.redis_url and not wait:
        redis_pool = await create_pool(RedisSettings.from_dsn(settings.redis_url))
        try:
            await redis_pool.enqueue_job("process_document_task", document_id)
            return "arq_redis"
        finally:
            await redis_pool.aclose()

    if wait:
        await _run_local_worker(document_id)
        return "inline_sync"

    try:
        task = asyncio.create_task(_run_local_worker(document_id))
    except Exception as exc:
        logger.warning("Local worker fallback unavailable doc_id=%s err=%s", document_id, exc)
        return "queued_noop"

    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)
    return "local_async"
