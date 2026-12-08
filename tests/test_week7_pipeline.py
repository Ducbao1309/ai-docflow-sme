"""Week 7 tests: 202 upload, SHA256 dedup, [0..1] bbox, grounding, routing & 3x retry."""

import pymupdf
import pytest
from sqlalchemy import select

from docflow_core.models import Document, Tenant
from docflow_core.session import get_session_factory
from docflow_worker.pipeline.grounding import (
    flatten_and_ground_extraction,
    route_document_status,
)
from docflow_worker.pipeline.ocr_engine import normalize_bbox
from docflow_worker.pipeline.pdf_renderer import render_document_to_pngs
from docflow_worker.pipeline.processor import process_document
from docflow_worker.pipeline.schemas import DOC_SCHEMA_MAP


def _make_sample_invoice_pdf() -> bytes:
    pdf = pymupdf.open()
    page = pdf.new_page(width=595, height=842)
    lines = [
        "VAT INVOICE",
        "Invoice No: INV-2026-777",
        "Date: 08/12/2026",
        "Seller: Cong ty TNHH ABC",
        "MST: 0312345678",
        "Subtotal: 14,000,000",
        "VAT (10%): 1,400,000",
        "Total Amount: 15,400,000",
    ]
    y = 60
    for line in lines:
        page.insert_text((50, y), line, fontsize=12, fontname="helv")
        y += 28
    out = pdf.tobytes()
    pdf.close()
    return out


def test_bbox_normalization_bounds_and_polygon_conversion():
    rect_box = normalize_bbox([-20, 90, 620, 1000], width_px=500, height_px=800)
    assert rect_box == [0.0, 0.1125, 1.0, 1.0]
    assert all(0.0 <= v <= 1.0 for v in rect_box)

    poly = [[100, 200], [300, 200], [300, 260], [100, 260]]
    poly_box = normalize_bbox(poly, width_px=1000, height_px=1000)
    assert poly_box == [0.1, 0.2, 0.3, 0.26]


def test_grounding_union_bbox_and_needs_review_routing():
    block_lookup = {
        "b1": {"id": "b1", "page_number": 1, "bbox": [0.12, 0.18, 0.30, 0.21]},
        "b2": {"id": "b2", "page_number": 1, "bbox": [0.32, 0.18, 0.45, 0.22]},
        "b3": {"id": "b3", "page_number": 1, "bbox": [0.55, 0.72, 0.88, 0.75]},
    }
    _, required_keys = DOC_SCHEMA_MAP["invoice"]

    clean_payload = {
        "invoice_number": {"value": "INV-001", "source_block_ids": ["b1"], "confidence": 0.96},
        "seller_tax_code": {
            "value": "0312345678",
            "source_block_ids": ["b1", "b2"],
            "confidence": 0.92,
        },
        "total_amount": {"value": "15,400,000", "source_block_ids": ["b3"], "confidence": 0.94},
    }
    grounded_ok = flatten_and_ground_extraction(
        clean_payload, block_lookup, confidence_threshold=0.85
    )
    by_key = {g.field_key: g for g in grounded_ok}
    assert by_key["seller_tax_code"].bbox == [0.12, 0.18, 0.45, 0.22]
    ok_status = route_document_status(grounded_ok, required_keys, confidence_threshold=0.85)
    assert ok_status == "EXTRACTED"

    low_conf_payload = {
        "invoice_number": {"value": "INV-001", "source_block_ids": ["b1"], "confidence": 0.96},
        "seller_tax_code": {"value": "0312345678", "source_block_ids": ["b2"], "confidence": 0.71},
        "total_amount": {"value": "15,400,000", "source_block_ids": [], "confidence": 0.94},
    }
    grounded_warn = flatten_and_ground_extraction(
        low_conf_payload, block_lookup, confidence_threshold=0.85
    )
    warn_status = route_document_status(grounded_warn, required_keys, confidence_threshold=0.85)
    assert warn_status == "NEEDS_REVIEW"


