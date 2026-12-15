"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { AlertTriangle, ArrowLeft, CheckCircle2, ShieldAlert, XCircle } from "lucide-react";
import { apiFetch, ReconciliationItem } from "@/lib/api";

export default function ReconciliationDetailPage() {
  const params = useParams<{ id: string }>();
  const recId = params.id;

  const [rec, setRec] = useState<ReconciliationItem | null>(null);
  const [note, setNote] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [banner, setBanner] = useState<string | null>(null);

  async function loadRec() {
    setLoading(true);
    try {
      const data = await apiFetch<ReconciliationItem>(`/api/v1/reconciliations/${recId}`);
      setRec(data);
      setNote(data.decision_note || "");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (recId) loadRec();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [recId]);

  async function submitDecision(decision: "APPROVED_WITH_EXCEPTION" | "REJECTED") {
    setSaving(true);
    try {
      const updated = await apiFetch<ReconciliationItem>(
        `/api/v1/reconciliations/${recId}/decide`,
        {
          method: "POST",
          body: JSON.stringify({
            decision,
            note,
            decided_by: "finance-controller@sme.vn",
          }),
        }
      );
      setRec(updated);
      setBanner(`Updated reconciliation status -> ${updated.status}`);
    } finally {
      setSaving(false);
    }
  }

  if (loading && !rec) {
    return <div className="p-8 text-sm text-slate-400">Loading 2-way comparison...</div>;
  }

  if (!rec) {
    return <div className="p-8 text-sm text-rose-300">Reconciliation not found.</div>;
  }

  return (
    <div className="space-y-6 max-w-6xl">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <Link
            href="/reconciliations"
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs"
          >
            <ArrowLeft className="h-3.5 w-3.5" /> All Matches
          </Link>
          <div>
            <h1 className="text-xl font-bold">PO vs Invoice Side-by-Side Reconciliation</h1>
            <p className="text-xs text-slate-400 mt-0.5 font-mono">
              PO: {rec.po_file_name || rec.po_document_id} vs Invoice:{" "}
              {rec.invoice_file_name || rec.invoice_document_id}
            </p>
          </div>
        </div>

        <span
          className={`rounded-lg border px-3 py-1 text-xs font-semibold ${
            rec.status === "MATCHED"
              ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-300"
              : rec.status === "APPROVED_WITH_EXCEPTION"
                ? "border-amber-500/40 bg-amber-500/15 text-amber-300"
                : "border-rose-500/40 bg-rose-500/15 text-rose-300"
          }`}
        >
          {rec.status}
        </span>
      </div>

      {banner && (
        <div className="rounded-lg border border-cyan-500/40 bg-cyan-500/10 px-4 py-2.5 text-xs text-cyan-200">
          {banner}
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="text-xs uppercase text-slate-400">PO Total</div>
          <div className="mt-1 text-2xl font-bold font-mono text-slate-100">{rec.po_total}</div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="text-xs uppercase text-slate-400">Invoice Total</div>
          <div className="mt-1 text-2xl font-bold font-mono text-slate-100">{rec.invoice_total}</div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="text-xs uppercase text-slate-400">Variance (Invoice - PO)</div>
          <div
            className={`mt-1 text-2xl font-bold font-mono ${
              rec.variance_amount === "0" ? "text-emerald-400" : "text-rose-400"
            }`}
          >
            {rec.variance_amount}
          </div>
        </div>
      </div>

      {rec.discrepancies.length > 0 ? (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-4 space-y-2">
          <div className="text-sm font-semibold text-rose-200 flex items-center gap-2">
            <AlertTriangle className="h-4 w-4" />
            {rec.discrepancies.length} Accounting Discrepancies Flagged
          </div>
          {rec.discrepancies.map((d, idx) => (
            <div
              key={`${d.code}-${idx}`}
              className="rounded-lg border border-rose-500/30 bg-slate-950/70 px-3 py-2 text-xs text-rose-200"
            >
              <span className="font-mono font-bold text-rose-400">[{d.code}]</span> {d.message}{" "}
              <span className="text-slate-400">
                (PO={d.po_value} · Inv={d.invoice_value})
              </span>
            </div>
          ))}
        </div>
      ) : (
        <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4 text-sm text-emerald-200 flex items-center gap-2">
          <CheckCircle2 className="h-4 w-4 text-emerald-400" />
          100% matched across Vendor/Buyer Tax ID, item quantities, and unit prices.
        </div>
      )}

      <div className="rounded-xl border border-slate-800 bg-slate-900/50 overflow-hidden">
        <div className="border-b border-slate-800 px-5 py-3 text-sm font-semibold">
          Line-by-Line Comparison (PO vs Invoice)
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-900 uppercase text-slate-400">
              <tr>
                <th className="px-4 py-3">Item Description</th>
                <th className="px-4 py-3">PO Qty</th>
                <th className="px-4 py-3">Inv Qty</th>
                <th className="px-4 py-3">PO Unit Price</th>
                <th className="px-4 py-3">Inv Unit Price</th>
                <th className="px-4 py-3">PO / Inv Amount</th>
                <th className="px-4 py-3">Flags</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {rec.line_comparisons.map((row, idx) => {
                const qtyBad = row.issues.includes("QTY_OVERBILLED");
                const priceBad = row.issues.includes("PRICE_MISMATCH");
                const unordered = row.issues.includes("UNORDERED_ITEM");
                return (
                  <tr
                    key={`${row.invoice_index}-${idx}`}
                    className={row.issues.length > 0 ? "bg-rose-950/20" : ""}
                  >
                    <td className="px-4 py-3">
                      <div className="font-medium text-slate-100">{row.item_name_invoice}</div>
                      <div className="text-[11px] text-slate-500">
                        PO match: {row.item_name_po || "(None)"} ({(row.similarity * 100).toFixed(0)}%)
                      </div>
                    </td>
                    <td className="px-4 py-3 font-mono">{row.po_qty ?? "-"}</td>
                    <td
                      className={`px-4 py-3 font-mono ${
                        qtyBad ? "text-rose-300 font-bold bg-rose-500/20" : ""
                      }`}
                    >
                      {row.invoice_qty}
                    </td>
                    <td className="px-4 py-3 font-mono">{row.po_unit_price ?? "-"}</td>
                    <td
                      className={`px-4 py-3 font-mono ${
                        priceBad ? "text-rose-300 font-bold bg-rose-500/20" : ""
                      }`}
                    >
                      {row.invoice_unit_price}
                    </td>
                    <td className="px-4 py-3 font-mono">
                      {row.po_amount ?? "-"} / {row.invoice_amount}
                    </td>
                    <td className="px-4 py-3">
                      {row.issues.length === 0 ? (
                        <span className="text-emerald-400 font-medium">OK</span>
                      ) : (
                        <span
                          className={`rounded px-2 py-0.5 font-mono font-semibold ${
                            unordered ? "bg-rose-500/25 text-rose-300" : "bg-amber-500/20 text-amber-300"
                          }`}
                        >
                          {row.issues.join(", ")}
                        </span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
        <div className="text-sm font-semibold">Controller Resolution</div>
        <textarea
          rows={2}
          value={note}
          onChange={(e) => setNote(e.target.value)}
          placeholder="Add exception rationale or rejection reason..."
          className="w-full rounded-lg border border-slate-700 bg-slate-950 p-3 text-xs text-slate-100"
        />
        <div className="flex flex-wrap gap-3">
          <button
            onClick={() => submitDecision("APPROVED_WITH_EXCEPTION")}
            disabled={saving}
            className="inline-flex items-center gap-1.5 rounded-lg bg-amber-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-amber-400"
          >
            <ShieldAlert className="h-4 w-4" /> Approve with Exception
          </button>
          <button
            onClick={() => submitDecision("REJECTED")}
            disabled={saving}
            className="inline-flex items-center gap-1.5 rounded-lg bg-rose-500 px-4 py-2 text-xs font-semibold text-white hover:bg-rose-400"
          >
            <XCircle className="h-4 w-4" /> Reject Invoice
          </button>
        </div>
      </div>
    </div>
  );
}
