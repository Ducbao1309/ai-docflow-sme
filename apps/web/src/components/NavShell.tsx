"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { FileCheck2, FileSpreadsheet, GitCompareArrows } from "lucide-react";

const NAV_ITEMS = [
  { href: "/", label: "Documents & Upload", icon: FileSpreadsheet },
  { href: "/reconciliations", label: "PO vs Invoice Match", icon: GitCompareArrows },
];

export function NavShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();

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

        <div className="text-xs text-slate-400 flex items-center gap-3">
          <span className="rounded bg-slate-800 px-2 py-1 font-mono text-slate-300">
            API :8003
          </span>
          <span className="rounded bg-cyan-500/10 border border-cyan-500/20 px-2 py-1 text-cyan-300">
            Project 03 / 03 · Week 8
          </span>
        </div>
      </header>

      <main className="flex-1 px-6 py-6 max-w-[1600px] w-full mx-auto">{children}</main>
    </div>
  );
}
