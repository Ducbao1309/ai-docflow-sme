"""Atomic SQL page-quota reservation/refund and SaaS billing plan catalog."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import case, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from docflow_core.config import get_settings
from docflow_core.models import Tenant


@dataclass(frozen=True)
class PlanSpec:
    """Quota, pricing, and Chặng 1 AegisGate policy limits per SaaS tier."""

    code: str
    name: str
    monthly_page_quota: int
    price_vnd: int
    price_usd: int
    aegis_rpm_limit: int
    aegis_daily_budget_usd: float


def get_plan_catalog() -> dict[str, PlanSpec]:
    """Return available SaaS plans synchronized with runtime settings."""
    settings = get_settings()
    return {
        "free": PlanSpec(
            code="free",
            name="Free Starter",
            monthly_page_quota=settings.default_free_page_quota,
            price_vnd=0,
            price_usd=0,
            aegis_rpm_limit=60,
            aegis_daily_budget_usd=5.0,
        ),
        "pro": PlanSpec(
            code="pro",
            name="SME Pro",
            monthly_page_quota=settings.pro_page_quota,
            price_vnd=499_000,
            price_usd=20,
            aegis_rpm_limit=240,
            aegis_daily_budget_usd=50.0,
        ),
        "enterprise": PlanSpec(
            code="enterprise",
            name="Enterprise",
            monthly_page_quota=settings.enterprise_page_quota,
            price_vnd=1_990_000,
            price_usd=79,
            aegis_rpm_limit=600,
            aegis_daily_budget_usd=200.0,
        ),
    }


def get_plan_spec(plan: str) -> PlanSpec:
    """Look up plan specification safely, defaulting to Free Starter."""
    catalog = get_plan_catalog()
    return catalog.get(plan.strip().lower(), catalog["free"])


async def reserve_pages_atomic(
    db: AsyncSession,
    tenant_id: str,
    est_pages: int,
) -> tuple[bool, int]:
    """Atomically reserve `est_pages` within `monthly_page_quota` using single SQL UPDATE.

    Avoids read-then-check race conditions under concurrent uploads on PostgreSQL and SQLite.
    """
    pages = max(1, int(est_pages))
    stmt = (
        update(Tenant)
        .where(
            Tenant.id == tenant_id,
            Tenant.pages_used_this_month + pages <= Tenant.monthly_page_quota,
        )
        .values(pages_used_this_month=Tenant.pages_used_this_month + pages)
        .returning(Tenant.pages_used_this_month)
    )
    updated_used = (await db.execute(stmt)).scalar_one_or_none()
    if updated_used is None:
        current = (
            await db.execute(select(Tenant.pages_used_this_month).where(Tenant.id == tenant_id))
        ).scalar_one_or_none()
        return False, int(current or 0)
    return True, int(updated_used)


async def refund_pages_atomic(
    db: AsyncSession,
    tenant_id: str,
    pages: int,
) -> int:
    """Atomically return reserved pages to a tenant when worker processing fails permanently."""
    refund = max(0, int(pages))
    if refund == 0:
        return 0
    new_val = case(
        (Tenant.pages_used_this_month >= refund, Tenant.pages_used_this_month - refund),
        else_=0,
    )
    stmt = (
        update(Tenant)
        .where(Tenant.id == tenant_id)
        .values(pages_used_this_month=new_val)
        .returning(Tenant.pages_used_this_month)
    )
    updated = (await db.execute(stmt)).scalar_one_or_none()
    return int(updated or 0)
