"""Strict Pydantic extraction schemas requiring source_block_ids for Grounding."""

from pydantic import BaseModel, Field


class GroundedValue(BaseModel):
    """Extracted scalar field anchored back to OCR block IDs and confidence."""

    value: str = ""
    source_block_ids: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)


class LineItemExtraction(BaseModel):
    """Single invoice/PO table line item anchored to OCR blocks."""

    name: GroundedValue = Field(default_factory=GroundedValue)
    qty: GroundedValue = Field(default_factory=GroundedValue)
    unit_price: GroundedValue = Field(default_factory=GroundedValue)
    amount: GroundedValue = Field(default_factory=GroundedValue)


class InvoiceExtraction(BaseModel):
    """Structured schema for VAT invoices (Hóa đơn GTGT / Commercial Invoice)."""

    invoice_number: GroundedValue = Field(default_factory=GroundedValue)
    issue_date: GroundedValue = Field(default_factory=GroundedValue)
    seller_name: GroundedValue = Field(default_factory=GroundedValue)
    seller_tax_code: GroundedValue = Field(default_factory=GroundedValue)
    buyer_tax_code: GroundedValue = Field(default_factory=GroundedValue)
    subtotal: GroundedValue = Field(default_factory=GroundedValue)
    vat_amount: GroundedValue = Field(default_factory=GroundedValue)
    total_amount: GroundedValue = Field(default_factory=GroundedValue)
    line_items: list[LineItemExtraction] = Field(default_factory=list)


class PurchaseOrderExtraction(BaseModel):
    """Structured schema for Purchase Orders (Đơn đặt hàng / PO)."""

    po_number: GroundedValue = Field(default_factory=GroundedValue)
    issue_date: GroundedValue = Field(default_factory=GroundedValue)
    vendor_name: GroundedValue = Field(default_factory=GroundedValue)
    vendor_tax_code: GroundedValue = Field(default_factory=GroundedValue)
    buyer_tax_code: GroundedValue = Field(default_factory=GroundedValue)
    total_amount: GroundedValue = Field(default_factory=GroundedValue)
    line_items: list[LineItemExtraction] = Field(default_factory=list)


class DeliveryNoteExtraction(BaseModel):
    """Structured schema for Delivery Notes / Warehouse Receipts (Phiếu giao/nhập kho)."""

    delivery_note_number: GroundedValue = Field(default_factory=GroundedValue)
    issue_date: GroundedValue = Field(default_factory=GroundedValue)
    po_number: GroundedValue = Field(default_factory=GroundedValue)
    vendor_name: GroundedValue = Field(default_factory=GroundedValue)
    total_amount: GroundedValue = Field(default_factory=GroundedValue)
    line_items: list[LineItemExtraction] = Field(default_factory=list)


class ContractExtraction(BaseModel):
    """Structured schema for commercial SME Contracts."""

    contract_number: GroundedValue = Field(default_factory=GroundedValue)
    effective_date: GroundedValue = Field(default_factory=GroundedValue)
    party_a_name: GroundedValue = Field(default_factory=GroundedValue)
    party_a_tax_code: GroundedValue = Field(default_factory=GroundedValue)
    party_b_tax_code: GroundedValue = Field(default_factory=GroundedValue)
    contract_value: GroundedValue = Field(default_factory=GroundedValue)


DOC_SCHEMA_MAP: dict[str, tuple[type[BaseModel], tuple[str, ...]]] = {
    "invoice": (InvoiceExtraction, ("invoice_number", "seller_tax_code", "total_amount")),
    "purchase_order": (
        PurchaseOrderExtraction,
        ("po_number", "vendor_tax_code", "total_amount"),
    ),
    "delivery_note": (DeliveryNoteExtraction, ("delivery_note_number", "total_amount")),
    "contract": (ContractExtraction, ("contract_number", "party_a_tax_code", "contract_value")),
}
