"""Week 9 tests: atomic SQL quota, worker fail refund, idempotent webhook, Chặng 1 sync & k3s/TF."""

import asyncio
from pathlib import Path

import httpx
import pymupdf
import pytest
import yaml
from sqlalchemy import select

from docflow_core.config import get_settings
from docflow_core.models import Document, PaymentEvent, Tenant
from docflow_core.session import get_session_factory
from docflow_worker.pipeline.processor import process_document

ROOT_DIR = Path(__file__).resolve().parent.parent


def _make_pdf(text: str, pages: int = 1) -> bytes:
    doc = pymupdf.open()
    for p in range(1, pages + 1):
        page = doc.new_page(width=595, height=842)
        page.insert_text((48, 60), f"VAT INVOICE (Page {p}/{pages})", fontsize=13)
        page.insert_text((48, 86), "Invoice No: INV-2026-W9", fontsize=11.5)
        page.insert_text((48, 112), "MST: 0312345678", fontsize=11.5)
        page.insert_text((48, 138), "Total Amount: 1,000,000", fontsize=11.5)
        page.insert_text((48, 164), text, fontsize=11.5)
    out = doc.tobytes()
    doc.close()
    return out


@pytest.mark.asyncio
async def test_atomic_quota_prevents_concurrent_race_condition_and_refunds_on_failure(
    client, monkeypatch
):
    up_init = await client.post(
        "/api/v1/tenants",
        json={"name": "Race SME", "slug": "race-sme", "plan": "free"},
    )
    assert up_init.status_code == 201

    async with get_session_factory()() as db:
        tenant = (await db.execute(select(Tenant).where(Tenant.slug == "race-sme"))).scalar_one()
        tenant.pages_used_this_month = 48
        await db.commit()

    from docflow_api.services import enqueue as enqueue_mod

    pdfs = [
        _make_pdf(f"Item 1: Widget #{idx} | Qty: 1 | Unit Price: 1,000,000 | Amount: 1,000,000")
        for idx in range(5)
    ]

    async def _upload_one(idx: int):
        return await client.post(
            "/api/v1/documents/upload",
            files={"file": (f"race_{idx}.pdf", pdfs[idx], "application/pdf")},
            data={"tenant_slug": "race-sme", "doc_type": "invoice", "wait": "false"},
        )

    responses = await asyncio.gather(*(_upload_one(i) for i in range(5)))
    statuses = [r.status_code for r in responses]
    assert statuses.count(202) == 2
    assert statuses.count(402) == 3

    blocked_body = next(r.json() for r in responses if r.status_code == 402)
    assert blocked_body["detail"]["code"] == "QUOTA_EXCEEDED"
    assert blocked_body["detail"]["upgrade_url"] == "/billing"

    if enqueue_mod._background_tasks:
        await asyncio.gather(*list(enqueue_mod._background_tasks), return_exceptions=True)

    async with get_session_factory()() as db:
        tenant = (await db.execute(select(Tenant).where(Tenant.slug == "race-sme"))).scalar_one()
        assert tenant.pages_used_this_month == 50

    accepted_idx = next(i for i, r in enumerate(responses) if r.status_code == 202)
    # Duplicate upload should still succeed via SHA-256 dedup even at 50/50 quota.
    dup_resp = await client.post(
        "/api/v1/documents/upload",
        files={"file": (f"race_{accepted_idx}_dup.pdf", pdfs[accepted_idx], "application/pdf")},
        data={"tenant_slug": "race-sme", "doc_type": "invoice"},
    )
    assert dup_resp.status_code == 202
    assert dup_resp.json()["duplicate"] is True

    # Test permanent worker failure refunds reserved pages cleanly.
    async def _noop_enqueue(doc_id: str, *, wait: bool = False):
        return "mock_arq"

    monkeypatch.setattr("docflow_api.api.v1.documents.enqueue_document_job", _noop_enqueue)

    refund_pdf = _make_pdf("Failing OCR Document", pages=3)
    refund_up = await client.post(
        "/api/v1/documents/upload",
        files={"file": ("refund_3pages.pdf", refund_pdf, "application/pdf")},
        data={"tenant_slug": "refund-sme", "doc_type": "invoice"},
    )
    assert refund_up.status_code == 202
    refund_doc_id = refund_up.json()["document"]["id"]

    async with get_session_factory()() as db:
        t_ref = (await db.execute(select(Tenant).where(Tenant.slug == "refund-sme"))).scalar_one()
        assert t_ref.pages_used_this_month == 3

    async def _always_fail(doc_id: str):
        raise RuntimeError("Simulated permanent OCR failure")

    monkeypatch.setattr("docflow_worker.pipeline.processor._run_single_attempt", _always_fail)
    outcome = await process_document(refund_doc_id, retry_delays=(0.0, 0.0, 0.0))
    assert outcome == "FAILED"

    async with get_session_factory()() as db:
        t_ref = (await db.execute(select(Tenant).where(Tenant.slug == "refund-sme"))).scalar_one()
        doc_row = (
            await db.execute(select(Document).where(Document.id == refund_doc_id))
        ).scalar_one()
        assert doc_row.reserved_pages == 0
        assert t_ref.pages_used_this_month == 0


