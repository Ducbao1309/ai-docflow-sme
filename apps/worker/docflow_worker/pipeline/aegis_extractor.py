"""AegisGate (Chặng 1) strict JSON schema extractor with per-tenant API key & heuristic fallback."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

import httpx

from docflow_core.config import get_settings
from docflow_worker.pipeline.schemas import DOC_SCHEMA_MAP


@dataclass
class ExtractionOutcome:
    """Validated structured JSON extraction plus Chặng 1 AegisGate telemetry."""

    data: dict
    provider: str
    cost_usd: float
    saved_usd: float = 0.0
    latency_ms: float = 0.0
    cache_status: str = "NONE"
    pii_redacted: str = "none"
    request_id: str = ""
    fallback_used: bool = False


def _extract_json_dict(raw_text: str) -> dict:
    cleaned = raw_text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, flags=re.DOTALL)
    if fence:
        cleaned = fence.group(1)
    else:
        brace = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if brace:
            cleaned = brace.group(0)
    try:
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        return {}


def _bbox_val(block: dict, index: int) -> float:
    bbox = block.get("bbox")
    if isinstance(bbox, list) and len(bbox) == 4:
        return float(bbox[index])
    return 0.0


def _bbox_y_center(block: dict) -> float:
    bbox = block.get("bbox")
    if isinstance(bbox, list) and len(bbox) == 4:
        return (float(bbox[1]) + float(bbox[3])) / 2.0
    return 0.0


def _extract_line_items_heuristic(blocks: list[dict]) -> list[dict]:
    """Parse structured `Item N: Name | Qty: Q | Unit Price: P | Amount: A` OCR rows."""
    item_re = re.compile(
        r"Item\s*\d+\s*:\s*(.+?)\s*(?:\||¦|/|\s+[lI]\s+)\s*Qty\s*:\s*([0-9.,]+)\s*"
        r"(?:\||¦|/|\s+[lI]\s+)\s*Unit\s*Price\s*:\s*([0-9.,]+)\s*"
        r"(?:\||¦|/|\s+[lI]\s+)\s*Amount\s*:\s*([0-9.,]+)",
        re.IGNORECASE,
    )
    ordered = sorted(
        blocks,
        key=lambda b: (
            int(b.get("page_number", 1)),
            round(_bbox_y_center(b), 2),
            _bbox_val(b, 0),
        ),
    )
    row_groups: list[list[dict]] = []
    for blk in ordered:
        has_box = isinstance(blk.get("bbox"), list) and len(blk["bbox"]) == 4
        if (
            row_groups
            and has_box
            and int(blk.get("page_number", 1)) == int(row_groups[-1][0].get("page_number", 1))
            and isinstance(row_groups[-1][0].get("bbox"), list)
            and abs(_bbox_y_center(blk) - _bbox_y_center(row_groups[-1][0])) <= 0.018
        ):
            row_groups[-1].append(blk)
            continue
        row_groups.append([blk])

    items: list[dict] = []
    for grp in row_groups:
        grp_sorted = sorted(grp, key=lambda b: _bbox_val(b, 0))
        merged_text = " | ".join(str(b.get("text", "")).strip() for b in grp_sorted)
        m = item_re.search(merged_text)
        if not m:
            continue
        conf = round(min(float(b.get("conf", 0.9)) for b in grp_sorted), 4)
        bids = [b["id"] for b in grp_sorted]
        items.append(
            {
                "name": {
                    "value": m.group(1).strip(),
                    "source_block_ids": bids,
                    "confidence": conf,
                },
                "qty": {
                    "value": m.group(2).strip(),
                    "source_block_ids": bids,
                    "confidence": conf,
                },
                "unit_price": {
                    "value": m.group(3).strip(),
                    "source_block_ids": bids,
                    "confidence": conf,
                },
                "amount": {
                    "value": m.group(4).strip(),
                    "source_block_ids": bids,
                    "confidence": conf,
                },
            }
        )
    return items


def _heuristic_extract(doc_type: str, blocks: list[dict]) -> dict:
    """Deterministic fallback extractor used when AegisGate key is absent in unit tests."""
    schema_cls, _ = DOC_SCHEMA_MAP.get(doc_type, DOC_SCHEMA_MAP["invoice"])

    def _find(pattern: str, strip_prefix_re: str = "") -> dict:
        rx = re.compile(pattern, re.IGNORECASE)
        for b in blocks:
            txt = str(b.get("text", ""))
            m = rx.search(txt)
            if m:
                val = m.group(1) if m.lastindex else m.group(0)
                if strip_prefix_re:
                    val = re.sub(strip_prefix_re, "", val).strip()
                return {
                    "value": val.strip(),
                    "source_block_ids": [b["id"]],
                    "confidence": float(b.get("conf", 0.9)),
                }
        return {"value": "", "source_block_ids": [], "confidence": 0.0}

    payload: dict = {}
    if doc_type == "purchase_order":
        payload = {
            "po_number": _find(r"(?:PO|Đơn\s*hàng)\s*(?:No|#|:)?\s*([A-Z0-9\-/]+)"),
            "issue_date": _find(r"(?:Ngày|Date)\s*:?\s*(\d{2}[/-]\d{2}[/-]\d{4})"),
            "vendor_name": _find(r"(?:Nhà cung cấp|Vendor|Supplier)\s*:?\s*(.+)"),
            "vendor_tax_code": _find(r"(?:MST|Tax\s*ID|Mã số thuế)\s*:?\s*([0-9\-]{8,16})"),
            "buyer_tax_code": _find(
                r"(?:Buyer\s*Tax|Buyer\s*MST|MST\s*mua)\s*:?\s*([0-9\-]{8,16})"
            ),
            "total_amount": _find(r"(?:Tổng tiền|Total\s*Amount|Total)\s*:?\s*([0-9.,]+)"),
            "line_items": _extract_line_items_heuristic(blocks),
        }
    elif doc_type == "delivery_note":
        payload = {
            "delivery_note_number": _find(r"(?:DN|Phiếu giao|BBGH)\s*(?:No|#|:)?\s*([A-Z0-9\-/]+)"),
            "issue_date": _find(r"(?:Ngày|Date)\s*:?\s*(\d{2}[/-]\d{2}[/-]\d{4})"),
            "po_number": _find(r"(?:PO|Đơn hàng)\s*(?:No|#|:)?\s*([A-Z0-9\-/]+)"),
            "vendor_name": _find(r"(?:Nhà cung cấp|Vendor)\s*:?\s*(.+)"),
            "total_amount": _find(r"(?:Tổng tiền|Total)\s*:?\s*([0-9.,]+)"),
            "line_items": [],
        }
    elif doc_type == "contract":
        payload = {
            "contract_number": _find(r"(?:HĐ|Contract|Số)\s*(?:No|#|:)?\s*([A-Z0-9\-/]+)"),
            "effective_date": _find(r"(?:Ngày|Date)\s*:?\s*(\d{2}[/-]\d{2}[/-]\d{4})"),
            "party_a_name": _find(r"(?:Bên A|Party A)\s*:?\s*(.+)"),
            "party_a_tax_code": _find(r"(?:MST|Tax\s*ID|Mã số thuế)\s*:?\s*([0-9\-]{8,16})"),
            "party_b_tax_code": _find(r"(?:MST Bên B|Party B Tax)\s*:?\s*([0-9\-]{8,16})"),
            "contract_value": _find(r"(?:Giá trị|Value|Tổng)\s*:?\s*([0-9.,]+)"),
        }
    else:
        payload = {
            "invoice_number": _find(r"(?:Số|Invoice\s*(?:No|#)|HĐ)\s*:?\s*([A-Z0-9\-/]+)"),
            "issue_date": _find(r"(?:Ngày|Date)\s*:?\s*(\d{2}[/-]\d{2}[/-]\d{4})"),
            "seller_name": _find(r"(?:Đơn vị bán|Seller|Công ty)\s*:?\s*(.+)"),
            "seller_tax_code": _find(r"(?:MST|Tax\s*Code|Mã số thuế)\s*:?\s*([0-9\-]{8,16})"),
            "buyer_tax_code": _find(r"(?:MST mua|Buyer\s*Tax)\s*:?\s*([0-9\-]{8,16})"),
            "subtotal": _find(r"(?:Cộng tiền hàng|Subtotal)\s*:?\s*([0-9.,]+)"),
            "vat_amount": _find(r"(?:Tiền thuế|VAT)\s*(?:\(\d+%\))?\s*:?\s*([0-9.,]+)"),
            "total_amount": _find(
                r"(?:Tổng (?:tiền )?thanh toán|Total\s*Amount|Grand Total)\s*:?\s*([0-9.,]+)"
            ),
            "line_items": _extract_line_items_heuristic(blocks),
        }

    return schema_cls.model_validate(payload).model_dump()


async def extract_structured_fields(
    *,
    doc_type: str,
    blocks: list[dict],
    tenant_aegis_key: str = "",
) -> ExtractionOutcome:
    """Call Chặng 1 AegisGate with per-tenant virtual key to extract Grounded JSON Schema."""
    settings = get_settings()
    schema_cls, _ = DOC_SCHEMA_MAP.get(doc_type, DOC_SCHEMA_MAP["invoice"])
    api_key = (tenant_aegis_key or settings.aegisgate_api_key).strip()

    if not api_key:
        return ExtractionOutcome(
            data=_heuristic_extract(doc_type, blocks),
            provider="heuristic_fallback",
            cost_usd=0.0,
        )

    blocks_prompt = "\n".join(
        f'[{b["id"]}] (page={b.get("page_number", 1)}, ocr_conf={b.get("conf", 0.9)}) {b["text"]}'
        for b in blocks[:180]
    )
    schema_json = json.dumps(schema_cls.model_json_schema(), ensure_ascii=False)
    system_prompt = (
        "You are an SME Accounting & Document Extraction Engine. "
        f"Extract fields for document type '{doc_type}' from numbered OCR text blocks ONLY. "
        "Every scalar field MUST follow: "
        '{"value": "...", "source_block_ids": ["b1"], "confidence": 0.95}. '
        "Copy block IDs accurately from the OCR block list (`[b1]`, `[b2]`, ...). "
        'If a field is missing in the OCR blocks, set value="", '
        "source_block_ids=[], confidence=0.0. "
        "Return ONLY valid JSON conforming strictly to this JSON Schema:\n"
        f"{schema_json}"
    )

    base_url = settings.aegisgate_base_url.rstrip("/")
    use_env_proxy = not any(
        host in base_url for host in ("localhost", "127.0.0.1", "host.docker.internal")
    )

    async with httpx.AsyncClient(timeout=45.0, trust_env=use_env_proxy) as client:
        resp = await client.post(
            f"{base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                # Prevent L2 semantic cache poisoning across distinct invoices sharing the schema.
                # Exact re-uploads are already deduplicated upstream by Document.file_sha256.
                "X-Cache-Bypass": "true",
            },
            json={
                "model": settings.aegisgate_model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": f"OCR Blocks:\n{blocks_prompt}"},
                ],
                "temperature": 0.0,
                "max_tokens": 1200,
            },
        )
        resp.raise_for_status()

    raw_reply = resp.json().get("choices", [{}])[0].get("message", {}).get("content", "")
    parsed = _extract_json_dict(raw_reply)
    validated = schema_cls.model_validate(parsed).model_dump()
    headers = resp.headers
    provider = headers.get("X-Aegis-Provider", "aegisgate")
    cost_usd = float(headers.get("X-Aegis-Cost-USD", "0") or 0.0)
    saved_usd = float(headers.get("X-Aegis-Saved-USD", "0") or 0.0)
    latency_ms = float(headers.get("X-Aegis-Latency-MS", "0") or 0.0)
    cache_status = headers.get("X-Aegis-Cache-Status", "NONE")
    pii_redacted = headers.get("X-Aegis-PII-Redacted", "none")
    request_id = headers.get("X-Aegis-Request-Id", "")
    fallback_used = headers.get("X-Aegis-Fallback-Used", "false").lower() == "true"
    return ExtractionOutcome(
        data=validated,
        provider=provider,
        cost_usd=cost_usd,
        saved_usd=saved_usd,
        latency_ms=latency_ms,
        cache_status=cache_status,
        pii_redacted=pii_redacted,
        request_id=request_id,
        fallback_used=fallback_used,
    )
