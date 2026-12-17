"""SaaS billing plans, Sandbox Checkout, idempotent PayOS/Stripe webhooks & Chặng 1 sync."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
import uuid
from datetime import UTC, datetime, timedelta

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from docflow_core.config import get_settings
from docflow_core.models import PaymentEvent, Subscription, Tenant
from docflow_core.quota import PlanSpec, get_plan_catalog, get_plan_spec
from docflow_core.session import get_db

router = APIRouter(prefix="/api/v1/billing", tags=["Billing & Quota"])


class CheckoutInput(BaseModel):
    """Create a PayOS / Stripe Sandbox checkout session carrying tenant & target plan metadata."""

    tenant_slug: str = Field(default="saigon-sme", min_length=2, max_length=80)
    target_plan: str = Field(default="pro", pattern=r"^(pro|enterprise)$")
    provider: str = Field(default="payos", pattern=r"^(payos|stripe)$")


def compute_stripe_signature(raw_body: bytes, secret: str, timestamp: int) -> str:
    """Compute Stripe-style `t=<ts>,v1=<hmac_sha256>` header."""
    signed_payload = f"{timestamp}.".encode() + raw_body
    digest = hmac.new(secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
    return f"t={timestamp},v1={digest}"


def compute_payos_signature(raw_body: bytes, checksum_key: str) -> str:
    """Compute PayOS HMAC-SHA256 hex digest over canonical payload bytes."""
    return hmac.new(checksum_key.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()


def _verify_webhook_signature(
    *,
    provider: str,
    raw_body: bytes,
    stripe_signature: str | None,
    payos_signature: str | None,
) -> bool:
    settings = get_settings()
    if provider == "stripe":
        if not stripe_signature:
            return False
        parts: dict[str, str] = {}
        for segment in stripe_signature.split(","):
            if "=" in segment:
                k, v = segment.strip().split("=", 1)
                parts[k.strip()] = v.strip()
        ts = parts.get("t", "")
        sig_v1 = parts.get("v1", "")
        if not ts or not sig_v1:
            return False
        expected = hmac.new(
            settings.stripe_webhook_secret.encode("utf-8"),
            f"{ts}.".encode() + raw_body,
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(expected, sig_v1)

    if provider == "payos":
        if not payos_signature:
            return False
        clean_sig = payos_signature.removeprefix("sha256=").strip()
        expected = compute_payos_signature(raw_body, settings.payos_checksum_key)
        return hmac.compare_digest(expected, clean_sig)

    return False


async def _sync_aegisgate_key_limits(tenant: Tenant, plan_spec: PlanSpec) -> dict:
    """Upgrade tenant's Virtual Key budget & RPM limits in Chặng 1 AegisGate Admin API."""
    settings = get_settings()
    admin_key = settings.aegisgate_admin_key.strip()
    if not admin_key:
        return {"status": "skipped", "reason": "aegisgate_admin_key_unset"}

    admin_root = settings.aegisgate_base_url.rstrip("/")
    if admin_root.endswith("/v1"):
        admin_root = admin_root[:-3]

    use_env_proxy = not any(
        host in admin_root for host in ("localhost", "127.0.0.1", "host.docker.internal")
    )
    headers = {"X-Admin-Key": admin_key}

    try:
        async with httpx.AsyncClient(timeout=8.0, trust_env=use_env_proxy) as client:
            key_id = tenant.aegis_key_id.strip()
            if not key_id and tenant.aegis_virtual_key:
                keys_resp = await client.get(f"{admin_root}/admin/keys", headers=headers)
                keys_resp.raise_for_status()
                prefix = tenant.aegis_virtual_key[:14]
                for item in keys_resp.json():
                    if item.get("key_prefix") == prefix:
                        key_id = str(item.get("id", ""))
                        break
            if not key_id:
                return {"status": "skipped", "reason": "matching_virtual_key_not_found"}

            patch_resp = await client.patch(
                f"{admin_root}/admin/keys/{key_id}",
                headers=headers,
                json={
                    "rpm_limit": plan_spec.aegis_rpm_limit,
                    "daily_budget_usd": plan_spec.aegis_daily_budget_usd,
                },
            )
            patch_resp.raise_for_status()
            tenant.aegis_key_id = key_id
            return {
                "status": "synced",
                "key_id": key_id,
                "rpm_limit": plan_spec.aegis_rpm_limit,
                "daily_budget_usd": plan_spec.aegis_daily_budget_usd,
            }
    except httpx.HTTPError as exc:
        return {"status": "degraded", "error": str(exc)[:200]}


