"""Worker orchestrator: 3x backoff retry, PyMuPDF, RapidOCR, AegisGate, and Grounding."""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import delete, select

from docflow_core.config import get_settings
from docflow_core.logging import bind_doc_context, reset_doc_context
from docflow_core.metrics import (
    AI_COST_USD_TOTAL,
    EXTRACTIONS_TOTAL,
    PROCESSING_DURATION_SECONDS,
    WORKER_RETRIES_TOTAL,
)
from docflow_core.models import Document, DocumentPage, ExtractedField, Tenant
from docflow_core.quota import refund_pages_atomic
from docflow_core.rules import evaluate_document_rules
from docflow_core.session import get_session_factory, init_db
from docflow_core.storage import get_storage
from docflow_worker.pipeline.aegis_extractor import extract_structured_fields
from docflow_worker.pipeline.grounding import (
    flatten_and_ground_extraction,
    route_document_status,
)
from docflow_worker.pipeline.ocr_engine import run_ocr_on_page
from docflow_worker.pipeline.pdf_renderer import render_document_to_pngs
from docflow_worker.pipeline.schemas import DOC_SCHEMA_MAP

logger = logging.getLogger("docflow_worker.processor")


async def _run_single_attempt(document_id: str) -> None:
    settings = get_settings()
    factory = get_session_factory()
    storage = get_storage()

    async with factory() as db:
        doc = (
            await db.execute(select(Document).where(Document.id == document_id))
        ).scalar_one_or_none()
        if doc is None:
            return
        tenant = (
            await db.execute(select(Tenant).where(Tenant.id == doc.tenant_id))
        ).scalar_one()

        doc.status = "PROCESSING"
        await db.commit()

        raw_bytes = await storage.get_bytes(doc.storage_key)
        ext = Path(doc.file_name).suffix.lower() or ".pdf"
        rendered_pages = render_document_to_pngs(raw_bytes, ext, dpi=200)
        if not rendered_pages:
            raise ValueError("Document yielded zero renderable pages")

        await db.execute(delete(DocumentPage).where(DocumentPage.document_id == doc.id))
        await db.execute(delete(ExtractedField).where(ExtractedField.document_id == doc.id))

        all_blocks: list[dict] = []
        block_lookup: dict[str, dict] = {}
        next_block_idx = 1

        for page in rendered_pages:
            img_key = f"pages/{doc.id}/page_{page.page_number}.png"
            await storage.put_bytes(img_key, page.png_bytes, content_type="image/png")

            blocks, ocr_mode = run_ocr_on_page(
                page.png_bytes,
                page.width_px,
                page.height_px,
                start_block_idx=next_block_idx,
                fallback_blocks=page.native_blocks,
                has_images=page.has_images,
            )
            next_block_idx += len(blocks)

            for blk in blocks:
                enriched = {**blk, "page_number": page.page_number, "ocr_mode": ocr_mode}
                all_blocks.append(enriched)
                block_lookup[blk["id"]] = enriched

            db.add(
                DocumentPage(
                    document_id=doc.id,
                    page_number=page.page_number,
                    image_storage_key=img_key,
                    width_px=page.width_px,
                    height_px=page.height_px,
                    raw_ocr_blocks=blocks,
                )
            )

        outcome = await extract_structured_fields(
            doc_type=doc.doc_type,
            blocks=all_blocks,
            tenant_aegis_key=tenant.aegis_virtual_key,
        )

        grounded_records = flatten_and_ground_extraction(
            outcome.data,
            block_lookup,
            confidence_threshold=settings.confidence_threshold,
        )
        for rec in grounded_records:
            db.add(
                ExtractedField(
                    document_id=doc.id,
                    page_number=rec.page_number,
                    field_key=rec.field_key,
                    field_value=rec.field_value,
                    source_block_ids=rec.source_block_ids,
                    confidence=rec.confidence,
                    bbox=rec.bbox,
                    needs_review=rec.needs_review,
                    is_line_item=rec.is_line_item,
                )
            )

        _, required_keys = DOC_SCHEMA_MAP.get(doc.doc_type, DOC_SCHEMA_MAP["invoice"])
        final_status = route_document_status(
            grounded_records,
            required_keys,
            confidence_threshold=settings.confidence_threshold,
        )

        rule_report = evaluate_document_rules(
            [
                {"field_key": rec.field_key, "field_value": rec.field_value}
                for rec in grounded_records
            ]
        )

        doc.page_count = len(rendered_pages)
        doc.status = final_status
        doc.rule_status = rule_report["status"]
        doc.rule_issues = rule_report["issues"]
        doc.ai_provider = outcome.provider[:40]
        doc.ai_cost_usd = outcome.cost_usd
        doc.error_message = None
        doc.completed_at = datetime.now(UTC)
        await db.commit()

        EXTRACTIONS_TOTAL.labels(doc_type=doc.doc_type, status=final_status).inc()
        if outcome.cost_usd > 0:
            AI_COST_USD_TOTAL.labels(doc_type=doc.doc_type).inc(outcome.cost_usd)


async def process_document(
    document_id: str,
    *,
    retry_delays: tuple[float, ...] | None = None,
) -> str:
    """Process uploaded document with up to 3x exponential-backoff retries."""
    settings = get_settings()
    await init_db()
    factory = get_session_factory()
    started = time.perf_counter()

    delays = retry_delays if retry_delays is not None else (1.0, 2.0, 4.0)
    max_attempts = max(1, settings.max_worker_retries)

    doc_type = "invoice"
    tenant_id = ""
    async with factory() as db:
        doc = (
            await db.execute(select(Document).where(Document.id == document_id))
        ).scalar_one_or_none()
        if doc is None:
            return "NOT_FOUND"
        doc_type = doc.doc_type
        tenant_id = doc.tenant_id

    token = bind_doc_context(doc_id=document_id, tenant_id=tenant_id, doc_type=doc_type)
    try:
        last_error = ""
        for attempt in range(1, max_attempts + 1):
            try:
                await _run_single_attempt(document_id)
                duration = time.perf_counter() - started
                PROCESSING_DURATION_SECONDS.labels(doc_type=doc_type).observe(duration)
                logger.info("Document pipeline completed attempt=%d", attempt)
                return "OK"
            except Exception as exc:
                last_error = str(exc)[:500]
                logger.warning(
                    "Pipeline attempt %d/%d failed error=%s", attempt, max_attempts, last_error
                )
                async with factory() as db:
                    doc = (
                        await db.execute(select(Document).where(Document.id == document_id))
                    ).scalar_one_or_none()
                    if doc is not None:
                        doc.retry_count = attempt
                        await db.commit()

                if attempt < max_attempts:
                    WORKER_RETRIES_TOTAL.labels(stage="pipeline").inc()
                    delay = delays[min(attempt - 1, len(delays) - 1)]
                    if delay > 0:
                        await asyncio.sleep(delay)

        async with factory() as db:
            doc = (
                await db.execute(select(Document).where(Document.id == document_id))
            ).scalar_one_or_none()
            if doc is not None:
                doc.status = "FAILED"
                doc.error_message = last_error
                doc.completed_at = datetime.now(UTC)
                if doc.reserved_pages > 0:
                    await refund_pages_atomic(db, doc.tenant_id, doc.reserved_pages)
                    doc.reserved_pages = 0
                await db.commit()
        EXTRACTIONS_TOTAL.labels(doc_type=doc_type, status="FAILED").inc()
        return "FAILED"
    finally:
        reset_doc_context(token)
