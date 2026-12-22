"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  Eye,
  FileText,
  FileUp,
  GitCompareArrows,
  RefreshCw,
  ShieldCheck,
  Sparkles,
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
  if (status === "APPROVED") return "bg-emerald-50 text-emerald-700 border-emerald-200";
  if (status === "EXTRACTED") return "bg-blue-50 text-blue-700 border-blue-200";
  if (status === "NEEDS_REVIEW") return "bg-amber-50 text-amber-700 border-amber-200";
  if (status === "FAILED") return "bg-rose-50 text-rose-700 border-rose-200";
  return "bg-slate-100 text-slate-600 border-slate-200";
}

function ruleBadge(ruleStatus: string) {
  if (ruleStatus === "PASSED") return "bg-emerald-50 text-emerald-700 border border-emerald-200";
  if (ruleStatus === "FAILED") return "bg-rose-50 text-rose-700 border border-rose-200";
  return "bg-slate-100 text-slate-600 border border-slate-200";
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
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-blue-50 border border-blue-100 px-2.5 py-0.5 text-[11px] font-semibold text-blue-700 mb-2">
            <Sparkles className="h-3 w-3" /> Document Automation Suite
          </div>
          <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-slate-900">
            Accounts Payable &amp; Review Queue
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Ingest invoices &amp; POs, verify grounded OCR coordinates, enforce exact Decimal math, and export clean Excel workbooks.
          </p>
        </div>
        <button
          onClick={loadAll}
          disabled={loading}
          className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-700 shadow-sm hover:bg-slate-50 transition"
        >
          <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700 flex flex-wrap items-center justify-between gap-3">
          <span>{error}</span>
          {(error.includes("402") || error.includes("QUOTA_EXCEEDED")) && (
            <Link
              href="/billing"
              className="rounded-lg bg-amber-500 px-3 py-1.5 text-xs font-semibold text-white hover:bg-amber-600"
            >
              Upgrade Plan
            </Link>
          )}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {[
          {
            label: "Total Documents",
            value: docs.length,
            sub: "Cloud / Object Storage",
            icon: FileText,
            tint: "bg-blue-50 text-blue-600",
          },
          {
            label: "Needs Review",
            value: needsReviewCount,
            sub: "Confidence < 85% or missing bbox",
            icon: AlertTriangle,
            tint: "bg-amber-50 text-amber-600",
          },
          {
            label: "Rule Violations",
            value: ruleFailedCount,
            sub: "Decimal math / tax ID format",
            icon: ShieldCheck,
            tint: "bg-rose-50 text-rose-600",
          },
          {
            label: "2-Way Matches",
            value: recs.length,
            sub: "PO vs Invoice audit runs",
            icon: GitCompareArrows,
            tint: "bg-emerald-50 text-emerald-600",
          },
        ].map((card) => {
          const Icon = card.icon;
          return (
            <div key={card.label} className="card-elevated rounded-2xl p-5 flex items-start justify-between gap-3">
              <div>
                <div className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                  {card.label}
                </div>
                <div className="mt-2 text-3xl font-bold tracking-tight text-slate-900 tabular-nums">
                  {card.value}
                </div>
                <div className="mt-1 text-xs text-slate-500">{card.sub}</div>
              </div>
              <div className={`h-10 w-10 rounded-xl flex items-center justify-center shrink-0 ${card.tint}`}>
                <Icon className="h-5 w-5" />
              </div>
            </div>
          );
        })}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <form onSubmit={handleUpload} className="card-elevated rounded-2xl p-6 space-y-4">
          <div className="flex items-center justify-between">
            <div className="font-semibold text-[15px] text-slate-900 flex items-center gap-2">
              <div className="h-8 w-8 rounded-lg bg-blue-50 text-blue-600 flex items-center justify-center">
                <FileUp className="h-4 w-4" />
              </div>
              Upload Document
            </div>
            <span className="text-[11px] font-medium text-slate-400">PDF / PNG / JPG &le; 20MB</span>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">Workspace Tenant</label>
              <input
                type="text"
                value={tenantSlug}
                onChange={(e) => {
                  setTenantSlug(e.target.value);
                  setSavedTenantSlug(e.target.value);
                }}
                placeholder="saigon-sme"
                className="w-full rounded-xl border border-slate-200 bg-slate-50/70 px-3 py-2 text-sm text-slate-900 focus:bg-white focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/15"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">Document Type</label>
              <select
                value={docType}
                onChange={(e) => setDocType(e.target.value)}
                className="w-full rounded-xl border border-slate-200 bg-slate-50/70 px-3 py-2 text-sm text-slate-900 focus:bg-white focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/15"
              >
                <option value="invoice">Invoice</option>
                <option value="purchase_order">Purchase Order (PO)</option>
                <option value="delivery_note">Delivery Note</option>
                <option value="contract">Contract</option>
              </select>
            </div>
          </div>

          <label className="block rounded-xl border-2 border-dashed border-slate-200 hover:border-blue-400 bg-slate-50/60 hover:bg-blue-50/30 px-4 py-3.5 cursor-pointer transition">
            <input
              type="file"
              accept=".pdf,.png,.jpg,.jpeg"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
              className="sr-only"
            />
            <div className="flex items-center justify-between gap-3">
              <div className="min-w-0">
                <div className="text-sm font-medium text-slate-800 truncate">
                  {file ? file.name : "Choose a PDF invoice or scan to extract"}
                </div>
                <div className="text-xs text-slate-500">
                  {file ? `${(file.size / 1024).toFixed(1)} KB ready` : "SHA-256 deduplication enabled"}
                </div>
              </div>
              <span className="shrink-0 rounded-lg bg-white border border-slate-200 px-3 py-1.5 text-xs font-semibold text-slate-700 shadow-sm">
                Browse
              </span>
            </div>
          </label>

          <button
            type="submit"
            disabled={!file || uploading}
            className="w-full sm:w-auto inline-flex items-center justify-center gap-2 rounded-xl bg-blue-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm shadow-blue-600/20 hover:bg-blue-700 disabled:opacity-50 transition"
          >
            <FileUp className="h-4 w-4" />
            {uploading ? "Extracting & Grounding..." : "Upload & Open Split-View"}
          </button>
        </form>

        <form onSubmit={handleReconcile} className="card-elevated rounded-2xl p-6 space-y-4 flex flex-col justify-between">
          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <div className="font-semibold text-[15px] text-slate-900 flex items-center gap-2">
                <div className="h-8 w-8 rounded-lg bg-emerald-50 text-emerald-600 flex items-center justify-center">
                  <GitCompareArrows className="h-4 w-4" />
                </div>
                Run 2-Way Match
              </div>
              <span className="text-[11px] font-medium text-emerald-700 bg-emerald-50 border border-emerald-200 px-2 py-0.5 rounded-full">
                Exact Decimal Engine
              </span>
            </div>
            <p className="text-xs text-slate-500 leading-relaxed">
              Cross-check Purchase Order commitments against billed VAT invoices to catch overbilling, price hikes, MST mismatches, and unordered line items.
            </p>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Purchase Order (PO)</label>
                <select
                  value={poId}
                  onChange={(e) => setPoId(e.target.value)}
                  className="w-full rounded-xl border border-slate-200 bg-slate-50/70 px-3 py-2 text-sm text-slate-900 focus:bg-white focus:border-emerald-500 focus:outline-none focus:ring-2 focus:ring-emerald-500/15"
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
                <label className="block text-xs font-medium text-slate-600 mb-1">VAT Invoice</label>
                <select
                  value={invId}
                  onChange={(e) => setInvId(e.target.value)}
                  className="w-full rounded-xl border border-slate-200 bg-slate-50/70 px-3 py-2 text-sm text-slate-900 focus:bg-white focus:border-emerald-500 focus:outline-none focus:ring-2 focus:ring-emerald-500/15"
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
          </div>

          <button
            type="submit"
            disabled={!poId || !invId || matching}
            className="w-full sm:w-auto self-start inline-flex items-center justify-center gap-2 rounded-xl bg-emerald-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm shadow-emerald-600/20 hover:bg-emerald-700 disabled:opacity-50 transition"
          >
            <GitCompareArrows className="h-4 w-4" />
            {matching ? "Matching Rules..." : "Compare PO vs Invoice"}
          </button>
        </form>
      </div>

      <div className="card-elevated rounded-2xl overflow-hidden">
        <div className="border-b border-slate-200/80 px-6 py-4 flex items-center justify-between">
          <div className="font-semibold text-[15px] text-slate-900">Processed Documents</div>
          <span className="text-xs font-medium text-slate-500 tabular-nums">{docs.length} total</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50/80 text-[11px] font-semibold uppercase tracking-wider text-slate-500 border-b border-slate-200/70">
              <tr>
                <th className="px-6 py-3">Document</th>
                <th className="px-4 py-3">Type / Pages</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Rule Engine</th>
                <th className="px-4 py-3">AI Cost</th>
                <th className="px-6 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {docs.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-6 py-12 text-center">
                    <div className="mx-auto mb-3 h-11 w-11 rounded-2xl bg-slate-100 text-slate-400 flex items-center justify-center">
                      <FileText className="h-5 w-5" />
                    </div>
                    <div className="text-sm font-medium text-slate-700">No documents processed yet</div>
                    <div className="text-xs text-slate-500 mt-0.5">
                      Upload a sample invoice or purchase order PDF above to inspect OCR grounding.
                    </div>
                  </td>
                </tr>
              ) : (
                docs.map((d) => (
                  <tr key={d.id} className="hover:bg-slate-50/70 transition">
                    <td className="px-6 py-3.5">
                      <div className="font-mono text-xs font-semibold text-slate-900">
                        {d.file_name}
                      </div>
                      <div className="text-[11px] text-slate-500 mt-0.5">Tenant: {d.tenant_slug}</div>
                    </td>
                    <td className="px-4 py-3.5 text-xs text-slate-600 capitalize">
                      {d.doc_type.replace("_", " ")} · <span className="tabular-nums">{d.page_count}p</span>
                    </td>
                    <td className="px-4 py-3.5">
                      <span
                        className={`inline-flex rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${statusBadge(
                          d.status
                        )}`}
                      >
                        {d.status}
                      </span>
                    </td>
                    <td className="px-4 py-3.5 text-xs">
                      <span
                        className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${ruleBadge(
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
                    <td className="px-4 py-3.5 font-mono text-xs text-slate-600 tabular-nums">
                      {d.ai_provider || "-"} · ${d.ai_cost_usd.toFixed(6)}
                    </td>
                    <td className="px-6 py-3.5 text-right space-x-2 whitespace-nowrap">
                      <Link
                        href={`/documents/${d.id}`}
                        className="inline-flex items-center gap-1 rounded-lg bg-blue-50 border border-blue-200 px-3 py-1.5 text-xs font-semibold text-blue-700 hover:bg-blue-100 transition"
                      >
                        <Eye className="h-3.5 w-3.5" /> Split-View
                      </Link>
                      <a
                        href={`${API_URL}/api/v1/documents/${d.id}/export`}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 transition"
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
