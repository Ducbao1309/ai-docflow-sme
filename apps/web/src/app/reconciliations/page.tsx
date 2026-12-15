"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { GitCompareArrows, RefreshCw } from "lucide-react";
import { apiFetch, DocumentItem, ReconciliationItem } from "@/lib/api";

function recBadge(status: string) {
  if (status === "MATCHED") return "bg-emerald-500/15 text-emerald-300 border-emerald-500/30";
  if (status === "APPROVED_WITH_EXCEPTION")
    return "bg-amber-500/15 text-amber-300 border-amber-500/30";
  return "bg-rose-500/15 text-rose-300 border-rose-500/30";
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
    <div className="space-y-6 max-w-6xl">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold">2-Way Matching: Purchase Order vs Invoice</h1>
          <p className="text-sm text-slate-400 mt-1">
            Deterministic Decimal verification of unit prices, billed quantities, unordered items, and MST.
          </p>
        </div>
        <button
          onClick={loadData}
          disabled={loading}
          className="inline-flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-200">
          {error}
        </div>
      )}

      <form
        onSubmit={handleRun}
        className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 flex flex-wrap items-end gap-4"
      >
        <div className="flex-1 min-w-[220px]">
          <label className="block text-xs text-slate-400 mb-1">Purchase Order (PO)</label>
          <select
            value={poId}
            onChange={(e) => setPoId(e.target.value)}
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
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
          <label className="block text-xs text-slate-400 mb-1">Invoice (Hóa đơn)</label>
          <select
            value={invId}
            onChange={(e) => setInvId(e.target.value)}
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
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
          className="inline-flex items-center gap-2 rounded-lg bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-50"
        >
          <GitCompareArrows className="h-4 w-4" />
          {running ? "Running..." : "Reconcile Now"}
        </button>
      </form>

      <div className="rounded-xl border border-slate-800 bg-slate-900/50 overflow-hidden">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-900 text-xs uppercase text-slate-400">
            <tr>
              <th className="px-4 py-3">Purchase Order</th>
              <th className="px-4 py-3">Invoice</th>
              <th className="px-4 py-3">PO / Invoice Total</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3 text-right">Details</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70">
            {recs.length === 0 ? (
              <tr>
                <td colSpan={5} className="px-4 py-8 text-center text-slate-500">
                  No reconciliations yet.
                </td>
              </tr>
            ) : (
              recs.map((r) => (
                <tr key={r.id} className="hover:bg-slate-800/30">
                  <td className="px-4 py-3 font-mono text-xs">{r.po_file_name || r.po_document_id}</td>
                  <td className="px-4 py-3 font-mono text-xs">
                    {r.invoice_file_name || r.invoice_document_id}
                  </td>
                  <td className="px-4 py-3 font-mono text-xs">
                    {r.po_total} / {r.invoice_total}{" "}
                    <span className="text-amber-300">(diff {r.variance_amount})</span>
                  </td>
                  <td className="px-4 py-3">
                    <span className={`rounded border px-2 py-0.5 text-xs ${recBadge(r.status)}`}>
                      {r.status}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-right">
                    <Link
                      href={`/reconciliations/${r.id}`}
                      className="text-xs text-cyan-400 hover:underline font-medium"
                    >
                      Inspect Comparison -&gt;
                    </Link>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