@pytest.mark.asyncio
async def test_upload_202_sha256_dedup_and_full_pipeline_extraction(client):
    pdf_bytes = _make_sample_invoice_pdf()
    rendered = render_document_to_pngs(pdf_bytes, ".pdf", dpi=150)
    assert len(rendered) == 1
    assert rendered[0].width_px > 0

    bad = await client.post(
        "/api/v1/documents/upload",
        files={"file": ("malware.exe", b"MZ...", "application/octet-stream")},
        data={"tenant_slug": "acme-sme", "doc_type": "invoice"},
    )
    assert bad.status_code == 415

    first = await client.post(
        "/api/v1/documents/upload",
        files={"file": ("invoice_777.pdf", pdf_bytes, "application/pdf")},
        data={"tenant_slug": "acme-sme", "doc_type": "invoice", "wait": "true"},
    )
    assert first.status_code == 202
    first_data = first.json()
    assert first_data["duplicate"] is False
    doc = first_data["document"]
    assert doc["status"] == "EXTRACTED"
    assert doc["page_count"] == 1

    dup = await client.post(
        "/api/v1/documents/upload",
        files={"file": ("invoice_777_copy.pdf", pdf_bytes, "application/pdf")},
        data={"tenant_slug": "acme-sme", "doc_type": "invoice"},
    )
    assert dup.status_code == 202
    assert dup.json()["duplicate"] is True
    assert dup.json()["document"]["id"] == doc["id"]

    detail = await client.get(f"/api/v1/documents/{doc['id']}")
    assert detail.status_code == 200
    body = detail.json()
    assert len(body["pages"]) == 1
    assert len(body["pages"][0]["raw_ocr_blocks"]) >= 3
    for blk in body["pages"][0]["raw_ocr_blocks"]:
        assert blk["id"].startswith("b")
        assert all(0.0 <= coord <= 1.0 for coord in blk["bbox"])

    fields_map = {f["field_key"]: f for f in body["fields"]}
    assert "0312345678" in fields_map["seller_tax_code"]["field_value"]
    assert fields_map["total_amount"]["bbox"] is not None

    img_resp = await client.get(f"/api/v1/documents/{doc['id']}/pages/1/image")
    assert img_resp.status_code == 200
    assert img_resp.content[:8] == b"\x89PNG\r\n\x1a\n"


@pytest.mark.asyncio
async def test_worker_retries_3_times_before_failing_permanently(client, monkeypatch):
    pdf_bytes = _make_sample_invoice_pdf()
    queued_calls: list[str] = []

    async def _fake_enqueue(doc_id: str, *, wait: bool = False):
        queued_calls.append(doc_id)
        return "mock_arq"

    monkeypatch.setattr("docflow_api.api.v1.documents.enqueue_document_job", _fake_enqueue)

    upload = await client.post(
        "/api/v1/documents/upload",
        files={"file": ("retry_test.pdf", pdf_bytes, "application/pdf")},
        data={"tenant_slug": "retry-co", "doc_type": "invoice"},
    )
    assert upload.status_code == 202
    doc_id = upload.json()["document"]["id"]
    assert queued_calls == [doc_id]

    attempts = 0

    async def _always_fail(target_doc_id: str):
        nonlocal attempts
        attempts += 1
        raise RuntimeError("Transient AegisGate 503 outage")

    monkeypatch.setattr("docflow_worker.pipeline.processor._run_single_attempt", _always_fail)

    outcome = await process_document(doc_id, retry_delays=(0.0, 0.0, 0.0))
    assert outcome == "FAILED"
    assert attempts == 3

    async with get_session_factory()() as db:
        row = (await db.execute(select(Document).where(Document.id == doc_id))).scalar_one()
        tenant = (await db.execute(select(Tenant).where(Tenant.id == row.tenant_id))).scalar_one()
        assert row.status == "FAILED"
        assert row.retry_count == 3
        assert "Transient AegisGate 503 outage" in (row.error_message or "")
        assert tenant.slug == "retry-co"
