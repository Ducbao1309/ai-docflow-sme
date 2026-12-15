"""Excel (.xlsx) 3-sheet workbook generator and HMAC-SHA256 signed webhook dispatcher."""

import hashlib
import hmac
import json
from io import BytesIO

import httpx
from openpyxl import Workbook

from docflow_core.config import get_settings
from docflow_core.models import Document, ExtractedField, Reconciliation
from docflow_core.rules import fields_to_structured_dict


def build_document_excel(
    doc: Document,
    tenant_slug: str,
    fields: list[ExtractedField],
    reconciliations: list[Reconciliation] | None = None,
) -> bytes:
    """Create a 3-sheet Excel workbook (Summary, Line_Items, Discrepancies)."""
    wb = Workbook()

    ws_summary = wb.active
    ws_summary.title = "Summary"
    ws_summary.append(["Attribute", "Value"])
    for attr, val in [
        ("Document ID", doc.id),
        ("Tenant", tenant_slug),
        ("File Name", doc.file_name),
        ("Document Type", doc.doc_type),
        ("Extraction Status", doc.status),
        ("Rule Engine Status", doc.rule_status),
        ("AI Provider", doc.ai_provider or "none"),
        ("AI Cost (USD)", doc.ai_cost_usd),
        ("Webhook Status", doc.webhook_status),
    ]:
        ws_summary.append([attr, val])

    ws_summary.append([])
    ws_summary.append(["Field Key", "Value", "Confidence", "Page", "BBox", "Needs Review"])
    for f in fields:
        if f.is_line_item:
            continue
        ws_summary.append(
            [
                f.field_key,
                f.field_value,
                round(float(f.confidence), 4),
                f.page_number,
                json.dumps(f.bbox) if f.bbox else "",
                bool(f.needs_review),
            ]
        )

    ws_lines = wb.create_sheet(title="Line_Items")
    ws_lines.append(["Item #", "Name", "Qty", "Unit Price", "Amount"])
    structured = fields_to_structured_dict(fields)
    for item in structured["line_items"]:
        ws_lines.append(
            [
                item.get("index"),
                item.get("name", ""),
                item.get("qty", ""),
                item.get("unit_price", ""),
                item.get("amount", ""),
            ]
        )

    ws_disc = wb.create_sheet(title="Discrepancies")
    ws_disc.append(
        ["Source", "Code", "Severity", "Field Key", "Expected / PO", "Actual / Invoice", "Message"]
    )
    for issue in doc.rule_issues or []:
        ws_disc.append(
            [
                "INTRA_DOCUMENT",
                issue.get("code", ""),
                issue.get("severity", ""),
                issue.get("field_key", ""),
                issue.get("expected", ""),
                issue.get("actual", ""),
                issue.get("message", ""),
            ]
        )
    for rec in reconciliations or []:
        for disc in rec.discrepancies or []:
            ws_disc.append(
                [
                    f"RECONCILIATION:{rec.id[:8]}",
                    disc.get("code", ""),
                    disc.get("severity", ""),
                    disc.get("field_key", ""),
                    disc.get("po_value", ""),
                    disc.get("invoice_value", ""),
                    disc.get("message", ""),
                ]
            )

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def sign_webhook_payload(raw_body: bytes, secret: str) -> str:
    """Compute X-DocFlow-Signature header in format sha256=<hex>."""
    digest = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


async def dispatch_signed_webhook(
    *,
    doc: Document,
    tenant_slug: str,
    fields: list[ExtractedField],
    approved_by: str,
    target_url: str = "",
) -> dict:
    """Send document.approved payload signed with X-DocFlow-Signature (or dry_run)."""
    settings = get_settings()
    url = (target_url or settings.webhook_target_url).strip()
    structured = fields_to_structured_dict(fields)

    payload = {
        "event": "document.approved",
        "document_id": doc.id,
        "tenant_slug": tenant_slug,
        "doc_type": doc.doc_type,
        "file_name": doc.file_name,
        "rule_status": doc.rule_status,
        "approved_by": approved_by,
        "scalars": structured["scalars"],
        "line_items": structured["line_items"],
    }
    raw_body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    signature = sign_webhook_payload(raw_body, settings.webhook_hmac_secret)

    if not url:
        return {
            "status": "DRY_RUN",
            "signature_header": signature,
            "payload": payload,
            "error": None,
        }

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                url,
                content=raw_body,
                headers={
                    "Content-Type": "application/json",
                    "X-DocFlow-Signature": signature,
                },
            )
            if resp.status_code >= 400:
                return {
                    "status": "FAILED",
                    "signature_header": signature,
                    "payload": payload,
                    "error": f"HTTP {resp.status_code}: {resp.text[:240]}",
                }
            return {
                "status": "SENT",
                "signature_header": signature,
                "payload": payload,
                "error": None,
            }
    except Exception as exc:
        return {
            "status": "FAILED",
            "signature_header": signature,
            "payload": payload,
            "error": str(exc)[:240],
        }
