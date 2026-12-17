"""Document upload (202 Accepted), MinIO raw storage, and grounded extraction read endpoints."""

import hashlib
import uuid
from pathlib import Path

import pymupdf
from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from docflow_api.services.enqueue import enqueue_document_job
from docflow_api.services.exporter import build_document_excel, dispatch_signed_webhook
from docflow_core.config import get_settings
from docflow_core.metrics import UPLOADS_TOTAL
from docflow_core.models import (
    AuditLog,
    Document,
    DocumentPage,
    ExtractedField,
    Reconciliation,
    Subscription,
    Tenant,
)
from docflow_core.quota import get_plan_spec, reserve_pages_atomic
from docflow_core.rules import evaluate_document_rules
from docflow_core.session import get_db
from docflow_core.storage import get_storage

router = APIRouter(prefix="/api/v1/documents", tags=["Documents"])

_ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg"}
_ALLOWED_DOC_TYPES = {"invoice", "purchase_order", "delivery_note", "contract"}


class DocumentStatusUpdateInput(BaseModel):
    """Allow human reviewer to approve/update document verification status."""

    status: str = Field(pattern=r"^(EXTRACTED|NEEDS_REVIEW|APPROVED|FAILED)$")


class FieldEditItem(BaseModel):
    """Single manual correction submitted from Split-View UI."""

    field_key: str = Field(min_length=1, max_length=120)
    field_value: str = Field(default="")


class DocumentFieldPatchInput(BaseModel):
    """Batch human-in-the-loop corrections triggering audit logs & rule re-validation."""

    edits: list[FieldEditItem] = Field(min_length=1)
    edited_by: str = Field(default="accountant", min_length=1, max_length=120)


class DocumentApproveInput(BaseModel):
    """Approve extracted document and optionally sign/dispatch webhook."""

    approved_by: str = Field(default="accountant", min_length=1, max_length=120)
    webhook_url: str = Field(default="", max_length=400)
    force: bool = False


def _serialize_document(doc: Document, tenant_slug: str) -> dict:
    return {
        "id": doc.id,
        "tenant_id": doc.tenant_id,
        "tenant_slug": tenant_slug,
        "doc_type": doc.doc_type,
        "file_name": doc.file_name,
        "file_sha256": doc.file_sha256,
        "content_type": doc.content_type,
        "file_size_bytes": doc.file_size_bytes,
        "storage_key": doc.storage_key,
        "page_count": doc.page_count,
        "status": doc.status,
        "retry_count": doc.retry_count,
        "ai_provider": doc.ai_provider,
        "ai_cost_usd": doc.ai_cost_usd,
        "rule_status": doc.rule_status,
        "rule_issues": doc.rule_issues or [],
        "webhook_status": doc.webhook_status,
        "error_message": doc.error_message,
        "created_at": doc.created_at.isoformat(),
        "completed_at": doc.completed_at.isoformat() if doc.completed_at else None,
    }


def _serialize_audit_log(log: AuditLog) -> dict:
    return {
        "id": log.id,
        "field_key": log.field_key,
        "old_value": log.old_value,
        "new_value": log.new_value,
        "edited_by": log.edited_by,
        "edited_at": log.edited_at.isoformat(),
    }


def _serialize_page(page: DocumentPage) -> dict:
    return {
        "id": page.id,
        "page_number": page.page_number,
        "image_storage_key": page.image_storage_key,
        "width_px": page.width_px,
        "height_px": page.height_px,
        "raw_ocr_blocks": page.raw_ocr_blocks,
    }


def _serialize_field(field: ExtractedField) -> dict:
    return {
        "id": field.id,
        "page_number": field.page_number,
        "field_key": field.field_key,
        "field_value": field.field_value,
        "source_block_ids": field.source_block_ids,
        "confidence": round(float(field.confidence), 3),
        "bbox": field.bbox,
        "needs_review": field.needs_review,
        "is_line_item": field.is_line_item,
    }


