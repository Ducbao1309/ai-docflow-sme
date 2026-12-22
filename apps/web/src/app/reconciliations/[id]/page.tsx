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
    return <div className="p-8 text-sm text-slate-500">Loading 2-way comparison...</div>;
  }

  if (!rec) {
    return <div className="p-8 text-sm text-rose-700">Reconciliation not found.</div>;
  }

  return (
    <div className="space-y-6 max-w-6xl mx-auto">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <Link
            href="/reconciliations"
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 shadow-sm hover:bg-slate-50"
          >
            <ArrowLeft className="h-3.5 w-3.5" /> All Matches
          </Link>
          <div>
            <h1 className="text-xl font-bold text-slate-900">PO vs Invoice Side-by-Side</h1>
            <p className="text-xs text-slate-500 mt-0.5 font-mono">
              PO: {rec.po_file_name || rec.po_document_id} vs Invoice:{" "}
              {rec.invoice_file_name || rec.invoice_document_id}
            </p>
          </div>
        </div>

        <span
          className={`rounded-full border px-3.5 py-1 text-xs font-bold ${
            rec.status === "MATCHED"
              ? "border-emerald-200 bg-emerald-50 text-emerald-700"
              : rec.status === "APPROVED_WITH_EXCEPTION"
                ? "border-amber-200 bg-amber-50 text-amber-800"
                : "border-rose-200 bg-rose-50 text-rose-700"
          }`}
        >
          {rec.status}
        </span>
      </div>

      {banner && (
        <div className="rounded-xl border border-blue-200 bg-blue-50 px-4 py-2.5 text-xs font-medium text-blue-800">
          {banner}
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="card-elevated rounded-2xl p-5">
          <div className="text-xs font-semibold uppercase tracking-wider text-slate-500">PO Total</div>
          <div className="mt-1.5 text-2xl font-bold font-mono text-slate-900 tabular-nums">
            {rec.po_total}
          </div>
        </div>
        <div className="card-elevated rounded-2xl p-5">
          <div className="text-xs font-semibold uppercase tracking-wider text-slate-500">Invoice Total</div>
          <div className="mt-1.5 text-2xl font-bold font-mono text-slate-900 tabular-nums">
            {rec.invoice_total}
          </div>
        </div>
        <div className="card-elevated rounded-2xl p-5">
          <div className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Variance (Invoice - PO)
          </div>
          <div
            className={`mt-1.5 text-2xl font-bold font-mono tabular-nums ${
              rec.variance_amount === "0" ? "text-emerald-600" : "text-rose-600"
            }`}
          >
            {rec.variance_amount}
          </div>
        </div>
      </div>

      {rec.discrepancies.length > 0 ? (
        <div className="rounded-2xl border border-rose-200 bg-rose-50/70 p-5 space-y-2.5">
          <div className="text-sm font-bold text-rose-800 flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 text-rose-600" />
            {rec.discrepancies.length} Accounting Discrepancies Flagged
          </div>
          {rec.discrepancies.map((d, idx) => (
            <div
              key={`${d.code}-${idx}`}
              className="rounded-xl border border-rose-200 bg-white px-3.5 py-2.5 text-xs text-rose-800"
            >
              <span className="font-mono font-bold text-rose-600">[{d.code}]</span> {d.message}{" "}
              <span className="text-slate-500">
                (PO={d.po_value} · Inv={d.invoice_value})
              </span>
            </div>
          ))}
        </div>
      ) : (
        <div className="rounded-2xl border border-emerald-200 bg-emerald-50 p-4 text-sm font-medium text-emerald-800 flex items-center gap-2">
          <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" />
          100% matched across Vendor/Buyer Tax ID, item quantities, and unit prices.
        </div>
      )}

      <div className="card-elevated rounded-2xl overflow-hidden">
        <div className="border-b border-slate-200/80 px-6 py-4 text-[15px] font-semibold text-slate-900">
          Line-by-Line Comparison
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50/80 uppercase text-slate-500 font-semibold border-b border-slate-200/70">
              <tr>
                <th className="px-6 py-3">Item Description</th>
                <th className="px-4 py-3">PO Qty</th>
                <th className="px-4 py-3">Inv Qty</th>
                <th className="px-4 py-3">PO Unit Price</th>
                <th className="px-4 py-3">Inv Unit Price</th>
                <th className="px-4 py-3">PO / Inv Amount</th>
                <th className="px-6 py-3">Flags</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {rec.line_comparisons.map((row, idx) => {
                const qtyBad = row.issues.includes("QTY_OVERBILLED");
                const priceBad = row.issues.includes("PRICE_MISMATCH");
                const unordered = row.issues.includes("UNORDERED_ITEM");
                return (
                  <tr
                    key={`${row.invoice_index}-${idx}`}
                    className={row.issues.length > 0 ? "bg-rose-50/50" : "hover:bg-slate-50/70"}
                  >
                    <td className="px-6 py-3.5">
                      <div className="font-semibold text-slate-900">{row.item_name_invoice}</div>
                      <div className="text-[11px] text-slate-500 mt-0.5">
                        PO match: {row.item_name_po || "(None)"} ({(row.similarity * 100).toFixed(0)}%)
                      </div>
                    </td>
                    <td className="px-4 py-3.5 font-mono tabular-nums text-slate-700">
                      {row.po_qty ?? "-"}
                    </td>
                    <td
                      className={`px-4 py-3.5 font-mono tabular-nums ${
                        qtyBad ? "text-rose-700 font-bold bg-rose-100/70" : "text-slate-900"
                      }`}
                    >
                      {row.invoice_qty}
                    </td>
                    <td className="px-4 py-3.5 font-mono tabular-nums text-slate-700">
                      {row.po_unit_price ?? "-"}
                    </td>
                    <td
                      className={`px-4 py-3.5 font-mono tabular-nums ${
                        priceBad ? "text-rose-700 font-bold bg-rose-100/70" : "text-slate-900"
                      }`}
                    >
                      {row.invoice_unit_price}
                    </td>
                    <td className="px-4 py-3.5 font-mono tabular-nums text-slate-700">
                      {row.po_amount ?? "-"} / {row.invoice_amount}
                    </td>
                    <td className="px-6 py-3.5">
                      {row.issues.length === 0 ? (
                        <span className="text-emerald-700 font-semibold">OK</span>
                      ) : (
                        <span
                          className={`rounded-full border px-2.5 py-0.5 font-mono text-[11px] font-semibold ${
                            unordered
                              ? "bg-rose-100 border-rose-200 text-rose-700"
                              : "bg-amber-100 border-amber-200 text-amber-800"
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

      <div className="card-elevated rounded-2xl p-6 space-y-3">
        <div className="text-sm font-bold text-slate-900">Controller Resolution</div>
        <textarea
          rows={2}
          value={note}
          onChange={(e) => setNote(e.target.value)}
          placeholder="Add exception rationale or rejection reason..."
          className="w-full rounded-xl border border-slate-200 bg-slate-50/70 p-3 text-xs text-slate-900 focus:bg-white focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/15"
        />
        <div className="flex flex-wrap gap-3">
          <button
            onClick={() => submitDecision("APPROVED_WITH_EXCEPTION")}
            disabled={saving}
            className="inline-flex items-center gap-1.5 rounded-xl bg-amber-500 px-4 py-2 text-xs font-semibold text-white hover:bg-amber-600 shadow-sm"
          >
            <ShieldAlert className="h-4 w-4" /> Approve with Exception
          </button>
          <button
            onClick={() => submitDecision("REJECTED")}
            disabled={saving}
            className="inline-flex items-center gap-1.5 rounded-xl bg-rose-600 px-4 py-2 text-xs font-semibold text-white hover:bg-rose-700 shadow-sm"
          >
            <XCircle className="h-4 w-4" /> Reject Invoice
          </button>
        </div>
      </div>
    </div>
  );
}
