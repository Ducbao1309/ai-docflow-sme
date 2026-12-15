"""Week 8 tests: Decimal Rule Engine, AuditLog, 3-sheet Excel export, HMAC webhook & PO match."""

import hashlib
import hmac
import json
from io import BytesIO

import pymupdf
import pytest
from openpyxl import load_workbook

from docflow_api.services.rules.invoice_rules import evaluate_document_rules, parse_decimal_amount
from docflow_api.services.rules.matching_rules import reconcile_po_and_invoice
from docflow_core.config import get_settings


def _build_pdf(lines: list[str]) -> bytes:
    pdf = pymupdf.open()
    page = pdf.new_page(width=595, height=842)
    y = 54
    for ln in lines:
        page.insert_text((48, y), ln, fontsize=11.5, fontname="helv")
        y += 22
    data = pdf.tobytes()
    pdf.close()
    return data


def test_decimal_invoice_rules_rounding_boundary_and_errors():
    assert str(parse_decimal_amount("15.400.000")) == "15400000"
    assert str(parse_decimal_amount("$1,250.50")) == "1250.50"

    valid_1vnd_rounding = evaluate_document_rules(
        [
            {"field_key": "seller_tax_code", "field_value": "0312345678"},
            {"field_key": "buyer_tax_code", "field_value": "0108877665-001"},
            {"field_key": "line_items[1].qty", "field_value": "3"},
            {"field_key": "line_items[1].unit_price", "field_value": "100,000"},
            {"field_key": "line_items[1].amount", "field_value": "300,001"},
            {"field_key": "subtotal", "field_value": "300,001"},
            {"field_key": "vat_amount", "field_value": "30,000"},
            {"field_key": "total_amount", "field_value": "330,001"},
        ]
    )
    assert valid_1vnd_rounding["passed"] is True
    assert valid_1vnd_rounding["status"] == "PASSED"

    valid_usd_rounding = evaluate_document_rules(
        [
            {"field_key": "seller_tax_code", "field_value": "0312345678"},
            {"field_key": "line_items[1].qty", "field_value": "2"},
            {"field_key": "line_items[1].unit_price", "field_value": "10.50"},
            {"field_key": "line_items[1].amount", "field_value": "21.01"},
            {"field_key": "subtotal", "field_value": "21.01"},
            {"field_key": "vat_amount", "field_value": "2.10"},
            {"field_key": "total_amount", "field_value": "23.11"},
        ]
    )
    assert valid_usd_rounding["passed"] is True

    mismatch_50k = evaluate_document_rules(
        [
            {"field_key": "seller_tax_code", "field_value": "03123"},
            {"field_key": "line_items[1].qty", "field_value": "4"},
            {"field_key": "line_items[1].unit_price", "field_value": "3,500,000"},
            {"field_key": "line_items[1].amount", "field_value": "14,000,000"},
            {"field_key": "subtotal", "field_value": "14,050,000"},
            {"field_key": "vat_amount", "field_value": "1,400,000"},
            {"field_key": "total_amount", "field_value": "15,400,000"},
        ]
    )
    assert mismatch_50k["passed"] is False
    codes = {i["code"] for i in mismatch_50k["issues"]}
    assert {"TAX_CODE_FORMAT", "SUBTOTAL_MATCH", "VAT_TOTAL_MATCH"} <= codes


def test_2way_matching_rules_detect_all_4_discrepancy_types():
    po_fields = [
        {"field_key": "vendor_tax_code", "field_value": "0312345678"},
        {"field_key": "buyer_tax_code", "field_value": "0108877665"},
        {"field_key": "total_amount", "field_value": "15,400,000"},
        {"field_key": "line_items[1].name", "field_value": "Ổ cứng Enterprise SSD NVMe 2TB"},
        {"field_key": "line_items[1].qty", "field_value": "4"},
        {"field_key": "line_items[1].unit_price", "field_value": "3,500,000"},
        {"field_key": "line_items[1].amount", "field_value": "14,000,000"},
    ]
    inv_fields = [
        {"field_key": "seller_tax_code", "field_value": "0399999999"},
        {"field_key": "buyer_tax_code", "field_value": "0108877665"},
        {"field_key": "total_amount", "field_value": "24,200,000"},
        {"field_key": "line_items[1].name", "field_value": "O cung Enterprise SSD NVMe 2TB"},
        {"field_key": "line_items[1].qty", "field_value": "5"},
        {"field_key": "line_items[1].unit_price", "field_value": "3,800,000"},
        {"field_key": "line_items[1].amount", "field_value": "19,000,000"},
        {"field_key": "line_items[2].name", "field_value": "Express VIP Handling Fee"},
        {"field_key": "line_items[2].qty", "field_value": "1"},
        {"field_key": "line_items[2].unit_price", "field_value": "3,000,000"},
        {"field_key": "line_items[2].amount", "field_value": "3,000,000"},
    ]
    res = reconcile_po_and_invoice(po_fields, inv_fields)
    assert res["status"] == "DISCREPANCY"
    codes = {d["code"] for d in res["discrepancies"]}
    assert codes == {"TAX_ID_MISMATCH", "QTY_OVERBILLED", "PRICE_MISMATCH", "UNORDERED_ITEM"}


