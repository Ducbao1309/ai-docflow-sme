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
    pct >= 100 ? "bg-rose-500" : pct > 80 ? "bg-amber-500" : "bg-blue-600";

  return (
    <div className="space-y-6 max-w-6xl mx-auto">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-slate-900">
            Quota &amp; SaaS Billing Control
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Atomic SQL page quota enforcement, PayOS/Stripe idempotent webhooks, and automatic gateway limit sync.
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
            className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm font-mono text-slate-900 shadow-sm focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/15"
          />
          <button
            onClick={() => loadBilling()}
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-700 shadow-sm hover:bg-slate-50 transition"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
            Load Tenant
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
          {error}
        </div>
      )}

      {billing && (
        <div className="card-elevated rounded-2xl p-6 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <div className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                Active Subscription · Tenant{" "}
                <span className="font-mono text-blue-600">{billing.tenant.slug}</span>
              </div>
              <div className="mt-1.5 text-2xl font-bold text-slate-900 flex items-center gap-3">
                <span className="uppercase">{billing.tenant.plan}</span>
                <span className="rounded-full bg-emerald-50 border border-emerald-200 px-2.5 py-0.5 text-xs text-emerald-700 font-semibold">
                  {billing.subscription.status}
                </span>
              </div>
            </div>
            <div className="text-right tabular-nums">
              <div className="text-sm font-semibold text-slate-900">
                {used} / {quota} pages used this month ({pct}%)
              </div>
              <div className="text-xs text-slate-500 mt-0.5">
                Period ends: {new Date(billing.subscription.current_period_end).toLocaleDateString()}
              </div>
            </div>
          </div>
          <div className="h-2.5 w-full rounded-full bg-slate-100 border border-slate-200/70 overflow-hidden">
            <div
              className={`h-full rounded-full transition-all duration-300 ${barClass}`}
              style={{ width: `${Math.min(100, pct)}%` }}
            />
          </div>
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="text-sm font-semibold text-slate-900 flex items-center gap-2">
          <CreditCard className="h-4 w-4 text-blue-600" />
          Payment Provider (Sandbox Mode)
        </div>
        <div className="inline-flex rounded-xl border border-slate-200 bg-slate-100/80 p-1 text-xs">
          <button
            type="button"
            onClick={() => setProvider("payos")}
            className={`rounded-lg px-3.5 py-1.5 font-semibold transition ${
              provider === "payos"
                ? "bg-white text-blue-700 shadow-sm border border-slate-200/70"
                : "text-slate-600 hover:text-slate-900"
            }`}
          >
            PayOS Sandbox (VND)
          </button>
          <button
            type="button"
            onClick={() => setProvider("stripe")}
            className={`rounded-lg px-3.5 py-1.5 font-semibold transition ${
              provider === "stripe"
                ? "bg-white text-blue-700 shadow-sm border border-slate-200/70"
                : "text-slate-600 hover:text-slate-900"
            }`}
          >
            Stripe Test Mode (USD)
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
        {(billing?.plans || []).map((plan) => {
          const isCurrent = billing?.tenant.plan === plan.code;
          const isPro = plan.code === "pro";
          return (
            <div
              key={plan.code}
              className={`rounded-2xl p-6 flex flex-col justify-between space-y-6 transition ${
                isCurrent
                  ? "bg-white border-2 border-blue-600 shadow-md shadow-blue-600/10"
                  : isPro
                    ? "card-elevated ring-1 ring-blue-100"
                    : "card-elevated"
              }`}
            >
              <div className="space-y-3">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-base font-bold text-slate-900">{plan.name}</span>
                  {isCurrent ? (
                    <span className="rounded-full bg-blue-50 border border-blue-200 px-2.5 py-0.5 text-[11px] font-semibold text-blue-700">
                      Current Plan
                    </span>
                  ) : isPro ? (
                    <span className="rounded-full bg-indigo-50 border border-indigo-200 px-2.5 py-0.5 text-[11px] font-semibold text-indigo-700">
                      Recommended
                    </span>
                  ) : null}
                </div>
                <div className="text-3xl font-bold tracking-tight text-slate-900 tabular-nums">
                  {provider === "payos"
                    ? `${plan.price_vnd.toLocaleString("en-US")} VND`
                    : `$${plan.price_usd}/mo`}
                </div>
                <ul className="text-xs text-slate-600 space-y-2.5 pt-2 border-t border-slate-100">
                  <li className="flex items-center gap-2">
                    <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" />
                    <span>{plan.monthly_page_quota.toLocaleString("en-US")} OCR pages / month</span>
                  </li>
                  <li className="flex items-center gap-2">
                    <Zap className="h-4 w-4 text-amber-500 shrink-0" />
                    <span>
                      Gateway: {plan.aegis_rpm_limit} RPM · ${plan.aegis_daily_budget_usd}/day
                    </span>
                  </li>
                </ul>
              </div>

              {plan.code === "free" ? (
                <div className="rounded-xl border border-slate-200 bg-slate-50 py-2.5 text-center text-xs font-semibold text-slate-500">
                  Default Starter Tier
                </div>
              ) : (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => startCheckout(plan.code as "pro" | "enterprise")}
                  className={`w-full rounded-xl py-2.5 text-sm font-semibold shadow-sm disabled:opacity-50 transition ${
                    isPro
                      ? "bg-blue-600 text-white hover:bg-blue-700 shadow-blue-600/20"
                      : "bg-slate-900 text-white hover:bg-slate-800"
                  }`}
                >
                  Upgrade to {plan.name} ({provider.toUpperCase()})
                </button>
              )}
            </div>
          );
        })}
      </div>

      {checkout && (
        <div className="rounded-2xl border border-amber-200 bg-amber-50/70 p-5 space-y-3 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <div className="text-sm font-bold text-amber-900 flex items-center gap-2">
                <ShieldCheck className="h-4 w-4 text-amber-600" />
                Sandbox Checkout Ready ({checkout.provider.toUpperCase()} · {checkout.checkout_id})
              </div>
              <div className="text-xs text-amber-800/80 mt-1 font-mono">
                Target: {checkout.tenant_slug} &rarr; {checkout.target_plan} · Amount:{" "}
                {checkout.amount} {checkout.currency} · Header: {checkout.sandbox_signature_header}
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                disabled={busy}
                onClick={sendSignedWebhook}
                className="rounded-xl bg-amber-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-amber-700 disabled:opacity-50 shadow-sm"
              >
                Confirm Paid Webhook (HMAC)
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={sendSignedWebhook}
                className="inline-flex items-center gap-1.5 rounded-xl border border-amber-300 bg-white px-3.5 py-2 text-xs font-semibold text-amber-900 hover:bg-amber-100/60 disabled:opacity-50"
              >
                <Repeat className="h-3.5 w-3.5" />
                Replay Same Event
              </button>
            </div>
          </div>

          {webhookResult && (
            <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-xs font-mono text-emerald-800">
              {webhookResult}
            </div>
          )}
        </div>
      )}

      <div className="card-elevated rounded-2xl overflow-hidden">
        <div className="border-b border-slate-200/80 px-6 py-4 font-semibold text-[15px] text-slate-900">
          Payment Webhook Ledger (Idempotent Events)
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50/80 text-[11px] font-semibold uppercase tracking-wider text-slate-500 border-b border-slate-200/70">
              <tr>
                <th className="px-6 py-3">Provider</th>
                <th className="px-4 py-3">External Event ID</th>
                <th className="px-4 py-3">Plan</th>
                <th className="px-4 py-3">Amount</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-6 py-3">Processed At</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(billing?.payment_events || []).map((ev) => (
                <tr key={ev.id} className="hover:bg-slate-50/70">
                  <td className="px-6 py-3 uppercase font-mono text-xs font-semibold text-blue-600">
                    {ev.provider}
                  </td>
                  <td className="px-4 py-3 font-mono text-xs text-slate-800">
                    {ev.external_event_id}
                  </td>
                  <td className="px-4 py-3 uppercase text-xs font-semibold text-slate-700">
                    {ev.target_plan}
                  </td>
                  <td className="px-4 py-3 font-mono text-xs text-slate-900 tabular-nums">
                    {ev.amount.toLocaleString("en-US")} {ev.currency}
                  </td>
                  <td className="px-4 py-3">
                    <span className="rounded-full bg-emerald-50 border border-emerald-200 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-700">
                      {ev.status}
                    </span>
                  </td>
                  <td className="px-6 py-3 text-xs text-slate-500">
                    {new Date(ev.processed_at).toLocaleString()}
                  </td>
                </tr>
              ))}
              {(!billing || billing.payment_events.length === 0) && (
                <tr>
                  <td colSpan={6} className="px-6 py-8 text-center text-sm text-slate-500">
                    No billing events recorded yet. Run a Sandbox Checkout above.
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