def _serialize_plan(spec: PlanSpec) -> dict:
    return {
        "code": spec.code,
        "name": spec.name,
        "monthly_page_quota": spec.monthly_page_quota,
        "price_vnd": spec.price_vnd,
        "price_usd": spec.price_usd,
        "aegis_rpm_limit": spec.aegis_rpm_limit,
        "aegis_daily_budget_usd": spec.aegis_daily_budget_usd,
    }


def _serialize_event(ev: PaymentEvent) -> dict:
    return {
        "id": ev.id,
        "tenant_id": ev.tenant_id,
        "provider": ev.provider,
        "external_event_id": ev.external_event_id,
        "target_plan": ev.target_plan,
        "amount": ev.amount,
        "currency": ev.currency,
        "status": ev.status,
        "processed_at": ev.processed_at.isoformat(),
    }


async def _ensure_tenant_with_subscription(
    db: AsyncSession, tenant_slug: str
) -> tuple[Tenant, Subscription]:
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
        db.add(tenant)
        await db.flush()

    sub = (
        await db.execute(select(Subscription).where(Subscription.tenant_id == tenant.id))
    ).scalar_one_or_none()
    if sub is None:
        spec = get_plan_spec(tenant.plan)
        sub = Subscription(
            tenant_id=tenant.id,
            plan=spec.code,
            monthly_page_quota=tenant.monthly_page_quota or spec.monthly_page_quota,
            status="active",
        )
        db.add(sub)
        await db.commit()
        await db.refresh(tenant)
        await db.refresh(sub)

    return tenant, sub


@router.get("/plans")
async def list_billing_plans() -> list[dict]:
    """List SaaS subscription tiers, page quotas, and Chặng 1 AegisGate policy limits."""
    catalog = get_plan_catalog()
    return [_serialize_plan(catalog[key]) for key in ("free", "pro", "enterprise")]