@pytest.mark.asyncio
async def test_checkout_webhook_hmac_idempotency_and_aegisgate_sync(client, monkeypatch):
    monkeypatch.setenv("AEGISGATE_ADMIN_KEY", "test_admin_key_secret")
    get_settings.cache_clear()

    vkey = "ag_live_pay_sme_99887766"
    t_resp = await client.post(
        "/api/v1/tenants",
        json={
            "name": "Pay SME",
            "slug": "pay-sme",
            "aegis_virtual_key": vkey,
            "plan": "free",
        },
    )
    assert t_resp.status_code == 201
    assert t_resp.json()["monthly_page_quota"] == 50

    aegis_calls: list[tuple[str, str, dict | None]] = []

    class _FakeAdminResponse:
        def __init__(self, status_code: int, body: dict | list):
            self.status_code = status_code
            self._body = body

        def raise_for_status(self):
            if self.status_code >= 400:
                raise httpx.HTTPStatusError("err", request=None, response=None)

        def json(self):
            return self._body

    class _FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url: str, headers=None):
            aegis_calls.append(("GET", url, None))
            return _FakeAdminResponse(
                200,
                [{"id": "vk_sync_123", "key_prefix": vkey[:14], "rpm_limit": 60}],
            )

        async def patch(self, url: str, headers=None, json=None):
            aegis_calls.append(("PATCH", url, json))
            return _FakeAdminResponse(200, {"id": "vk_sync_123", **(json or {})})

    monkeypatch.setattr("docflow_api.api.v1.billing.httpx.AsyncClient", _FakeAsyncClient)

    chk = await client.post(
        "/api/v1/billing/checkout",
        json={"tenant_slug": "pay-sme", "target_plan": "pro", "provider": "payos"},
    )
    assert chk.status_code == 201
    chk_data = chk.json()
    raw_body = chk_data["sandbox_webhook_raw_body"]
    sig_header = chk_data["sandbox_signature_header"]
    sig_value = chk_data["sandbox_signature_value"]

    # 1) Invalid signature -> 401
    bad_sig = await client.post(
        "/api/v1/billing/webhook",
        content=raw_body,
        headers={"Content-Type": "application/json", sig_header: "deadbeef"},
    )
    assert bad_sig.status_code == 401

    # 2) Valid PayOS webhook -> upgrades to Pro (2000 pages) & syncs AegisGate key
    ok1 = await client.post(
        "/api/v1/billing/webhook",
        content=raw_body,
        headers={"Content-Type": "application/json", sig_header: sig_value},
    )
    assert ok1.status_code == 200
    d1 = ok1.json()
    assert d1["status"] == "upgraded"
    assert d1["idempotent"] is False
    assert d1["plan"] == "pro"
    assert d1["monthly_page_quota"] == 2000
    assert d1["aegis_sync"]["status"] == "synced"
    assert d1["aegis_sync"]["key_id"] == "vk_sync_123"
    patch_calls = [c for c in aegis_calls if c[0] == "PATCH"]
    assert len(patch_calls) == 1
    assert patch_calls[0][2] == {"rpm_limit": 240, "daily_budget_usd": 50.0}

    # 3) Replay EXACT same webhook event_id -> 200 OK idempotent, zero duplicate sync/credit
    ok2 = await client.post(
        "/api/v1/billing/webhook",
        content=raw_body,
        headers={"Content-Type": "application/json", sig_header: sig_value},
    )
    assert ok2.status_code == 200
    d2 = ok2.json()
    assert d2["status"] == "already_processed"
    assert d2["idempotent"] is True
    assert len([c for c in aegis_calls if c[0] == "PATCH"]) == 1

    # 4) Stripe Test Mode webhook upgrading Pro -> Enterprise
    chk_stripe = await client.post(
        "/api/v1/billing/checkout",
        json={"tenant_slug": "pay-sme", "target_plan": "enterprise", "provider": "stripe"},
    )
    assert chk_stripe.status_code == 201
    cs = chk_stripe.json()
    ok_stripe = await client.post(
        "/api/v1/billing/webhook",
        content=cs["sandbox_webhook_raw_body"],
        headers={
            "Content-Type": "application/json",
            cs["sandbox_signature_header"]: cs["sandbox_signature_value"],
        },
    )
    assert ok_stripe.status_code == 200
    assert ok_stripe.json()["plan"] == "enterprise"
    assert ok_stripe.json()["monthly_page_quota"] == 20000

    status_resp = await client.get("/api/v1/billing/status", params={"tenant_slug": "pay-sme"})
    assert status_resp.status_code == 200
    st = status_resp.json()
    assert st["tenant"]["plan"] == "enterprise"
    assert len(st["payment_events"]) == 2

    async with get_session_factory()() as db:
        rows = (await db.execute(select(PaymentEvent))).scalars().all()
        assert len(rows) == 2

    get_settings.cache_clear()


