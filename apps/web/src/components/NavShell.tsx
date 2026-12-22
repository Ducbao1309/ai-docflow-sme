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
  { href: "/", label: "Documents & Upload", icon: FileSpreadsheet },
  { href: "/reconciliations", label: "PO vs Invoice Match", icon: GitCompareArrows },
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
        ? "bg-amber-400"
        : "bg-cyan-400";
  const pillColor =
    pct >= 100
      ? "border-rose-500/40 bg-rose-500/10 text-rose-200"
      : pct > 80
        ? "border-amber-500/40 bg-amber-500/10 text-amber-200"
        : "border-slate-700 bg-slate-800/80 text-slate-200";

  return (
    <div className="min-h-screen flex flex-col bg-slate-950 text-slate-100">
      <header className="border-b border-slate-800 bg-slate-900/80 px-6 py-3 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-6">
          <Link href="/" className="flex items-center gap-2.5">
            <div className="h-9 w-9 rounded-lg bg-cyan-500/15 border border-cyan-500/30 flex items-center justify-center text-cyan-400">
              <FileCheck2 className="h-5 w-5" />
            </div>
            <div>
              <div className="font-semibold tracking-tight text-slate-100 leading-none">
                AI DocFlow SME
              </div>
              <div className="text-[11px] text-slate-400 mt-1">
                OCR Grounding · Rule Engine · Split-View Review
              </div>
            </div>
          </Link>

          <nav className="flex items-center gap-1.5">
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
                  className={`inline-flex items-center gap-2 rounded-lg px-3 py-1.5 text-sm font-medium transition ${
                    active
                      ? "bg-cyan-500/15 text-cyan-300 border border-cyan-500/30"
                      : "text-slate-400 hover:bg-slate-800 hover:text-slate-100"
                  }`}
                >
                  <Icon className="h-4 w-4" />
                  {item.label}
                </Link>
              );
            })}
          </nav>
        </div>

        <div className="text-xs text-slate-400 flex flex-wrap items-center gap-3">
          {billing && (
            <Link
              href="/billing"
              title="View plan & upgrade page quota"
              className={`rounded-lg border px-3 py-1.5 flex flex-col gap-1 min-w-[205px] hover:opacity-90 transition ${pillColor}`}
            >
              <div className="flex items-center justify-between gap-2 text-[11px] font-medium">
                <span>
                  {used} / {quota} pages used
                </span>
                <span className="uppercase font-mono text-[10px] opacity-80">
                  {billing.tenant.plan}
                </span>
              </div>
              <div className="h-1.5 w-full rounded-full bg-slate-900/90 overflow-hidden">
                <div
                  className={`h-full transition-all ${barColor}`}
                  style={{ width: `${Math.min(100, pct)}%` }}
                />
              </div>
            </Link>
          )}
          <span
            className={`rounded px-2 py-1 font-mono ${
              apiState === "online"
                ? "bg-emerald-500/10 border border-emerald-500/20 text-emerald-300"
                : apiState === "offline"
                  ? "bg-amber-500/10 border border-amber-500/20 text-amber-300"
                  : "bg-slate-800 text-slate-300"
            }`}
          >
            {apiState === "online"
              ? "API Online"
              : apiState === "offline"
                ? "API Waking / Offline"
                : "API Checking..."}
          </span>
          <span className="rounded bg-cyan-500/10 border border-cyan-500/20 px-2 py-1 text-cyan-300">
            Document Automation Suite
          </span>
        </div>
      </header>

      <main className="flex-1 px-6 py-6 max-w-[1600px] w-full mx-auto">{children}</main>
    </div>
  );
}
