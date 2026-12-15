"""Deterministic Python Decimal Rule Engine: Intra-document checks & 2-way PO vs Invoice."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from decimal import Decimal, InvalidOperation

_TAX_CODE_RE = re.compile(r"^\d{10}(?:-\d{3})?$")
_DECIMAL_DOT_RE = re.compile(r"^[+-]?[\d,]*\.\d{1,2}$")
_DECIMAL_COMMA_RE = re.compile(r"^[+-]?[\d.]*,\d{1,2}$")
_LINE_KEY_RE = re.compile(r"^line_items\[(\d+)\]\.(name|qty|unit_price|amount)$")


def parse_decimal_amount(raw: str | int | float | Decimal | None) -> Decimal | None:
    """Parse formatted VND/USD numeric strings into exact Python Decimal."""
    if raw is None:
        return None
    if isinstance(raw, Decimal):
        return raw
    if isinstance(raw, int):
        return Decimal(raw)
    if isinstance(raw, float):
        return Decimal(str(raw))

    cleaned = str(raw).strip()
    if not cleaned:
        return None
    cleaned = re.sub(r"(?i)(?:vnđ|vnd|usd|\$|đ|\s)", "", cleaned)
    if not cleaned:
        return None

    if _DECIMAL_DOT_RE.match(cleaned):
        normalized = cleaned.replace(",", "")
    elif _DECIMAL_COMMA_RE.match(cleaned):
        normalized = cleaned.replace(".", "").replace(",", ".")
    else:
        normalized = cleaned.replace(",", "").replace(".", "")

    try:
        return Decimal(normalized)
    except InvalidOperation:
        return None


def is_usd_or_fractional(raw_values: Iterable[str]) -> bool:
    """Choose 0.01 rounding tolerance when USD or decimal-cent values appear, else 1 VND."""
    for val in raw_values:
        s = str(val or "").strip()
        if not s:
            continue
        if "$" in s or "USD" in s.upper():
            return True
        parsed = parse_decimal_amount(s)
        if parsed is not None and parsed != parsed.to_integral_value():
            return True
    return False


def rounding_tolerance(raw_values: Iterable[str]) -> Decimal:
    """Allow <= 1 VND or <= 0.01 USD rounding difference per Week 8 accounting spec."""
    return Decimal("0.01") if is_usd_or_fractional(raw_values) else Decimal("1")


def normalize_vn_text(text: str) -> str:
    """Lowercase and strip Vietnamese diacritics + punctuation for fuzzy item matching."""
    nfd = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    stripped = "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", stripped.lower()).strip()


def item_token_similarity(a: str, b: str) -> float:
    """Compute Jaccard + overlap coefficient between normalized product descriptions."""
    ta = set(normalize_vn_text(a).split())
    tb = set(normalize_vn_text(b).split())
    if not ta or not tb:
        return 0.0
    inter = len(ta & tb)
    if inter == 0:
        return 0.0
    jaccard = inter / len(ta | tb)
    containment = inter / min(len(ta), len(tb))
    return round(0.6 * jaccard + 0.4 * containment, 4)


def fields_to_structured_dict(fields: Iterable) -> dict:
    """Convert flat ExtractedField rows into {scalars, line_items} lookup dict."""
    scalars: dict[str, str] = {}
    lines: dict[int, dict[str, str]] = {}

    for row in fields:
        key = row["field_key"] if isinstance(row, dict) else row.field_key
        val = row["field_value"] if isinstance(row, dict) else row.field_value
        m = _LINE_KEY_RE.match(str(key))
        if m:
            idx = int(m.group(1))
            sub = m.group(2)
            lines.setdefault(idx, {})[sub] = str(val or "").strip()
        else:
            scalars[str(key)] = str(val or "").strip()

    ordered_items = [{"index": idx, **lines[idx]} for idx in sorted(lines)]
    return {"scalars": scalars, "line_items": ordered_items}


def evaluate_document_rules(fields: Iterable) -> dict:
    """Run Week 8 intra-document Decimal math & VN tax-code format validation."""
    structured = fields_to_structured_dict(fields)
    scalars = structured["scalars"]
    line_items = structured["line_items"]

    all_numeric_raws = [
        scalars.get("subtotal", ""),
        scalars.get("vat_amount", ""),
        scalars.get("total_amount", ""),
    ]
    for item in line_items:
        all_numeric_raws.extend(
            [item.get("qty", ""), item.get("unit_price", ""), item.get("amount", "")]
        )
    tol = rounding_tolerance(all_numeric_raws)

    issues: list[dict] = []
    line_amounts: list[Decimal] = []

    for item in line_items:
        idx = item["index"]
        qty = parse_decimal_amount(item.get("qty"))
        unit_price = parse_decimal_amount(item.get("unit_price"))
        amount = parse_decimal_amount(item.get("amount"))
        if amount is not None:
            line_amounts.append(amount)

        if qty is not None and unit_price is not None and amount is not None:
            expected_amt = qty * unit_price
            diff = abs(expected_amt - amount)
            if diff > tol:
                issues.append(
                    {
                        "code": "LINE_ITEM_MATH",
                        "severity": "HIGH",
                        "field_key": f"line_items[{idx}].amount",
                        "expected": str(expected_amt),
                        "actual": str(amount),
                        "difference": str(diff),
                        "message": (
                            f"Line {idx}: qty ({qty}) * unit_price ({unit_price}) = "
                            f"{expected_amt}, differs from amount ({amount}) by {diff}"
                        ),
                    }
                )

    subtotal_dec = parse_decimal_amount(scalars.get("subtotal"))
    if line_amounts and subtotal_dec is not None:
        line_sum = sum(line_amounts, start=Decimal("0"))
        diff = abs(line_sum - subtotal_dec)
        if diff > tol:
            issues.append(
                {
                    "code": "SUBTOTAL_MATCH",
                    "severity": "HIGH",
                    "field_key": "subtotal",
                    "expected": str(line_sum),
                    "actual": str(subtotal_dec),
                    "difference": str(diff),
                    "message": (
                        f"Sum of line items ({line_sum}) does not match "
                        f"subtotal ({subtotal_dec}), diff={diff}"
                    ),
                }
            )

    vat_dec = parse_decimal_amount(scalars.get("vat_amount")) or Decimal("0")
    total_dec = parse_decimal_amount(scalars.get("total_amount"))
    if subtotal_dec is not None and total_dec is not None:
        expected_total = subtotal_dec + vat_dec
        diff = abs(expected_total - total_dec)
        if diff > tol:
            issues.append(
                {
                    "code": "VAT_TOTAL_MATCH",
                    "severity": "CRITICAL",
                    "field_key": "total_amount",
                    "expected": str(expected_total),
                    "actual": str(total_dec),
                    "difference": str(diff),
                    "message": (
                        f"subtotal ({subtotal_dec}) + vat ({vat_dec}) = {expected_total}, "
                        f"differs from total_amount ({total_dec}) by {diff}"
                    ),
                }
            )

    for tax_key in (
        "seller_tax_code",
        "buyer_tax_code",
        "vendor_tax_code",
        "party_a_tax_code",
        "party_b_tax_code",
    ):
        tax_val = scalars.get(tax_key, "").strip()
        if tax_val and not _TAX_CODE_RE.match(tax_val):
            issues.append(
                {
                    "code": "TAX_CODE_FORMAT",
                    "severity": "HIGH",
                    "field_key": tax_key,
                    "expected": "10 or 10-3 digits (VN MST)",
                    "actual": tax_val,
                    "difference": "invalid_format",
                    "message": (
                        f"{tax_key}='{tax_val}' violates VN tax ID regex ^\\d{{10}}(-\\d{{3}})?$"
                    ),
                }
            )

    return {
        "passed": len(issues) == 0,
        "status": "PASSED" if len(issues) == 0 else "FAILED",
        "issues": issues,
        "violating_field_keys": sorted({iss["field_key"] for iss in issues}),
    }


def reconcile_po_and_invoice(po_fields: Iterable, invoice_fields: Iterable) -> dict:
    """2-way matching between Purchase Order (PO) and Invoice using exact Decimal math."""
    po_data = fields_to_structured_dict(po_fields)
    inv_data = fields_to_structured_dict(invoice_fields)
    po_s = po_data["scalars"]
    inv_s = inv_data["scalars"]

    raw_nums = [po_s.get("total_amount", ""), inv_s.get("total_amount", "")]
    for item in po_data["line_items"] + inv_data["line_items"]:
        raw_nums.extend([item.get("unit_price", ""), item.get("amount", "")])
    tol = rounding_tolerance(raw_nums)

    discrepancies: list[dict] = []

    po_seller_tax = (po_s.get("vendor_tax_code") or po_s.get("seller_tax_code") or "").strip()
    inv_seller_tax = (inv_s.get("seller_tax_code") or inv_s.get("vendor_tax_code") or "").strip()
    if po_seller_tax and inv_seller_tax and po_seller_tax != inv_seller_tax:
        discrepancies.append(
            {
                "code": "TAX_ID_MISMATCH",
                "severity": "CRITICAL",
                "field_key": "seller_tax_code",
                "po_value": po_seller_tax,
                "invoice_value": inv_seller_tax,
                "message": (
                    f"Vendor/Seller Tax ID mismatch: PO='{po_seller_tax}' "
                    f"vs Invoice='{inv_seller_tax}'"
                ),
            }
        )

    po_buyer_tax = po_s.get("buyer_tax_code", "").strip()
    inv_buyer_tax = inv_s.get("buyer_tax_code", "").strip()
    if po_buyer_tax and inv_buyer_tax and po_buyer_tax != inv_buyer_tax:
        discrepancies.append(
            {
                "code": "TAX_ID_MISMATCH",
                "severity": "CRITICAL",
                "field_key": "buyer_tax_code",
                "po_value": po_buyer_tax,
                "invoice_value": inv_buyer_tax,
                "message": (
                    f"Buyer Tax ID mismatch: PO='{po_buyer_tax}' "
                    f"vs Invoice='{inv_buyer_tax}'"
                ),
            }
        )

    matched_po_indices: set[int] = set()
    line_comparisons: list[dict] = []

    for inv_item in inv_data["line_items"]:
        inv_name = inv_item.get("name", "")
        best_po = None
        best_sim = 0.0
        for po_item in po_data["line_items"]:
            if po_item["index"] in matched_po_indices:
                continue
            sim = item_token_similarity(inv_name, po_item.get("name", ""))
            if sim > best_sim:
                best_sim = sim
                best_po = po_item

        inv_qty = parse_decimal_amount(inv_item.get("qty"))
        inv_price = parse_decimal_amount(inv_item.get("unit_price"))
        inv_amt = parse_decimal_amount(inv_item.get("amount"))

        if best_po is None or best_sim < 0.55:
            issue_codes = ["UNORDERED_ITEM"]
            discrepancies.append(
                {
                    "code": "UNORDERED_ITEM",
                    "severity": "CRITICAL",
                    "field_key": f"line_items[{inv_item['index']}].name",
                    "po_value": "(not in PO)",
                    "invoice_value": inv_name,
                    "message": f"Invoice item '{inv_name}' does not exist in Purchase Order",
                }
            )
            line_comparisons.append(
                {
                    "invoice_index": inv_item["index"],
                    "po_index": None,
                    "item_name_invoice": inv_name,
                    "item_name_po": None,
                    "similarity": best_sim,
                    "po_qty": None,
                    "invoice_qty": str(inv_qty) if inv_qty is not None else "",
                    "po_unit_price": None,
                    "invoice_unit_price": str(inv_price) if inv_price is not None else "",
                    "po_amount": None,
                    "invoice_amount": str(inv_amt) if inv_amt is not None else "",
                    "issues": issue_codes,
                }
            )
            continue

        matched_po_indices.add(best_po["index"])
        po_qty = parse_decimal_amount(best_po.get("qty"))
        po_price = parse_decimal_amount(best_po.get("unit_price"))
        po_amt = parse_decimal_amount(best_po.get("amount"))
        issue_codes: list[str] = []

        if po_price is not None and inv_price is not None and (inv_price - po_price) > tol:
            issue_codes.append("PRICE_MISMATCH")
            discrepancies.append(
                {
                    "code": "PRICE_MISMATCH",
                    "severity": "HIGH",
                    "field_key": f"line_items[{inv_item['index']}].unit_price",
                    "po_value": str(po_price),
                    "invoice_value": str(inv_price),
                    "message": (
                        f"'{inv_name}': Invoice unit price ({inv_price}) exceeds "
                        f"PO unit price ({po_price})"
                    ),
                }
            )

        if po_qty is not None and inv_qty is not None and inv_qty > po_qty:
            issue_codes.append("QTY_OVERBILLED")
            discrepancies.append(
                {
                    "code": "QTY_OVERBILLED",
                    "severity": "HIGH",
                    "field_key": f"line_items[{inv_item['index']}].qty",
                    "po_value": str(po_qty),
                    "invoice_value": str(inv_qty),
                    "message": (
                        f"'{inv_name}': Invoice qty ({inv_qty}) exceeds PO qty ({po_qty})"
                    ),
                }
            )

        line_comparisons.append(
            {
                "invoice_index": inv_item["index"],
                "po_index": best_po["index"],
                "item_name_invoice": inv_name,
                "item_name_po": best_po.get("name", ""),
                "similarity": best_sim,
                "po_qty": str(po_qty) if po_qty is not None else "",
                "invoice_qty": str(inv_qty) if inv_qty is not None else "",
                "po_unit_price": str(po_price) if po_price is not None else "",
                "invoice_unit_price": str(inv_price) if inv_price is not None else "",
                "po_amount": str(po_amt) if po_amt is not None else "",
                "invoice_amount": str(inv_amt) if inv_amt is not None else "",
                "issues": issue_codes,
            }
        )

    po_total_dec = parse_decimal_amount(po_s.get("total_amount")) or Decimal("0")
    inv_total_dec = parse_decimal_amount(inv_s.get("total_amount")) or Decimal("0")
    variance_dec = inv_total_dec - po_total_dec

    return {
        "status": "MATCHED" if len(discrepancies) == 0 else "DISCREPANCY",
        "po_total": str(po_total_dec),
        "invoice_total": str(inv_total_dec),
        "variance_amount": str(variance_dec),
        "line_comparisons": line_comparisons,
        "discrepancies": discrepancies,
    }
