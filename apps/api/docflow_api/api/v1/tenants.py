"""Tenant management endpoints (per-tenant AegisGate Virtual Key provisioning)."""

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from docflow_core.config import get_settings
from docflow_core.models import Document, Subscription, Tenant
from docflow_core.quota import get_plan_spec
from docflow_core.session import get_db

router = APIRouter(prefix="/api/v1/tenants", tags=["Tenants"])


class TenantUpsertInput(BaseModel):
    """Create or update an SME workspace tenant with dedicated AegisGate Virtual Key."""

    name: str = Field(min_length=2, max_length=160)
    slug: str = Field(min_length=2, max_length=80, pattern=r"^[a-z0-9-]+$")
    aegis_virtual_key: str | None = Field(default=None, max_length=200)
    aegis_key_id: str | None = Field(default=None, max_length=80)
    plan: str = Field(default="free", pattern=r"^(free|pro|enterprise)$")


def _mask_key(value: str) -> str:
    if not value:
        return ""
    if len(value) <= 12:
        return "***"
    return f"{value[:10]}...{value[-4:]}"


def serialize_tenant(tenant: Tenant, docs_count: int = 0) -> dict:
    """Serialize tenant safely without exposing raw AegisGate secret."""
    return {
        "id": tenant.id,
        "name": tenant.name,
        "slug": tenant.slug,
        "plan": tenant.plan,
        "pages_used_this_month": tenant.pages_used_this_month,
        "monthly_page_quota": tenant.monthly_page_quota,
        "aegis_key_configured": bool(tenant.aegis_virtual_key),
        "aegis_key_preview": _mask_key(tenant.aegis_virtual_key),
        "aegis_key_id": tenant.aegis_key_id,
        "documents_count": docs_count,
        "created_at": tenant.created_at.isoformat(),
    }


@router.post("", status_code=status.HTTP_201_CREATED)
async def upsert_tenant(
    body: TenantUpsertInput,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Create or update a tenant and assign its isolated Chặng 1 AegisGate virtual key."""
    settings = get_settings()
    plan_spec = get_plan_spec(body.plan)
    tenant = (
        await db.execute(select(Tenant).where(Tenant.slug == body.slug))
    ).scalar_one_or_none()
    key_val = (
        body.aegis_virtual_key.strip()
        if body.aegis_virtual_key is not None
        else settings.aegisgate_api_key
    )

    if tenant is None:
        tenant = Tenant(
            name=body.name.strip(),
            slug=body.slug.strip(),
            aegis_virtual_key=key_val,
            aegis_key_id=(body.aegis_key_id or "").strip(),
            plan=plan_spec.code,
            monthly_page_quota=plan_spec.monthly_page_quota,
        )
        db.add(tenant)
        await db.flush()
        db.add(
            Subscription(
                tenant_id=tenant.id,
                plan=plan_spec.code,
                monthly_page_quota=plan_spec.monthly_page_quota,
                status="active",
            )
        )
    else:
        tenant.name = body.name.strip()
        tenant.plan = plan_spec.code
        tenant.monthly_page_quota = plan_spec.monthly_page_quota
        if body.aegis_virtual_key is not None:
            tenant.aegis_virtual_key = key_val
        if body.aegis_key_id is not None:
            tenant.aegis_key_id = body.aegis_key_id.strip()

    await db.commit()
    await db.refresh(tenant)
    count = int(
        (
            await db.execute(
                select(func.count(Document.id)).where(Document.tenant_id == tenant.id)
            )
        ).scalar_one()
    )
    return serialize_tenant(tenant, count)


@router.get("")
async def list_tenants(db: AsyncSession = Depends(get_db)) -> list[dict]:
    """List registered SME tenants and their document counts."""
    tenants = (await db.execute(select(Tenant).order_by(Tenant.created_at.desc()))).scalars().all()
    out: list[dict] = []
    for t in tenants:
        cnt = int(
            (
                await db.execute(select(func.count(Document.id)).where(Document.tenant_id == t.id))
            ).scalar_one()
        )
        out.append(serialize_tenant(t, cnt))
    return out


@router.get("/{slug}")
async def get_tenant_by_slug(slug: str, db: AsyncSession = Depends(get_db)) -> dict:
    """Fetch tenant profile by slug."""
    tenant = (await db.execute(select(Tenant).where(Tenant.slug == slug))).scalar_one_or_none()
    if tenant is None:
        raise HTTPException(status_code=404, detail="Tenant not found")
    cnt = int(
        (
            await db.execute(select(func.count(Document.id)).where(Document.tenant_id == tenant.id))
        ).scalar_one()
    )
    return serialize_tenant(tenant, cnt)