@router.get("/status")
async def get_billing_status(
    tenant_slug: str = Query(default="default-sme"),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Return current monthly page usage, subscription tier, and payment event history."""
    tenant, sub = await _ensure_tenant_with_subscription(db, tenant_slug)
    events = (
        await db.execute(
            select(PaymentEvent)
            .where(PaymentEvent.tenant_id == tenant.id)
            .order_by(PaymentEvent.processed_at.desc())
            .limit(30)
        )
    ).scalars().all()

    quota = max(1, tenant.monthly_page_quota)
    usage_pct = round(min(100.0, (tenant.pages_used_this_month / quota) * 100.0), 1)
    return {
        "tenant": {
            "id": tenant.id,
            "slug": tenant.slug,
            "name": tenant.name,
            "plan": tenant.plan,
            "pages_used_this_month": tenant.pages_used_this_month,
            "monthly_page_quota": tenant.monthly_page_quota,
            "usage_pct": usage_pct,
            "aegis_key_id": tenant.aegis_key_id,
        },
        "subscription": {
            "plan": sub.plan,
            "monthly_page_quota": sub.monthly_page_quota,
            "status": sub.status,
            "current_period_end": sub.current_period_end.isoformat(),
        },
        "plans": [_serialize_plan(p) for p in get_plan_catalog().values()],
        "payment_events": [_serialize_event(ev) for ev in events],
    }


@router.post("/checkout", status_code=status.HTTP_201_CREATED)
async def create_checkout_session(
    body: CheckoutInput,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Create a PayOS or Stripe Test Mode checkout session with tenant metadata."""
    settings = get_settings()
    tenant, _ = await _ensure_tenant_with_subscription(db, body.tenant_slug)
    spec = get_plan_spec(body.target_plan)

    checkout_id = f"chk_{uuid.uuid4().hex[:14]}"
    event_id = f"evt_{body.provider}_{uuid.uuid4().hex[:16]}"
    amount = spec.price_vnd if body.provider == "payos" else spec.price_usd * 100
    currency = "VND" if body.provider == "payos" else "USD"

    webhook_payload = {
        "event_id": event_id,
        "provider": body.provider,
        "status": "PAID",
        "metadata": {
            "checkout_id": checkout_id,
            "tenant_id": tenant.id,
            "tenant_slug": tenant.slug,
            "target_plan": spec.code,
        },
        "amount": amount,
        "currency": currency,
    }
    raw_bytes = json.dumps(webhook_payload, separators=(",", ":")).encode("utf-8")

    response: dict = {
        "checkout_id": checkout_id,
        "provider": body.provider,
        "tenant_id": tenant.id,
        "tenant_slug": tenant.slug,
        "target_plan": spec.code,
        "amount": amount,
        "currency": currency,
        "checkout_url": f"/billing?tenant={tenant.slug}&checkout={checkout_id}",
    }
    if settings.billing_sandbox_enabled or settings.app_env != "production":
        if body.provider == "stripe":
            sig_header_name = "Stripe-Signature"
            sig_val = compute_stripe_signature(
                raw_bytes, settings.stripe_webhook_secret, int(time.time())
            )
        else:
            sig_header_name = "X-PayOS-Signature"
            sig_val = compute_payos_signature(raw_bytes, settings.payos_checksum_key)

        response["sandbox_webhook_raw_body"] = raw_bytes.decode("utf-8")
        response["sandbox_signature_header"] = sig_header_name
        response["sandbox_signature_value"] = sig_val

    return response


@router.post("/webhook")
async def handle_payment_webhook(
    request: Request,
    stripe_signature: str | None = Header(default=None, alias="Stripe-Signature"),
    payos_signature: str | None = Header(default=None, alias="X-PayOS-Signature"),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """3-step webhook: HMAC verify -> idempotent ledger -> upgrade plan & AegisGate sync."""
    raw_body = await request.body()
    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid JSON webhook payload: {exc}") from exc

    provider = str(payload.get("provider", "payos")).strip().lower()
    if provider not in {"payos", "stripe"}:
        raise HTTPException(status_code=400, detail="Unsupported payment provider")

    if not _verify_webhook_signature(
        provider=provider,
        raw_body=raw_body,
        stripe_signature=stripe_signature,
        payos_signature=payos_signature,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid or missing {provider} webhook signature",
        )

    event_id = str(payload.get("event_id") or payload.get("id") or "").strip()
    if not event_id:
        raise HTTPException(status_code=400, detail="Missing external event_id")

    metadata = payload.get("metadata") or {}
    tenant_id = str(metadata.get("tenant_id", "")).strip()
    tenant_slug = str(metadata.get("tenant_slug", "")).strip().lower()
    target_plan = str(metadata.get("target_plan", "pro")).strip().lower()
    plan_spec = get_plan_spec(target_plan)

    tenant = None
    if tenant_id:
        tenant = (
            await db.execute(select(Tenant).where(Tenant.id == tenant_id))
        ).scalar_one_or_none()
    if tenant is None and tenant_slug:
        tenant = (
            await db.execute(select(Tenant).where(Tenant.slug == tenant_slug))
        ).scalar_one_or_none()
    if tenant is None:
        raise HTTPException(status_code=404, detail="Target tenant not found")

    amount = int(payload.get("amount", plan_spec.price_vnd))
    currency = str(payload.get("currency", "VND")).upper()

    try:
        async with db.begin_nested():
            event_row = PaymentEvent(
                tenant_id=tenant.id,
                provider=provider,
                external_event_id=event_id,
                target_plan=plan_spec.code,
                amount=amount,
                currency=currency,
                status="PROCESSED",
            )
            db.add(event_row)
            await db.flush()
    except IntegrityError:
        return {
            "status": "already_processed",
            "idempotent": True,
            "external_event_id": event_id,
            "tenant_slug": tenant.slug,
            "plan": tenant.plan,
            "monthly_page_quota": tenant.monthly_page_quota,
            "aegis_sync": {"status": "already_synced"},
        }

    tenant.plan = plan_spec.code
    tenant.monthly_page_quota = plan_spec.monthly_page_quota

    sub = (
        await db.execute(select(Subscription).where(Subscription.tenant_id == tenant.id))
    ).scalar_one_or_none()
    next_end = datetime.now(UTC) + timedelta(days=30)
    if sub is None:
        db.add(
            Subscription(
                tenant_id=tenant.id,
                plan=plan_spec.code,
                monthly_page_quota=plan_spec.monthly_page_quota,
                status="active",
                current_period_end=next_end,
            )
        )
    else:
        sub.plan = plan_spec.code
        sub.monthly_page_quota = plan_spec.monthly_page_quota
        sub.status = "active"
        sub.current_period_end = next_end

    aegis_sync = await _sync_aegisgate_key_limits(tenant, plan_spec)
    await db.commit()
    await db.refresh(tenant)

    return {
        "status": "upgraded",
        "idempotent": False,
        "external_event_id": event_id,
        "tenant_slug": tenant.slug,
        "plan": tenant.plan,
        "monthly_page_quota": tenant.monthly_page_quota,
        "aegis_sync": aegis_sync,
    }
