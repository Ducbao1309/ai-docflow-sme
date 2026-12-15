"""2-way PO vs Invoice reconciliation endpoints and exception approval decisions."""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from docflow_api.services.rules.matching_rules import reconcile_po_and_invoice
from docflow_core.models import Document, ExtractedField, Reconciliation
from docflow_core.session import get_db

router = APIRouter(prefix="/api/v1/reconciliations", tags=["Reconciliations"])


class CreateReconciliationInput(BaseModel):
    """Pair a Purchase Order document with an Invoice document for 2-way matching."""

    po_document_id: str = Field(min_length=4)
    invoice_document_id: str = Field(min_length=4)


class ReconciliationDecisionInput(BaseModel):
    """Accountant resolution for reconciliation discrepancies."""

    decision: str = Field(pattern=r"^(APPROVED_WITH_EXCEPTION|REJECTED|MATCHED)$")
    note: str = Field(default="", max_length=500)
    decided_by: str = Field(default="accountant", min_length=1, max_length=120)


def _serialize_reconciliation(
    rec: Reconciliation,
    po_doc: Document | None = None,
    inv_doc: Document | None = None,
) -> dict:
    return {
        "id": rec.id,
        "tenant_id": rec.tenant_id,
        "po_document_id": rec.po_document_id,
        "invoice_document_id": rec.invoice_document_id,
        "po_file_name": po_doc.file_name if po_doc else None,
        "invoice_file_name": inv_doc.file_name if inv_doc else None,
        "status": rec.status,
        "po_total": rec.po_total,
        "invoice_total": rec.invoice_total,
        "variance_amount": rec.variance_amount,
        "line_comparisons": rec.line_comparisons,
        "discrepancies": rec.discrepancies,
        "decision_note": rec.decision_note,
        "decided_by": rec.decided_by,
        "decided_at": rec.decided_at.isoformat() if rec.decided_at else None,
        "created_at": rec.created_at.isoformat(),
    }


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_reconciliation(
    body: CreateReconciliationInput,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Run deterministic Decimal 2-way matching between a Purchase Order and an Invoice."""
    po_doc = (
        await db.execute(select(Document).where(Document.id == body.po_document_id))
    ).scalar_one_or_none()
    inv_doc = (
        await db.execute(select(Document).where(Document.id == body.invoice_document_id))
    ).scalar_one_or_none()

    if po_doc is None or inv_doc is None:
        raise HTTPException(status_code=404, detail="PO or Invoice document not found")
    if po_doc.tenant_id != inv_doc.tenant_id:
        raise HTTPException(
            status_code=400, detail="PO and Invoice must belong to the same tenant"
        )

    po_fields = (
        await db.execute(
            select(ExtractedField).where(ExtractedField.document_id == po_doc.id)
        )
    ).scalars().all()
    inv_fields = (
        await db.execute(
            select(ExtractedField).where(ExtractedField.document_id == inv_doc.id)
        )
    ).scalars().all()

    result = reconcile_po_and_invoice(po_fields, inv_fields)
    rec = Reconciliation(
        tenant_id=inv_doc.tenant_id,
        po_document_id=po_doc.id,
        invoice_document_id=inv_doc.id,
        status=result["status"],
        po_total=result["po_total"],
        invoice_total=result["invoice_total"],
        variance_amount=result["variance_amount"],
        line_comparisons=result["line_comparisons"],
        discrepancies=result["discrepancies"],
    )
    db.add(rec)
    await db.commit()
    await db.refresh(rec)
    return _serialize_reconciliation(rec, po_doc, inv_doc)


@router.get("")
async def list_reconciliations(
    limit: int = Query(default=30, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    """List PO vs Invoice reconciliations newest first."""
    recs = (
        await db.execute(
            select(Reconciliation).order_by(Reconciliation.created_at.desc()).limit(limit)
        )
    ).scalars().all()
    doc_ids = {r.po_document_id for r in recs} | {r.invoice_document_id for r in recs}
    docs_map: dict[str, Document] = {}
    if doc_ids:
        docs = (await db.execute(select(Document).where(Document.id.in_(doc_ids)))).scalars().all()
        docs_map = {d.id: d for d in docs}
    return [
        _serialize_reconciliation(
            r,
            docs_map.get(r.po_document_id),
            docs_map.get(r.invoice_document_id),
        )
        for r in recs
    ]


@router.get("/{rec_id}")
async def get_reconciliation_detail(
    rec_id: str,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Fetch line-by-line PO vs Invoice comparison and discrepancies."""
    rec = (
        await db.execute(select(Reconciliation).where(Reconciliation.id == rec_id))
    ).scalar_one_or_none()
    if rec is None:
        raise HTTPException(status_code=404, detail="Reconciliation not found")

    po_doc = (
        await db.execute(select(Document).where(Document.id == rec.po_document_id))
    ).scalar_one_or_none()
    inv_doc = (
        await db.execute(select(Document).where(Document.id == rec.invoice_document_id))
    ).scalar_one_or_none()
    return _serialize_reconciliation(rec, po_doc, inv_doc)


@router.post("/{rec_id}/decide")
async def decide_reconciliation(
    rec_id: str,
    body: ReconciliationDecisionInput,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Approve with exception or reject a PO vs Invoice reconciliation."""
    rec = (
        await db.execute(select(Reconciliation).where(Reconciliation.id == rec_id))
    ).scalar_one_or_none()
    if rec is None:
        raise HTTPException(status_code=404, detail="Reconciliation not found")

    rec.status = body.decision
    rec.decision_note = body.note.strip() or None
    rec.decided_by = body.decided_by.strip()
    rec.decided_at = datetime.now(UTC)
    await db.commit()
    await db.refresh(rec)

    po_doc = (
        await db.execute(select(Document).where(Document.id == rec.po_document_id))
    ).scalar_one_or_none()
    inv_doc = (
        await db.execute(select(Document).where(Document.id == rec.invoice_document_id))
    ).scalar_one_or_none()
    return _serialize_reconciliation(rec, po_doc, inv_doc)
