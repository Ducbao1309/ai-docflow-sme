"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  Eye,
  FileUp,
  GitCompareArrows,
  RefreshCw,
} from "lucide-react";
import {
  API_URL,
  apiFetch,
  DocumentItem,
  getSavedTenantSlug,
  ReconciliationItem,
  setSavedTenantSlug,
} from "@/lib/api";

function statusBadge(status: string) {
  if (status === "APPROVED") return "bg-emerald-500/15 text-emerald-300 border-emerald-500/30";
  if (status === "EXTRACTED") return "bg-cyan-500/15 text-cyan-300 border-cyan-500/30";
  if (status === "NEEDS_REVIEW") return "bg-amber-500/15 text-amber-300 border-amber-500/30";
  if (status === "FAILED") return "bg-rose-500/15 text-rose-300 border-rose-500/30";
  return "bg-slate-800 text-slate-300 border-slate-700";
}

function ruleBadge(ruleStatus: string) {
  if (ruleStatus === "PASSED") return "bg-emerald-500/15 text-emerald-300";
  if (ruleStatus === "FAILED") return "bg-rose-500/15 text-rose-300";
  return "bg-slate-800 text-slate-400";
}

export default function DocumentsHomePage() {
  const router = useRouter();
  const [docs, setDocs] = useState<DocumentItem[]>([]);
  const [recs, setRecs] = useState<ReconciliationItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [file, setFile] = useState<File | null>(null);
  const [tenantSlug, setTenantSlug] = useState("saigon-sme");
  const [docType, setDocType] = useState("invoice");
  const [uploading, setUploading] = useState(false);

  const [poId, setPoId] = useState("");
  const [invId, setInvId] = useState("");
  const [matching, setMatching] = useState(false);

  async function loadAll() {
    setLoading(true);
    setError(null);
    try {
      const [docList, recList] = await Promise.all([
        apiFetch<DocumentItem[]>("/api/v1/documents"),
        apiFetch<ReconciliationItem[]>("/api/v1/reconciliations"),
      ]);
      setDocs(docList);
      setRecs(recList);

      const firstPo = docList.find((d) => d.doc_type === "purchase_order");
      const firstInv = docList.find((d) => d.doc_type === "invoice");
      if (firstPo && !poId) setPoId(firstPo.id);
      if (firstInv && !invId) setInvId(firstInv.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load documents");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    setTenantSlug(getSavedTenantSlug());
    loadAll();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function handleUpload(e: React.FormEvent) {
    e.preventDefault();
    if (!file) return;
    setUploading(true);
    setError(null);
    setSavedTenantSlug(tenantSlug);
    try {
      const form = new FormData();
      form.append("file", file);
      form.append("tenant_slug", tenantSlug);
      form.append("doc_type", docType);
      form.append("wait", "true");
      const res = await apiFetch<{ document: DocumentItem }>("/api/v1/documents/upload", {
        method: "POST",
        body: form,
      });
      window.dispatchEvent(new Event("docflow-billing-updated"));
      await loadAll();
      router.push(`/documents/${res.document.id}`);
    } catch (err) {
      window.dispatchEvent(new Event("docflow-billing-updated"));
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
    }
  }

  async function handleReconcile(e: React.FormEvent) {
    e.preventDefault();
    if (!poId || !invId) return;
    setMatching(true);
    setError(null);
    try {
      const rec = await apiFetch<ReconciliationItem>("/api/v1/reconciliations", {
        method: "POST",
        body: JSON.stringify({ po_document_id: poId, invoice_document_id: invId }),
      });
      router.push(`/reconciliations/${rec.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reconciliation failed");
    } finally {
      setMatching(false);
    }
  }

  const needsReviewCount = docs.filter((d) => d.status === "NEEDS_REVIEW").length;
  const ruleFailedCount = docs.filter((d) => d.rule_status === "FAILED").length;
  const poDocs = docs.filter((d) => d.doc_type === "purchase_order");
  const invDocs = docs.filter((d) => d.doc_type === "invoice");

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Document Ingestion & Review Queue</h1>
          <p className="text-sm text-slate-400 mt-1">
            Upload invoices/POs, inspect RapidOCR bounding boxes, verify Decimal rules, and export Excel.
          </p>
        </div>
        <button
          onClick={loadAll}
          disabled={loading}
          className="inline-flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-900 px-3.5 py-2 text-sm hover:bg-slate-800"
        >
          <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-4 text-sm text-rose-200 flex flex-wrap items-center justify-between gap-3">
          <span>{error}</span>
          {(error.includes("402") || error.includes("QUOTA_EXCEEDED")) && (
            <Link
              href="/billing"
              className="rounded-lg bg-amber-400 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-amber-300"
            >
              Upgrade Plan &rarr; /billing
            </Link>
          )}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {[
          { label: "Total Documents", value: docs.length, sub: "Stored in MinIO / Local" },
          { label: "Needs Review", value: needsReviewCount, sub: "Confidence < 0.85 or missing" },
          { label: "Rule Violations", value: ruleFailedCount, sub: "Decimal math / tax format" },
          { label: "2-Way Matches", value: recs.length, sub: "PO vs Invoice audits" },
        ].map((card) => (
          <div
            key={card.label}
            className="rounded-xl border border-slate-800 bg-slate-900/60 p-4"
          >
            <div className="text-xs font-medium uppercase tracking-wider text-slate-400">
              {card.label}
            </div>
            <div className="mt-1.5 text-2xl font-bold text-slate-100">{card.value}</div>
            <div className="mt-1 text-xs text-slate-400">{card.sub}</div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <form
          onSubmit={handleUpload}
          className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-4"
        >
          <div className="font-semibold text-sm flex items-center gap-2">
            <FileUp className="h-4 w-4 text-cyan-400" />
            Upload Document (PDF / PNG / JPG &lt;= 20MB)
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <input
              type="text"
              value={tenantSlug}
              onChange={(e) => {
                setTenantSlug(e.target.value);
                setSavedTenantSlug(e.target.value);
              }}
              placeholder="Tenant slug"
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
            />
            <select
              value={docType}
              onChange={(e) => setDocType(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
            >
              <option value="invoice">Invoice (Hóa đơn)</option>
              <option value="purchase_order">Purchase Order (PO)</option>
              <option value="delivery_note">Delivery Note</option>
              <option value="contract">Contract</option>
            </select>
            <input
              type="file"
              accept=".pdf,.png,.jpg,.jpeg"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
              className="text-xs text-slate-300 file:mr-3 file:rounded-md file:border-0 file:bg-slate-800 file:px-3 file:py-1.5 file:text-xs file:text-slate-100"
            />
          </div>
          <button
            type="submit"
            disabled={!file || uploading}
            className="inline-flex items-center gap-2 rounded-lg bg-cyan-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
          >
            <FileUp className="h-4 w-4" />
            {uploading ? "Processing OCR & AegisGate..." : "Upload & Open Split-View"}
          </button>
        </form>

        <form
          onSubmit={handleReconcile}
          className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-4"
        >
          <div className="font-semibold text-sm flex items-center gap-2">
            <GitCompareArrows className="h-4 w-4 text-emerald-400" />
            Run 2-Way Match (Purchase Order vs Invoice)
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs text-slate-400 mb-1">Purchase Order (PO)</label>
              <select
                value={poId}
                onChange={(e) => setPoId(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
              >
                <option value="">-- Select PO --</option>
                {poDocs.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.file_name} ({d.status})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">VAT Invoice</label>
              <select
                value={invId}
                onChange={(e) => setInvId(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
              >
                <option value="">-- Select Invoice --</option>
                {invDocs.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.file_name} ({d.status})
                  </option>
                ))}
              </select>
            </div>
          </div>
          <button
            type="submit"
            disabled={!poId || !invId || matching}
            className="inline-flex items-center gap-2 rounded-lg bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-50"
          >
            <GitCompareArrows className="h-4 w-4" />
            {matching ? "Matching Decimal Rules..." : "Compare PO vs Invoice"}
          </button>
        </form>
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-900/50 overflow-hidden">
        <div className="border-b border-slate-800 px-5 py-3.5 font-semibold text-sm">
          Processed Documents
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-900 text-xs uppercase text-slate-400">
              <tr>
                <th className="px-4 py-3">Document</th>
                <th className="px-4 py-3">Type / Pages</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Rule Engine</th>
                <th className="px-4 py-3">AegisGate Cost</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {docs.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-8 text-center text-slate-500">
                    No documents uploaded yet. Upload a sample PDF or PNG above.
                  </td>
                </tr>
              ) : (
                docs.map((d) => (
                  <tr key={d.id} className="hover:bg-slate-800/30">
                    <td className="px-4 py-3">
                      <div className="font-mono text-xs font-semibold text-slate-100">
                        {d.file_name}
                      </div>
                      <div className="text-[11px] text-slate-500">Tenant: {d.tenant_slug}</div>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-300">
                      {d.doc_type} · {d.page_count}p
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={`rounded-md border px-2 py-0.5 text-xs font-medium ${statusBadge(
                          d.status
                        )}`}
                      >
                        {d.status}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-xs">
                      <span
                        className={`inline-flex items-center gap-1 rounded px-2 py-0.5 font-medium ${ruleBadge(
                          d.rule_status
                        )}`}
                      >
                        {d.rule_status === "PASSED" ? (
                          <CheckCircle2 className="h-3.5 w-3.5" />
                        ) : d.rule_status === "FAILED" ? (
                          <AlertTriangle className="h-3.5 w-3.5" />
                        ) : null}
                        {d.rule_status}
                        {d.rule_issues.length > 0 ? ` (${d.rule_issues.length})` : ""}
                      </span>
                    </td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-400">
                      {d.ai_provider || "-"} · ${d.ai_cost_usd.toFixed(6)}
                    </td>
                    <td className="px-4 py-3 text-right space-x-2 whitespace-nowrap">
                      <Link
                        href={`/documents/${d.id}`}
                        className="inline-flex items-center gap-1 rounded-lg bg-cyan-500/15 border border-cyan-500/30 px-2.5 py-1 text-xs font-medium text-cyan-300 hover:bg-cyan-500/25"
                      >
                        <Eye className="h-3.5 w-3.5" /> Split-View
                      </Link>
                      <a
                        href={`${API_URL}/api/v1/documents/${d.id}/export`}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1 text-xs text-slate-200 hover:bg-slate-800"
                      >
                        <Download className="h-3.5 w-3.5" /> .xlsx
                      </a>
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
