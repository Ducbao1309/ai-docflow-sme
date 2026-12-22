"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { GitCompareArrows, RefreshCw } from "lucide-react";
import { apiFetch, DocumentItem, ReconciliationItem } from "@/lib/api";

function recBadge(status: string) {
  if (status === "MATCHED") return "bg-emerald-50 text-emerald-700 border-emerald-200";
  if (status === "APPROVED_WITH_EXCEPTION")
    return "bg-amber-50 text-amber-700 border-amber-200";
  return "bg-rose-50 text-rose-700 border-rose-200";
}

export default function ReconciliationsListPage() {
  const router = useRouter();
  const [recs, setRecs] = useState<ReconciliationItem[]>([]);
  const [docs, setDocs] = useState<DocumentItem[]>([]);
  const [poId, setPoId] = useState("");
  const [invId, setInvId] = useState("");
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function loadData() {
    setLoading(true);
    try {
      const [recList, docList] = await Promise.all([
        apiFetch<ReconciliationItem[]>("/api/v1/reconciliations"),
        apiFetch<DocumentItem[]>("/api/v1/documents"),
      ]);
      setRecs(recList);
      setDocs(docList);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load reconciliations");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadData();
  }, []);

  async function handleRun(e: React.FormEvent) {
    e.preventDefault();
    if (!poId || !invId) return;
    setRunning(true);
    setError(null);
    try {
      const created = await apiFetch<ReconciliationItem>("/api/v1/reconciliations", {
        method: "POST",
        body: JSON.stringify({ po_document_id: poId, invoice_document_id: invId }),
      });
      router.push(`/reconciliations/${created.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to reconcile");
    } finally {
      setRunning(false);
    }
  }

  const poDocs = docs.filter((d) => d.doc_type === "purchase_order");
  const invDocs = docs.filter((d) => d.doc_type === "invoice");

  return (
    <div className="space-y-6 max-w-6xl mx-auto">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-slate-900">
            2-Way Matching: PO vs Invoice
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Deterministic Decimal verification of unit prices, billed quantities, unordered items, and tax IDs.
          </p>
        </div>
        <button
          onClick={loadData}
          disabled={loading}
          className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2 text-xs font-semibold text-slate-700 shadow-sm hover:bg-slate-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-3.5 text-xs text-rose-700">
          {error}
        </div>
      )}

      <form
        onSubmit={handleRun}
        className="card-elevated rounded-2xl p-6 flex flex-wrap items-end gap-4"
      >
        <div className="flex-1 min-w-[220px]">
          <label className="block text-xs font-medium text-slate-600 mb-1">Purchase Order (PO)</label>
          <select
            value={poId}
            onChange={(e) => setPoId(e.target.value)}
            className="w-full rounded-xl border border-slate-200 bg-slate-50/70 px-3 py-2 text-sm text-slate-900 focus:bg-white focus:border-blue-500 focus:outline-none"
          >
            <option value="">-- Choose PO --</option>
            {poDocs.map((d) => (
              <option key={d.id} value={d.id}>
                {d.file_name}
              </option>
            ))}
          </select>
        </div>
        <div className="flex-1 min-w-[220px]">
          <label className="block text-xs font-medium text-slate-600 mb-1">Invoice</label>
          <select
            value={invId}
            onChange={(e) => setInvId(e.target.value)}
            className="w-full rounded-xl border border-slate-200 bg-slate-50/70 px-3 py-2 text-sm text-slate-900 focus:bg-white focus:border-blue-500 focus:outline-none"
          >
            <option value="">-- Choose Invoice --</option>
            {invDocs.map((d) => (
              <option key={d.id} value={d.id}>
                {d.file_name}
              </option>
            ))}
          </select>
        </div>
        <button
          type="submit"
          disabled={!poId || !invId || running}
          className="inline-flex items-center gap-2 rounded-xl bg-emerald-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm shadow-emerald-600/20 hover:bg-emerald-700 disabled:opacity-50"
        >
          <GitCompareArrows className="h-4 w-4" />
          {running ? "Running..." : "Reconcile Now"}
        </button>
      </form>

      <div className="card-elevated rounded-2xl overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50/80 text-[11px] font-semibold uppercase tracking-wider text-slate-500 border-b border-slate-200/70">
              <tr>
                <th className="px-6 py-3">Purchase Order</th>
                <th className="px-4 py-3">Invoice</th>
                <th className="px-4 py-3">PO / Invoice Total</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-6 py-3 text-right">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {recs.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-6 py-10 text-center text-sm text-slate-500">
                    No reconciliations yet. Select a PO and Invoice above to compare.
                  </td>
                </tr>
              ) : (
                recs.map((r) => (
                  <tr key={r.id} className="hover:bg-slate-50/70">
                    <td className="px-6 py-3.5 font-mono text-xs font-medium text-slate-900">
                      {r.po_file_name || r.po_document_id}
                    </td>
                    <td className="px-4 py-3.5 font-mono text-xs font-medium text-slate-900">
                      {r.invoice_file_name || r.invoice_document_id}
                    </td>
                    <td className="px-4 py-3.5 font-mono text-xs text-slate-700 tabular-nums">
                      {r.po_total} / {r.invoice_total}{" "}
                      <span className="text-amber-700 font-semibold">(diff {r.variance_amount})</span>
                    </td>
                    <td className="px-4 py-3.5">
                      <span className={`rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${recBadge(r.status)}`}>
                        {r.status}
                      </span>
                    </td>
                    <td className="px-6 py-3.5 text-right">
                      <Link
                        href={`/reconciliations/${r.id}`}
                        className="text-xs text-blue-600 hover:text-blue-800 font-semibold"
                      >
                        Inspect &rarr;
                      </Link>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