@pytest.mark.asyncio
async def test_human_edit_audit_rule_recheck_excel_export_hmac_and_reconciliation(client):
    po_pdf = _build_pdf(
        [
            "PURCHASE ORDER",
            "PO No: PO-2026-888",
            "Date: 10/12/2026",
            "Vendor: Saigon Tech",
            "MST: 0312345678",
            "Buyer Tax: 0108877665",
            "Item 1: Enterprise SSD NVMe 2TB | Qty: 4 | Unit Price: 3,500,000 | Amount: 14,000,000",
            "Total Amount: 15,400,000",
        ]
    )
    bad_inv_pdf = _build_pdf(
        [
            "VAT INVOICE",
            "Invoice No: INV-2026-888",
            "Date: 12/12/2026",
            "Seller: Saigon Tech",
            "MST: 0312345678",
            "Buyer Tax: 0108877665",
            "Item 1: Enterprise SSD NVMe 2TB | Qty: 5 | Unit Price: 3,500,000 | Amount: 17,500,000",
            "Subtotal: 17,500,000",
            "VAT (10%): 1,750,000",
            "Total Amount: 19,200,000",
        ]
    )

    po_up = await client.post(
        "/api/v1/documents/upload",
        files={"file": ("po_888.pdf", po_pdf, "application/pdf")},
        data={"tenant_slug": "week8-sme", "doc_type": "purchase_order", "wait": "true"},
    )
    assert po_up.status_code == 202
    po_id = po_up.json()["document"]["id"]

    inv_up = await client.post(
        "/api/v1/documents/upload",
        files={"file": ("inv_888.pdf", bad_inv_pdf, "application/pdf")},
        data={"tenant_slug": "week8-sme", "doc_type": "invoice", "wait": "true"},
    )
    assert inv_up.status_code == 202
    inv_doc = inv_up.json()["document"]
    inv_id = inv_doc["id"]
    assert inv_doc["rule_status"] == "FAILED"

    blocked_approve = await client.post(f"/api/v1/documents/{inv_id}/approve", json={})
    assert blocked_approve.status_code == 400

    patched = await client.patch(
        f"/api/v1/documents/{inv_id}/fields",
        json={
            "edits": [{"field_key": "total_amount", "field_value": "19,250,000"}],
            "edited_by": "ketoan@sme.vn",
        },
    )
    assert patched.status_code == 200
    assert patched.json()["document"]["rule_status"] == "PASSED"
    assert len(patched.json()["audit_logs"]) == 1
    assert patched.json()["audit_logs"][0]["new_value"] == "19,250,000"

    approved = await client.post(
        f"/api/v1/documents/{inv_id}/approve",
        json={"approved_by": "ketoan@sme.vn"},
    )
    assert approved.status_code == 200
    app_data = approved.json()
    assert app_data["document"]["status"] == "APPROVED"
    webhook_payload = json.dumps(
        app_data["webhook"]["payload"], ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")
    expected_sig = (
        "sha256="
        + hmac.new(
            get_settings().webhook_hmac_secret.encode("utf-8"),
            webhook_payload,
            hashlib.sha256,
        ).hexdigest()
    )
    assert app_data["webhook"]["signature_header"] == expected_sig

    rec_resp = await client.post(
        "/api/v1/reconciliations",
        json={"po_document_id": po_id, "invoice_document_id": inv_id},
    )
    assert rec_resp.status_code == 201
    rec_data = rec_resp.json()
    assert rec_data["status"] == "DISCREPANCY"
    assert any(d["code"] == "QTY_OVERBILLED" for d in rec_data["discrepancies"])

    decided = await client.post(
        f"/api/v1/reconciliations/{rec_data['id']}/decide",
        json={
            "decision": "APPROVED_WITH_EXCEPTION",
            "note": "Supplier shipped 1 extra spare unit",
            "decided_by": "cfo@sme.vn",
        },
    )
    assert decided.status_code == 200
    assert decided.json()["status"] == "APPROVED_WITH_EXCEPTION"

    xlsx_resp = await client.get(f"/api/v1/documents/{inv_id}/export")
    assert xlsx_resp.status_code == 200
    wb = load_workbook(BytesIO(xlsx_resp.content))
    assert wb.sheetnames == ["Summary", "Line_Items", "Discrepancies"]
    assert wb["Line_Items"]["B2"].value == "Enterprise SSD NVMe 2TB"
