"""Shared pytest fixtures creating isolated SQLite DB & local storage root."""

from pathlib import Path

import httpx
import pytest

from docflow_api.main import create_app
from docflow_core.config import get_settings
from docflow_core.session import reset_engine


@pytest.fixture
async def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Provide an isolated FastAPI AsyncClient using temp SQLite & temp MinIO fallback dir."""
    db_file = tmp_path / "test_docflow.db"
    storage_dir = tmp_path / "storage"

    monkeypatch.setenv("APP_ENV", "dev")
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("REDIS_URL", "")
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.setenv("LOCAL_STORAGE_DIR", storage_dir.as_posix())
    monkeypatch.setenv("AEGISGATE_API_KEY", "")
    monkeypatch.setenv("OCR_BACKEND", "auto")

    get_settings.cache_clear()
    await reset_engine()

    app = create_app()
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
            yield ac

    await reset_engine()
    get_settings.cache_clear()
