"use client";

import { useEffect, useState } from "react";
import {
  CheckCircle2,
  CreditCard,
  RefreshCw,
  Repeat,
  ShieldCheck,
  Zap,
} from "lucide-react";
import {
  API_URL,
  apiFetch,
  BillingStatusResponse,
  CheckoutResponse,
  getSavedTenantSlug,
  setSavedTenantSlug,
} from "@/lib/api";

export default function BillingPage() {
  const [tenantSlug, setTenantSlug] = useState("saigon-sme");
  const [provider, setProvider] = useState<"payos" | "stripe">("payos");
  const [billing, setBilling] = useState<BillingStatusResponse | null>(null);
  const [checkout, setCheckout] = useState<CheckoutResponse | null>(null);
  const [webhookResult, setWebhookResult] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function loadBilling(slugOverride?: string) {
    const slug = (slugOverride || tenantSlug).trim().toLowerCase() || "saigon-sme";
    setLoading(true);
    setError(null);
    try {
      const data = await apiFetch<BillingStatusResponse>(
        `/api/v1/billing/status?tenant_slug=${encodeURIComponent(slug)}`
      );
      setBilling(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load billing state");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    const initial = getSavedTenantSlug();
    setTenantSlug(initial);
    loadBilling(initial);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function startCheckout(targetPlan: "pro" | "enterprise") {
    setBusy(true);
    setError(null);
    setWebhookResult(null);
    try {
      const res = await apiFetch<CheckoutResponse>("/api/v1/billing/checkout", {
        method: "POST",
        body: JSON.stringify({
          tenant_slug: tenantSlug,
          target_plan: targetPlan,
          provider,
        }),
      });
      setCheckout(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Checkout failed");
    } finally {
      setBusy(false);
    }
  }

  async function sendSignedWebhook() {
    if (
      !checkout ||
      !checkout.sandbox_webhook_raw_body ||
      !checkout.sandbox_signature_header ||
      !checkout.sandbox_signature_value
    ) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const res = await fetch(`${API_URL}/api/v1/billing/webhook`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          [checkout.sandbox_signature_header]: checkout.sandbox_signature_value,
        },
        body: checkout.sandbox_webhook_raw_body,
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || `HTTP ${res.status}`);
      }
      setWebhookResult(
        `Status: ${data.status} | idempotent=${String(data.idempotent)} | plan=${data.plan} (${data.monthly_page_quota} pages) | aegis_sync=${data.aegis_sync?.status || "ok"}`
      );
      await loadBilling();
      window.dispatchEvent(new Event("docflow-billing-updated"));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Webhook delivery failed");
    } finally {
      setBusy(false);
    }
  }

  const used = billing?.tenant.pages_used_this_month ?? 0;
  const quota = billing?.tenant.monthly_page_quota ?? 50;
  const pct = billing?.tenant.usage_pct ?? 0;
  const barClass =
    pct >= 100 ? "bg-rose-500" : pct > 80 ? "bg-amber-400" : "bg-cyan-400";

  return (
    <div className="space-y-6 max-w-6xl">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">
            Quota &amp; SaaS Billing Control
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Atomic SQL page quota enforcement, PayOS/Stripe idempotent webhook, and AegisGate key sync.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <input
            type="text"
            value={tenantSlug}
            onChange={(e) => {
              setTenantSlug(e.target.value);
              setSavedTenantSlug(e.target.value);
            }}
            placeholder="Tenant slug"
            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-sm font-mono"
          />
          <button
            onClick={() => loadBilling()}
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-900 px-3.5 py-1.5 text-sm hover:bg-slate-800"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
            Load Tenant
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-4 text-sm text-rose-200">
          {error}
        </div>
      )}

      {billing && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <div className="text-xs uppercase tracking-wider text-slate-400">
                Active Subscription · Tenant{" "}
                <span className="font-mono text-cyan-300">{billing.tenant.slug}</span>
              </div>
              <div className="mt-1 text-xl font-bold flex items-center gap-3">
                <span className="uppercase">{billing.tenant.plan}</span>
                <span className="rounded-full bg-emerald-500/15 border border-emerald-500/30 px-2.5 py-0.5 text-xs text-emerald-300 font-medium">
                  {billing.subscription.status}
                </span>
              </div>
            </div>
            <div className="text-right">
              <div className="text-sm font-semibold">
                Đã dùng {used} / {quota} trang tháng này ({pct}%)
              </div>
              <div className="text-xs text-slate-400 mt-0.5">
                Period ends: {new Date(billing.subscription.current_period_end).toLocaleDateString()}
              </div>
            </div>
          </div>
          <div className="h-2.5 w-full rounded-full bg-slate-950 border border-slate-800 overflow-hidden">
            <div
              className={`h-full transition-all ${barClass}`}
              style={{ width: `${Math.min(100, pct)}%` }}
            />
          </div>
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="text-sm font-semibold text-slate-200 flex items-center gap-2">
          <CreditCard className="h-4 w-4 text-cyan-400" />
          Choose Payment Provider (Sandbox Mode)
        </div>
        <div className="inline-flex rounded-lg border border-slate-700 bg-slate-900 p-1 text-xs">
          <button
            type="button"
            onClick={() => setProvider("payos")}
            className={`rounded-md px-3 py-1.5 font-medium transition ${
              provider === "payos"
                ? "bg-cyan-500 text-slate-950"
                : "text-slate-300 hover:text-white"
            }`}
          >
            PayOS Sandbox (VND)
          </button>
          <button
            type="button"
            onClick={() => setProvider("stripe")}
            className={`rounded-md px-3 py-1.5 font-medium transition ${
              provider === "stripe"
                ? "bg-cyan-500 text-slate-950"
                : "text-slate-300 hover:text-white"
            }`}
          >
            Stripe Test Mode (USD)
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
        {(billing?.plans || []).map((plan) => {
          const isCurrent = billing?.tenant.plan === plan.code;
          return (
            <div
              key={plan.code}
              className={`rounded-xl border p-5 flex flex-col justify-between space-y-5 ${
                isCurrent
                  ? "border-cyan-500/60 bg-cyan-500/5"
                  : "border-slate-800 bg-slate-900/50"
              }`}
            >
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-base font-bold text-slate-100">{plan.name}</span>
                  {isCurrent && (
                    <span className="rounded bg-cyan-500/20 px-2 py-0.5 text-[11px] font-semibold text-cyan-300">
                      Current
                    </span>
                  )}
                </div>
                <div className="text-2xl font-bold text-slate-100">
                  {provider === "payos"
                    ? `${plan.price_vnd.toLocaleString("en-US")} VND`
                    : `$${plan.price_usd}/mo`}
                </div>
                <ul className="text-xs text-slate-300 space-y-1.5 pt-2">
                  <li className="flex items-center gap-2">
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                    {plan.monthly_page_quota.toLocaleString("en-US")} trang OCR / tháng
                  </li>
                  <li className="flex items-center gap-2">
                    <Zap className="h-3.5 w-3.5 text-amber-400" />
                    AegisGate: {plan.aegis_rpm_limit} RPM · ${plan.aegis_daily_budget_usd}/day
                  </li>
                </ul>
              </div>

              {plan.code === "free" ? (
                <div className="rounded-lg border border-slate-800 bg-slate-950/60 py-2 text-center text-xs text-slate-400">
                  Default Starter Tier
                </div>
              ) : (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => startCheckout(plan.code as "pro" | "enterprise")}
                  className="w-full rounded-lg bg-emerald-500 py-2 text-sm font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-50"
                >
                  Upgrade to {plan.name} ({provider.toUpperCase()})
                </button>
              )}
            </div>
          );
        })}
      </div>

      {checkout && (
        <div className="rounded-xl border border-amber-500/40 bg-amber-500/5 p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <div className="text-sm font-bold text-amber-300 flex items-center gap-2">
                <ShieldCheck className="h-4 w-4" />
                Sandbox Checkout Ready ({checkout.provider.toUpperCase()} · {checkout.checkout_id})
              </div>
              <div className="text-xs text-slate-300 mt-1 font-mono">
                Target: {checkout.tenant_slug} &rarr; {checkout.target_plan} · Amount:{" "}
                {checkout.amount} {checkout.currency} · Header: {checkout.sandbox_signature_header}
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                disabled={busy}
                onClick={sendSignedWebhook}
                className="rounded-lg bg-amber-400 px-3.5 py-2 text-xs font-semibold text-slate-950 hover:bg-amber-300 disabled:opacity-50"
              >
                Confirm Paid Webhook (HMAC Signed)
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={sendSignedWebhook}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3.5 py-2 text-xs font-medium text-slate-200 hover:bg-slate-800 disabled:opacity-50"
              >
                <Repeat className="h-3.5 w-3.5" />
                Replay Same Event (Test Idempotency)
              </button>
            </div>
          </div>

          {webhookResult && (
            <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3.5 py-2 text-xs font-mono text-emerald-200">
              {webhookResult}
            </div>
          )}
        </div>
      )}

      <div className="rounded-xl border border-slate-800 bg-slate-900/50 overflow-hidden">
        <div className="border-b border-slate-800 px-5 py-3.5 font-semibold text-sm">
          Payment Webhook Ledger (Idempotent Events)
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-900 text-xs uppercase text-slate-400">
              <tr>
                <th className="px-4 py-3">Provider</th>
                <th className="px-4 py-3">External Event ID</th>
                <th className="px-4 py-3">Plan</th>
                <th className="px-4 py-3">Amount</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Processed At</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/80">
              {(billing?.payment_events || []).map((ev) => (
                <tr key={ev.id} className="hover:bg-slate-800/30">
                  <td className="px-4 py-2.5 uppercase font-mono text-xs text-cyan-300">
                    {ev.provider}
                  </td>
                  <td className="px-4 py-2.5 font-mono text-xs text-slate-200">
                    {ev.external_event_id}
                  </td>
                  <td className="px-4 py-2.5 uppercase text-xs font-semibold">
                    {ev.target_plan}
                  </td>
                  <td className="px-4 py-2.5 font-mono text-xs">
                    {ev.amount.toLocaleString("en-US")} {ev.currency}
                  </td>
                  <td className="px-4 py-2.5">
                    <span className="rounded bg-emerald-500/15 px-2 py-0.5 text-xs text-emerald-300">
                      {ev.status}
                    </span>
                  </td>
                  <td className="px-4 py-2.5 text-xs text-slate-400">
                    {new Date(ev.processed_at).toLocaleString()}
                  </td>
                </tr>
              ))}
              {(!billing || billing.payment_events.length === 0) && (
                <tr>
                  <td colSpan={6} className="px-4 py-6 text-center text-slate-500">
                    No billing events recorded yet. Test Sandbox Checkout above.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
