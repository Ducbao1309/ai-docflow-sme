"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { CreditCard, FileCheck2, FileSpreadsheet, GitCompareArrows } from "lucide-react";
import {
  apiFetch,
  BillingStatusResponse,
  getSavedTenantSlug,
} from "@/lib/api";

const NAV_ITEMS = [
  { href: "/", label: "Documents", icon: FileSpreadsheet },
  { href: "/reconciliations", label: "PO Matching", icon: GitCompareArrows },
  { href: "/billing", label: "Quota & Billing", icon: CreditCard },
];

export function NavShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [billing, setBilling] = useState<BillingStatusResponse | null>(null);
  const [apiState, setApiState] = useState<"checking" | "online" | "offline">("checking");

  useEffect(() => {
    let active = true;
    async function loadQuota() {
      try {
        const slug = getSavedTenantSlug();
        const data = await apiFetch<BillingStatusResponse>(
          `/api/v1/billing/status?tenant_slug=${encodeURIComponent(slug)}`
        );
        if (active) {
          setBilling(data);
          setApiState("online");
        }
      } catch {
        if (active) setApiState("offline");
      }
    }
    loadQuota();
    const handler = () => loadQuota();
    window.addEventListener("docflow-billing-updated", handler);
    return () => {
      active = false;
      window.removeEventListener("docflow-billing-updated", handler);
    };
  }, [pathname]);

  const used = billing?.tenant.pages_used_this_month ?? 0;
  const quota = billing?.tenant.monthly_page_quota ?? 50;
  const pct = billing?.tenant.usage_pct ?? 0;
  const barColor =
    pct >= 100
      ? "bg-rose-500"
      : pct > 80
        ? "bg-amber-500"
        : "bg-blue-600";
  const pillColor =
    pct >= 100
      ? "border-rose-200 bg-rose-50 text-rose-700"
      : pct > 80
        ? "border-amber-200 bg-amber-50 text-amber-800"
        : "border-slate-200 bg-slate-50/90 text-slate-700";

  return (
    <div className="min-h-screen flex flex-col">
      <header className="sticky top-0 z-40 border-b border-slate-200/80 bg-white/85 backdrop-blur-md">
        <div className="max-w-[1600px] mx-auto px-6 py-3 flex flex-wrap items-center justify-between gap-4">
          <div className="flex flex-wrap items-center gap-6">
            <Link href="/" className="flex items-center gap-2.5 group">
              <div className="h-9 w-9 rounded-xl bg-gradient-to-br from-blue-600 to-indigo-600 flex items-center justify-center text-white shadow-sm shadow-blue-600/25">
                <FileCheck2 className="h-5 w-5" />
              </div>
              <div>
                <div className="font-bold tracking-tight text-slate-900 leading-none text-[15px]">
                  AI DocFlow <span className="text-blue-600">SME</span>
                </div>
                <div className="text-[11px] text-slate-500 mt-1 font-medium">
                  Grounded OCR &amp; Reconciliation
                </div>
              </div>
            </Link>

            <nav className="flex items-center gap-1 rounded-xl bg-slate-100/80 p-1 border border-slate-200/70">
              {NAV_ITEMS.map((item) => {
                const Icon = item.icon;
                const active =
                  item.href === "/"
                    ? pathname === "/" || pathname.startsWith("/documents")
                    : pathname.startsWith(item.href);
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                      active
                        ? "bg-white text-blue-700 shadow-sm border border-slate-200/70"
                        : "text-slate-600 hover:text-slate-900"
                    }`}
                  >
                    <Icon className="h-3.5 w-3.5" />
                    {item.label}
                  </Link>
                );
              })}
            </nav>
          </div>

          <div className="text-xs flex flex-wrap items-center gap-2.5">
            {billing && (
              <Link
                href="/billing"
                title="View plan & upgrade page quota"
                className={`rounded-xl border px-3 py-1.5 flex flex-col gap-1 min-w-[195px] hover:border-blue-300 transition ${pillColor}`}
              >
                <div className="flex items-center justify-between gap-2 text-[11px] font-semibold tabular-nums">
                  <span>
                    {used} / {quota} pages used
                  </span>
                  <span className="uppercase font-mono text-[10px] tracking-wide px-1.5 py-0.5 rounded bg-white border border-slate-200/80 text-slate-700">
                    {billing.tenant.plan}
                  </span>
                </div>
                <div className="h-1.5 w-full rounded-full bg-slate-200/90 overflow-hidden">
                  <div
                    className={`h-full rounded-full transition-all duration-300 ${barColor}`}
                    style={{ width: `${Math.min(100, pct)}%` }}
                  />
                </div>
              </Link>
            )}

            <span
              className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-semibold border ${
                apiState === "online"
                  ? "bg-emerald-50 border-emerald-200 text-emerald-700"
                  : apiState === "offline"
                    ? "bg-amber-50 border-amber-200 text-amber-700"
                    : "bg-slate-100 border-slate-200 text-slate-600"
              }`}
            >
              <span
                className={`h-1.5 w-1.5 rounded-full ${
                  apiState === "online"
                    ? "bg-emerald-500 animate-pulse"
                    : apiState === "offline"
                      ? "bg-amber-500"
                      : "bg-slate-400"
                }`}
              />
              {apiState === "online"
                ? "API Online"
                : apiState === "offline"
                  ? "API Waking"
                  : "Connecting..."}
            </span>
          </div>
        </div>
      </header>

      <main className="flex-1 px-6 py-7 max-w-[1600px] w-full mx-auto">{children}</main>
    </div>
  );
}
