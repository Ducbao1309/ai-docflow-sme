"""SQLAlchemy async ORM models: tenants, documents, document_pages, and extracted_fields."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _default_period_end() -> datetime:
    return datetime.now(UTC) + timedelta(days=30)


def _uuid() -> str:
    return str(uuid.uuid4())


JSONType = JSON().with_variant(JSONB, "postgresql")


class Base(DeclarativeBase):
    """Declarative base for AI DocFlow SME tables."""


class Tenant(Base):
    """Multi-tenant SME company with isolated AegisGate virtual API key."""

    __tablename__ = "tenants"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    aegis_virtual_key: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    aegis_key_id: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    plan: Mapped[str] = mapped_column(String(24), default="free", nullable=False)
    pages_used_this_month: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    monthly_page_quota: Mapped[int] = mapped_column(Integer, default=50, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    documents: Mapped[list["Document"]] = relationship(
        back_populates="tenant", cascade="all, delete-orphan"
    )
    subscription: Mapped["Subscription | None"] = relationship(
        back_populates="tenant", uselist=False, cascade="all, delete-orphan"
    )
    payment_events: Mapped[list["PaymentEvent"]] = relationship(
        back_populates="tenant", cascade="all, delete-orphan"
    )


class Document(Base):
    """Uploaded invoice, purchase order, delivery note, or contract awaiting/after OCR."""

    __tablename__ = "documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    tenant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    doc_type: Mapped[str] = mapped_column(
        String(32), default="invoice", nullable=False, index=True
    )  # invoice | purchase_order | delivery_note | contract
    file_name: Mapped[str] = mapped_column(String(260), nullable=False)
    file_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    content_type: Mapped[str] = mapped_column(
        String(120), default="application/pdf", nullable=False
    )
    file_size_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    storage_key: Mapped[str] = mapped_column(String(300), nullable=False)
    page_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reserved_pages: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(
        String(24), default="UPLOADED", nullable=False, index=True
    )  # UPLOADED | PROCESSING | EXTRACTED | NEEDS_REVIEW | APPROVED | FAILED
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    ai_provider: Mapped[str | None] = mapped_column(String(40), nullable=True)
    ai_cost_usd: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    rule_status: Mapped[str] = mapped_column(String(24), default="PENDING", nullable=False)
    rule_issues: Mapped[list[dict]] = mapped_column(JSONType, default=list, nullable=False)
    webhook_status: Mapped[str] = mapped_column(String(24), default="NONE", nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    tenant: Mapped[Tenant] = relationship(back_populates="documents")
    pages: Mapped[list["DocumentPage"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )
    fields: Mapped[list["ExtractedField"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )
    audit_logs: Mapped[list["AuditLog"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "file_sha256", name="uq_doc_tenant_sha256"),
        Index("ix_docs_tenant_status", "tenant_id", "status"),
    )


class DocumentPage(Base):
    """Rendered raster page image and OCR text blocks with normalized [0..1] boxes."""

    __tablename__ = "document_pages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    document_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    image_storage_key: Mapped[str] = mapped_column(String(300), nullable=False)
    width_px: Mapped[int] = mapped_column(Integer, nullable=False)
    height_px: Mapped[int] = mapped_column(Integer, nullable=False)
    raw_ocr_blocks: Mapped[list[dict]] = mapped_column(JSONType, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    document: Mapped[Document] = relationship(back_populates="pages")


class ExtractedField(Base):
    """Grounded extracted schema field linked to normalized bounding box [x1, y1, x2, y2]."""

    __tablename__ = "extracted_fields"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    document_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    page_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    field_key: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    field_value: Mapped[str] = mapped_column(Text, default="", nullable=False)
    source_block_ids: Mapped[list[str]] = mapped_column(JSONType, default=list, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    bbox: Mapped[list[float] | None] = mapped_column(JSONType, nullable=True)
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_line_item: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    document: Mapped[Document] = relationship(back_populates="fields")


class AuditLog(Base):
    """Immutable audit trail of manual human-in-the-loop field edits."""

    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    document_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    field_key: Mapped[str] = mapped_column(String(120), nullable=False)
    old_value: Mapped[str] = mapped_column(Text, default="", nullable=False)
    new_value: Mapped[str] = mapped_column(Text, default="", nullable=False)
    edited_by: Mapped[str] = mapped_column(String(120), default="accountant", nullable=False)
    edited_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )

    document: Mapped[Document] = relationship(back_populates="audit_logs")


class Reconciliation(Base):
    """2-way PO vs Invoice reconciliation result with line-item comparisons."""

    __tablename__ = "reconciliations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    tenant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    po_document_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    invoice_document_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(
        String(32), default="MATCHED", nullable=False, index=True
    )  # MATCHED | DISCREPANCY | APPROVED_WITH_EXCEPTION | REJECTED
    po_total: Mapped[str] = mapped_column(String(40), default="0", nullable=False)
    invoice_total: Mapped[str] = mapped_column(String(40), default="0", nullable=False)
    variance_amount: Mapped[str] = mapped_column(String(40), default="0", nullable=False)
    line_comparisons: Mapped[list[dict]] = mapped_column(JSONType, default=list, nullable=False)
    discrepancies: Mapped[list[dict]] = mapped_column(JSONType, default=list, nullable=False)
    decision_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )


class Subscription(Base):
    """Per-tenant subscription plan, monthly page quota, and billing period state."""

    __tablename__ = "subscriptions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    tenant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenants.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    plan: Mapped[str] = mapped_column(String(24), default="free", nullable=False)
    monthly_page_quota: Mapped[int] = mapped_column(Integer, default=50, nullable=False)
    status: Mapped[str] = mapped_column(
        String(24), default="active", nullable=False
    )  # active | past_due | canceled
    current_period_end: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_default_period_end, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

    tenant: Mapped[Tenant] = relationship(back_populates="subscription")


class PaymentEvent(Base):
    """Idempotent webhook ledger keyed by unique external_event_id."""

    __tablename__ = "payment_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    tenant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    provider: Mapped[str] = mapped_column(String(24), nullable=False)  # payos | stripe
    external_event_id: Mapped[str] = mapped_column(
        String(120), unique=True, nullable=False, index=True
    )
    target_plan: Mapped[str] = mapped_column(String(24), default="pro", nullable=False)
    amount: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    currency: Mapped[str] = mapped_column(String(12), default="VND", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="PROCESSED", nullable=False)
    processed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )

    tenant: Mapped[Tenant] = relationship(back_populates="payment_events")