def test_k3s_manifests_and_terraform_security_compliance():
    k3s_dir = ROOT_DIR / "infra" / "k3s"
    expected_k3s = [
        "00-namespace.yaml",
        "01-config-secret.yaml.example",
        "02-stateful-storage.yaml",
        "03-api-web.yaml",
        "04-worker-hpa.yaml",
        "05-ingress.yaml",
    ]
    for fname in expected_k3s:
        assert (k3s_dir / fname).is_file(), f"Missing k3s manifest: {fname}"

    workloads: list[dict] = []
    hpas: list[dict] = []
    for path in sorted(k3s_dir.iterdir()):
        docs = [d for d in yaml.safe_load_all(path.read_text(encoding="utf-8")) if d]
        assert docs, f"Empty YAML file: {path.name}"
        for doc in docs:
            kind = doc.get("kind")
            if kind in {"Deployment", "StatefulSet"}:
                workloads.append(doc)
            elif kind == "HorizontalPodAutoscaler":
                hpas.append(doc)

    assert len(workloads) >= 6
    for wl in workloads:
        name = wl["metadata"]["name"]
        pod_spec = wl["spec"]["template"]["spec"]
        assert pod_spec["securityContext"]["runAsNonRoot"] is True, f"{name} must runAsNonRoot"
        for c in pod_spec["containers"]:
            assert ":latest" not in c["image"], f"{name} uses :latest tag"
            assert c["securityContext"]["allowPrivilegeEscalation"] is False
            assert c["resources"]["requests"]["cpu"]
            assert c["resources"]["limits"]["memory"]
            if name == "docflow-api":
                assert c["readinessProbe"]["httpGet"]["path"] == "/health"
                assert c["livenessProbe"]["httpGet"]["path"] == "/health"
                assert wl["spec"]["strategy"]["rollingUpdate"]["maxUnavailable"] == 0

    worker_hpa = next(h for h in hpas if h["metadata"]["name"] == "docflow-worker-hpa")
    assert worker_hpa["spec"]["minReplicas"] == 1
    assert worker_hpa["spec"]["maxReplicas"] == 4

    tf_dir = ROOT_DIR / "infra" / "terraform"
    for fname in (
        "providers.tf",
        "variables.tf",
        "main.tf",
        "outputs.tf",
        "terraform.tfvars.example",
        "cloud-init.sh",
    ):
        assert (tf_dir / fname).is_file(), f"Missing Terraform artifact: {fname}"

    tf_main = (tf_dir / "main.tf").read_text(encoding="utf-8")
    assert "kubernetes_network_policy_v1" in tf_main
    cloud_init = (tf_dir / "cloud-init.sh").read_text(encoding="utf-8")
    for port in ("5432", "6379", "9000"):
        assert f"ufw deny {port}/tcp" in cloud_init
