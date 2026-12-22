"""FastAPI entrypoint for AI DocFlow SME Document Ingestion & Extraction API."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from docflow_api.api.v1.billing import router as billing_router
from docflow_api.api.v1.documents import router as documents_router
from docflow_api.api.v1.reconciliations import router as reconciliations_router
from docflow_api.api.v1.tenants import router as tenants_router
from docflow_core.config import get_settings
from docflow_core.logging import configure_logging
from docflow_core.session import init_db, reset_engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize structured logging and SQL schema on startup."""
    configure_logging()
    await init_db()
    try:
        yield
    finally:
        await reset_engine()


def create_app() -> FastAPI:
    """Construct configured FastAPI application."""
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description=(
            "Multi-tenant Document Ingestion, RapidOCR Layout Extraction & "
            "AegisGate Grounded JSON Schema Service"
        ),
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_origin_regex=settings.cors_origin_regex or None,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(tenants_router)
    app.include_router(documents_router)
    app.include_router(reconciliations_router)
    app.include_router(billing_router)

    @app.get("/", include_in_schema=False)
    async def root() -> RedirectResponse:
        return RedirectResponse(url="/docs")

    @app.get("/health", tags=["System"])
    async def health() -> dict:
        return {"status": "ok", "service": "ai-docflow-api", "env": settings.app_env}

    @app.get("/metrics", tags=["System"])
    async def metrics() -> Response:
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return app


app = create_app()
