"""Intra-document Decimal accounting validation rules (Math, Subtotal, VAT/Total, VN Tax ID)."""

from docflow_core.rules import evaluate_document_rules, parse_decimal_amount

__all__ = ["evaluate_document_rules", "parse_decimal_amount"]