async def _get_or_create_tenant(db: AsyncSession, tenant_slug: str) -> Tenant:
    settings = get_settings()
    clean_slug = tenant_slug.strip().lower() or "default-sme"
    tenant = (
        await db.execute(select(Tenant).where(Tenant.slug == clean_slug))
    ).scalar_one_or_none()
    if tenant is None:
        free_spec = get_plan_spec("free")
        tenant = Tenant(
            name=clean_slug.replace("-", " ").title(),
            slug=clean_slug,
            aegis_virtual_key=settings.aegisgate_api_key,
            plan=free_spec.code,
            monthly_page_quota=free_spec.monthly_page_quota,
        )
        try:
            db.add(tenant)
            await db.flush()
            db.add(
                Subscription(
                    tenant_id=tenant.id,
                    plan=free_spec.code,
                    monthly_page_quota=free_spec.monthly_page_quota,
                    status="active",
                )
            )
            await db.commit()
            await db.refresh(tenant)
        except IntegrityError:
            await db.rollback()
            tenant = (
                await db.execute(select(Tenant).where(Tenant.slug == clean_slug))
            ).scalar_one()
    return tenant


def _estimate_page_count(raw_bytes: bytes, ext: str) -> int:
    if ext != ".pdf":
        return 1
    try:
        with pymupdf.open(stream=raw_bytes, filetype="pdf") as pdf:
            return max(1, len(pdf))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid PDF document: {exc}") from exc


