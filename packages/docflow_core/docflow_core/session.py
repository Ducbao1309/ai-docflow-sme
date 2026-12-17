"""Async SQLAlchemy engine, session factory, and schema initialization."""

from collections.abc import AsyncGenerator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from docflow_core.config import get_settings
from docflow_core.models import Base

_engine = None
_session_factory = None


def get_engine():
    """Return lazily created async SQLAlchemy engine."""
    global _engine
    if _engine is None:
        settings = get_settings()
        connect_args = {}
        if settings.database_url.startswith("sqlite"):
            connect_args["check_same_thread"] = False
            connect_args["timeout"] = 15.0
        _engine = create_async_engine(
            settings.database_url,
            echo=False,
            future=True,
            connect_args=connect_args,
        )
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Return lazily created async session maker."""
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(
            bind=get_engine(),
            class_=AsyncSession,
            expire_on_commit=False,
        )
    return _session_factory


async def reset_engine() -> None:
    """Dispose existing engine and clear cached factory (used in tests/shutdown)."""
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
    _engine = None
    _session_factory = None


_TABLE_EXTRA_COLUMNS: dict[str, list[tuple[str, str, str]]] = {
    "documents": [
        (
            "rule_status",
            "VARCHAR(24) NOT NULL DEFAULT 'PENDING'",
            "TEXT NOT NULL DEFAULT 'PENDING'",
        ),
        ("rule_issues", "JSONB NOT NULL DEFAULT '[]'", "JSON NOT NULL DEFAULT '[]'"),
        (
            "webhook_status",
            "VARCHAR(24) NOT NULL DEFAULT 'NONE'",
            "TEXT NOT NULL DEFAULT 'NONE'",
        ),
        ("reserved_pages", "INTEGER NOT NULL DEFAULT 0", "INTEGER NOT NULL DEFAULT 0"),
    ],
    "tenants": [
        ("pages_used_this_month", "INTEGER NOT NULL DEFAULT 0", "INTEGER NOT NULL DEFAULT 0"),
        ("monthly_page_quota", "INTEGER NOT NULL DEFAULT 50", "INTEGER NOT NULL DEFAULT 50"),
        ("aegis_key_id", "VARCHAR(80) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
    ],
}


async def _ensure_table_columns(conn) -> None:
    """Backfill Week 8-9 columns onto existing SQLite/Postgres tables."""
    dialect = conn.dialect.name
    for table_name, columns in _TABLE_EXTRA_COLUMNS.items():
        if dialect == "sqlite":
            rows = (await conn.execute(text(f"PRAGMA table_info({table_name})"))).fetchall()
            existing = {row[1] for row in rows}
            for col_name, _, sqlite_type in columns:
                if col_name not in existing:
                    await conn.execute(
                        text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {sqlite_type}")
                    )
        elif dialect == "postgresql":
            for col_name, pg_type, _ in columns:
                await conn.execute(
                    text(
                        f"ALTER TABLE {table_name} ADD COLUMN IF NOT EXISTS {col_name} {pg_type}"
                    )
                )


async def init_db() -> None:
    """Create database tables cleanly and backfill Week 8-9 columns."""
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await _ensure_table_columns(conn)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency yielding an async DB session."""
    factory = get_session_factory()
    async with factory() as session:
        yield session