@router.post("/upload", status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    file: UploadFile = File(...),
    tenant_slug: str = Form(default="default-sme"),
    doc_type: str = Form(default="invoice"),
    wait: bool = Form(default=False),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Validate format/size (<=20MB), deduplicate via SHA-256, upload to MinIO, and queue OCR."""
    settings = get_settings()
    clean_doc_type = doc_type.strip().lower()
    if clean_doc_type not in _ALLOWED_DOC_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported doc_type '{doc_type}'. Allowed: {sorted(_ALLOWED_DOC_TYPES)}",
        )

    filename = Path(file.filename or "upload.pdf").name
    ext = Path(filename).suffix.lower()
    if ext not in _ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=415,
            detail=f"Unsupported file extension '{ext}'. Allowed: {sorted(_ALLOWED_EXTENSIONS)}",
        )

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")
    if len(raw_bytes) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds {settings.max_upload_mb}MB maximum upload size",
        )

    sha256 = hashlib.sha256(raw_bytes).hexdigest()
    tenant = await _get_or_create_tenant(db, tenant_slug)

    existing = (
        await db.execute(
            select(Document).where(
                Document.tenant_id == tenant.id,
                Document.file_sha256 == sha256,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        UPLOADS_TOTAL.labels(doc_type=existing.doc_type, status="duplicate").inc()
        return {
            "duplicate": True,
            "queue_mode": "deduplicated",
            "document": _serialize_document(existing, tenant.slug),
        }

    est_pages = _estimate_page_count(raw_bytes, ext)
    reserved_ok, used_after = await reserve_pages_atomic(db, tenant.id, est_pages)
    if not reserved_ok:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail={
                "code": "QUOTA_EXCEEDED",
                "message": (
                    f"Monthly page quota exceeded ({used_after}/{tenant.monthly_page_quota} "
                    f"pages used, upload needs {est_pages}). Upgrade plan at /billing."
                ),
                "pages_used_this_month": used_after,
                "monthly_page_quota": tenant.monthly_page_quota,
                "required_pages": est_pages,
                "upgrade_url": "/billing",
            },
        )

    doc_id = str(uuid.uuid4())
    storage_key = f"raw-docs/{tenant.id}/{doc_id}{ext}"
    storage = get_storage()
    try:
        backend_used = await storage.put_bytes(
            storage_key,
            raw_bytes,
            content_type=file.content_type or "application/octet-stream",
        )
    except Exception:
        await db.rollback()
        raise

    doc = Document(
        id=doc_id,
        tenant_id=tenant.id,
        doc_type=clean_doc_type,
        file_name=filename,
        file_sha256=sha256,
        content_type=file.content_type or "application/octet-stream",
        file_size_bytes=len(raw_bytes),
        storage_key=storage_key,
        reserved_pages=est_pages,
        status="UPLOADED",
    )
    db.add(doc)
    await db.commit()
    await db.refresh(doc)

    queue_mode = await enqueue_document_job(doc.id, wait=wait)
    UPLOADS_TOTAL.labels(doc_type=clean_doc_type, status="accepted").inc()
    if wait:
        await db.refresh(doc)

    return {
        "duplicate": False,
        "storage_backend": backend_used,
        "queue_mode": queue_mode,
        "document": _serialize_document(doc, tenant.slug),
    }


@router.get("")
async def list_documents(
    tenant_slug: str | None = Query(default=None),
    doc_type: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=30, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    """List ingested documents ordered by newest first."""
    stmt = (
        select(Document, Tenant.slug)
        .join(Tenant, Document.tenant_id == Tenant.id)
        .order_by(Document.created_at.desc())
        .limit(limit)
    )
    if tenant_slug:
        stmt = stmt.where(Tenant.slug == tenant_slug)
    if doc_type:
        stmt = stmt.where(Document.doc_type == doc_type)
    if status_filter:
        stmt = stmt.where(Document.status == status_filter)

    rows = (await db.execute(stmt)).all()
    return [_serialize_document(doc, slug) for doc, slug in rows]


@router.get("/{doc_id}")
async def get_document_detail(doc_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    """Return full document metadata, OCR pages with blocks, and grounded extracted fields."""
    row = (
        await db.execute(
            select(Document, Tenant.slug)
            .join(Tenant, Document.tenant_id == Tenant.id)
            .where(Document.id == doc_id)
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Document not found")

    doc, slug = row
    pages = (
        await db.execute(
            select(DocumentPage)
            .where(DocumentPage.document_id == doc.id)
            .order_by(DocumentPage.page_number.asc())
        )
    ).scalars().all()
    fields = (
        await db.execute(
            select(ExtractedField)
            .where(ExtractedField.document_id == doc.id)
            .order_by(ExtractedField.page_number.asc(), ExtractedField.created_at.asc())
        )
    ).scalars().all()
    audits = (
        await db.execute(
            select(AuditLog)
            .where(AuditLog.document_id == doc.id)
            .order_by(AuditLog.edited_at.desc())
        )
    ).scalars().all()

    return {
        "document": _serialize_document(doc, slug),
        "pages": [_serialize_page(p) for p in pages],
        "fields": [_serialize_field(f) for f in fields],
        "audit_logs": [_serialize_audit_log(a) for a in audits],
    }


@router.patch("/{doc_id}/fields")
async def patch_document_fields(
    doc_id: str,
    body: DocumentFieldPatchInput,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Save human edits, append audit_logs, and re-run deterministic Rule Engine."""
    row = (
        await db.execute(
            select(Document, Tenant.slug)
            .join(Tenant, Document.tenant_id == Tenant.id)
            .where(Document.id == doc_id)
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Document not found")

    doc, slug = row
    fields = list(
        (
            await db.execute(
                select(ExtractedField)
                .where(ExtractedField.document_id == doc.id)
                .order_by(ExtractedField.page_number.asc(), ExtractedField.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    by_key = {f.field_key: f for f in fields}

    for edit in body.edits:
        new_val = edit.field_value.strip()
        existing = by_key.get(edit.field_key)
        if existing is not None:
            if existing.field_value != new_val:
                db.add(
                    AuditLog(
                        document_id=doc.id,
                        field_key=edit.field_key,
                        old_value=existing.field_value,
                        new_value=new_val,
                        edited_by=body.edited_by.strip(),
                    )
                )
                existing.field_value = new_val
                existing.confidence = 1.0
                existing.needs_review = False
        else:
            db.add(
                AuditLog(
                    document_id=doc.id,
                    field_key=edit.field_key,
                    old_value="",
                    new_value=new_val,
                    edited_by=body.edited_by.strip(),
                )
            )
            created = ExtractedField(
                document_id=doc.id,
                page_number=1,
                field_key=edit.field_key,
                field_value=new_val,
                source_block_ids=[],
                confidence=1.0,
                bbox=None,
                needs_review=False,
                is_line_item=edit.field_key.startswith("line_items["),
            )
            db.add(created)
            fields.append(created)
            by_key[edit.field_key] = created

    await db.flush()
    rule_report = evaluate_document_rules(fields)
    doc.rule_status = rule_report["status"]
    doc.rule_issues = rule_report["issues"]
    if doc.status == "NEEDS_REVIEW" and rule_report["passed"]:
        doc.status = "EXTRACTED"

    await db.commit()
    await db.refresh(doc)

    audits = (
        await db.execute(
            select(AuditLog)
            .where(AuditLog.document_id == doc.id)
            .order_by(AuditLog.edited_at.desc())
        )
    ).scalars().all()
    return {
        "document": _serialize_document(doc, slug),
        "fields": [_serialize_field(f) for f in fields],
        "audit_logs": [_serialize_audit_log(a) for a in audits],
    }


@router.post("/{doc_id}/approve")
async def approve_document(
    doc_id: str,
    body: DocumentApproveInput | None = None,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Approve verified document and emit HMAC-SHA256 signed webhook."""
    req = body or DocumentApproveInput()
    row = (
        await db.execute(
            select(Document, Tenant.slug)
            .join(Tenant, Document.tenant_id == Tenant.id)
            .where(Document.id == doc_id)
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Document not found")

    doc, slug = row
    fields = list(
        (
            await db.execute(
                select(ExtractedField)
                .where(ExtractedField.document_id == doc.id)
                .order_by(ExtractedField.page_number.asc(), ExtractedField.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    rule_report = evaluate_document_rules(fields)
    doc.rule_status = rule_report["status"]
    doc.rule_issues = rule_report["issues"]

    if not rule_report["passed"] and not req.force:
        raise HTTPException(
            status_code=400,
            detail="Document has Rule Engine discrepancies. Resolve violations or pass force=true.",
        )

    doc.status = "APPROVED"
    webhook_res = await dispatch_signed_webhook(
        doc=doc,
        tenant_slug=slug,
        fields=fields,
        approved_by=req.approved_by,
        target_url=req.webhook_url,
    )
    doc.webhook_status = webhook_res["status"]
    await db.commit()
    await db.refresh(doc)
    return {
        "document": _serialize_document(doc, slug),
        "webhook": webhook_res,
    }


@router.get("/{doc_id}/export")
async def export_document_xlsx(
    doc_id: str,
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Export grounded document data, line items, and discrepancies as a 3-sheet .xlsx workbook."""
    row = (
        await db.execute(
            select(Document, Tenant.slug)
            .join(Tenant, Document.tenant_id == Tenant.id)
            .where(Document.id == doc_id)
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Document not found")

    doc, slug = row
    fields = list(
        (
            await db.execute(
                select(ExtractedField)
                .where(ExtractedField.document_id == doc.id)
                .order_by(ExtractedField.page_number.asc(), ExtractedField.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    recs = list(
        (
            await db.execute(
                select(Reconciliation).where(
                    or_(
                        Reconciliation.po_document_id == doc.id,
                        Reconciliation.invoice_document_id == doc.id,
                    )
                )
            )
        )
        .scalars()
        .all()
    )

    xlsx_bytes = build_document_excel(doc, slug, fields, recs)
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="docflow_{doc.id[:8]}.xlsx"',
        },
    )


@router.get("/{doc_id}/pages/{page_number}/image")
async def get_page_image(
    doc_id: str,
    page_number: int,
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Serve rendered PNG page image for frontend Split-View Bounding Box overlay."""
    page = (
        await db.execute(
            select(DocumentPage).where(
                DocumentPage.document_id == doc_id,
                DocumentPage.page_number == page_number,
            )
        )
    ).scalar_one_or_none()
    if page is None:
        raise HTTPException(status_code=404, detail="Rendered page not found")

    data = await get_storage().get_bytes(page.image_storage_key)
    return Response(content=data, media_type="image/png")


@router.patch("/{doc_id}/status")
async def update_document_status(
    doc_id: str,
    body: DocumentStatusUpdateInput,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Update human-in-the-loop verification status (e.g., NEEDS_REVIEW -> APPROVED)."""
    row = (
        await db.execute(
            select(Document, Tenant.slug)
            .join(Tenant, Document.tenant_id == Tenant.id)
            .where(Document.id == doc_id)
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Document not found")
    doc, slug = row
    doc.status = body.status
    await db.commit()
    await db.refresh(doc)
    return _serialize_document(doc, slug)
