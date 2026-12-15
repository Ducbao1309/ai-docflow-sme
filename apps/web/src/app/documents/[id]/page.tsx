"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Download,
  History,
  Save,
  Send,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import {
  API_URL,
  apiFetch,
  DocumentDetailResponse,
  ExtractedFieldItem,
} from "@/lib/api";

const ZOOM_LEVELS = [75, 100, 150] as const;

export default function DocumentSplitViewPage() {
  const params = useParams<{ id: string }>();
  const docId = params.id;

  const [detail, setDetail] = useState<DocumentDetailResponse | null>(null);
  const [draftValues, setDraftValues] = useState<Record<string, string>>({});
  const [editedBy, setEditedBy] = useState("accountant@sme.vn");
  const [activeFieldKey, setActiveFieldKey] = useState<string | null>(null);
  const [zoom, setZoom] = useState<number>(100);
  const [activePage, setActivePage] = useState<number>(1);
  const [forceApprove, setForceApprove] = useState(false);

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [approving, setApproving] = useState(false);
  const [banner, setBanner] = useState<{ kind: "ok" | "err"; text: string } | null>(null);

  const boxRefs = useRef<Record<string, HTMLButtonElement | null>>({});
  const inputRefs = useRef<Record<string, HTMLInputElement | null>>({});

  async function loadDetail() {
    setLoading(true);
    try {
      const res = await apiFetch<DocumentDetailResponse>(`/api/v1/documents/${docId}`);
      setDetail(res);
      const initial: Record<string, string> = {};
      for (const f of res.fields) {
        initial[f.field_key] = f.field_value;
      }
      setDraftValues(initial);
    } catch (err) {
      setBanner({
        kind: "err",
        text: err instanceof Error ? err.message : "Failed to load document",
      });
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (docId) loadDetail();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [docId]);

  const violatingKeys = useMemo(() => {
    const keys = new Set<string>();
    for (const iss of detail?.document.rule_issues || []) {
      keys.add(iss.field_key);
    }
    return keys;
  }, [detail]);

  const scalarFields = useMemo(
    () => (detail?.fields || []).filter((f) => !f.is_line_item),
    [detail]
  );

  const lineRows = useMemo(() => {
    const map = new Map<number, Record<string, ExtractedFieldItem>>();
    for (const f of detail?.fields || []) {
      if (!f.is_line_item) continue;
      const m = f.field_key.match(/^line_items\[(\d+)\]\.(\w+)$/);
      if (!m) continue;
      const idx = Number(m[1]);
      const col = m[2];
      const existing = map.get(idx) || {};
      existing[col] = f;
      map.set(idx, existing);
    }
    return Array.from(map.entries())
      .sort((a, b) => a[0] - b[0])
      .map(([index, cols]) => ({ index, cols }));
  }, [detail]);

  function focusFieldOnCanvas(field: ExtractedFieldItem) {
    setActiveFieldKey(field.field_key);
    setActivePage(field.page_number);
    requestAnimationFrame(() => {
      const boxEl = boxRefs.current[field.field_key];
      if (boxEl) {
        boxEl.scrollIntoView({ behavior: "smooth", block: "center", inline: "center" });
      }
    });
  }

  function focusInputFromCanvas(fieldKey: string) {
    setActiveFieldKey(fieldKey);
    const inputEl = inputRefs.current[fieldKey];
    if (inputEl) {
      inputEl.focus();
      inputEl.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }

  async function handleSaveEdits() {
    if (!detail) return;
    setSaving(true);
    setBanner(null);
    try {
      const edits = detail.fields
        .filter((f) => (draftValues[f.field_key] ?? f.field_value) !== f.field_value)
        .map((f) => ({
          field_key: f.field_key,
          field_value: draftValues[f.field_key] ?? "",
        }));

      if (edits.length === 0) {
        setBanner({ kind: "ok", text: "No field modifications to save." });
        setSaving(false);
        return;
      }

      await apiFetch(`/api/v1/documents/${docId}/fields`, {
        method: "PATCH",
        body: JSON.stringify({ edits, edited_by: editedBy }),
      });
      await loadDetail();
      setBanner({
        kind: "ok",
        text: `Saved ${edits.length} field update(s), logged Audit Trail, and re-ran Decimal Rule Engine.`,
      });
    } catch (err) {
      setBanner({
        kind: "err",
        text: err instanceof Error ? err.message : "Failed to save edits",
      });
    } finally {
      setSaving(false);
    }
  }

  async function handleApprove() {
    setApproving(true);
    setBanner(null);
    try {
      const res = await apiFetch<{
        document: DocumentDetailResponse["document"];
        webhook: { status: string; signature_header: string };
      }>(`/api/v1/documents/${docId}/approve`, {
        method: "POST",
        body: JSON.stringify({
          approved_by: editedBy,
          force: forceApprove,
        }),
      });
      await loadDetail();
      setBanner({
        kind: "ok",
        text: `Document APPROVED. Webhook status=${res.webhook.status} (${res.webhook.signature_header.slice(0, 22)}...)`,
      });
    } catch (err) {
      setBanner({
        kind: "err",
        text: err instanceof Error ? err.message : "Approve failed",
      });
    } finally {
      setApproving(false);
    }
  }

  function boxStyleClass(field: ExtractedFieldItem, active: boolean) {
    const isRuleErr = violatingKeys.has(field.field_key);
    const isLowConf = field.confidence < 0.85 || field.needs_review;
    const base = isRuleErr
      ? "border-rose-500 bg-rose-500/20 text-rose-200"
      : isLowConf
        ? "border-amber-400 bg-amber-400/20 text-amber-100"
        : "border-emerald-400 bg-emerald-400/15 text-emerald-100";
    const activeRing = active
      ? "ring-2 ring-cyan-300 shadow-[0_0_16px_rgba(34,211,238,0.65)] z-20"
      : "hover:ring-1 hover:ring-white/60 z-10";
    return `absolute border-2 rounded-sm transition cursor-pointer ${base} ${activeRing}`;
  }

  if (loading && !detail) {
    return <div className="p-8 text-sm text-slate-400">Loading Split-View Canvas...</div>;
  }

  if (!detail) {
    return (
      <div className="p-8 text-sm text-rose-300">
        Document not found. <Link href="/" className="underline">Back to Queue</Link>
      </div>
    );
  }

  const { document: doc, pages, fields, audit_logs } = detail;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <Link
            href="/"
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-800"
          >
            <ArrowLeft className="h-3.5 w-3.5" /> Queue
          </Link>
          <div>
            <h1 className="text-lg font-bold font-mono text-slate-100">{doc.file_name}</h1>
            <div className="text-xs text-slate-400">
              {doc.doc_type} · Status: <span className="text-cyan-300 font-semibold">{doc.status}</span> ·
              Rules:{" "}
              <span
                className={
                  doc.rule_status === "PASSED" ? "text-emerald-400 font-semibold" : "text-rose-400 font-semibold"
                }
              >
                {doc.rule_status}
              </span>
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <a
            href={`${API_URL}/api/v1/documents/${doc.id}/export`}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-800"
          >
            <Download className="h-3.5 w-3.5" /> Export .xlsx (3 Sheets)
          </a>
          <button
            onClick={handleSaveEdits}
            disabled={saving}
            className="inline-flex items-center gap-1.5 rounded-lg bg-cyan-500 px-3.5 py-1.5 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
          >
            <Save className="h-3.5 w-3.5" /> {saving ? "Saving..." : "Save Edits & Re-check"}
          </button>
          <button
            onClick={handleApprove}
            disabled={approving}
            className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500 px-3.5 py-1.5 text-xs font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-50"
          >
            <Send className="h-3.5 w-3.5" /> {approving ? "Approving..." : "Approve & Webhook"}
          </button>
        </div>
      </div>

      {banner && (
        <div
          className={`rounded-lg border px-4 py-2.5 text-xs ${
            banner.kind === "ok"
              ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-200"
              : "border-rose-500/40 bg-rose-500/10 text-rose-200"
          }`}
        >
          {banner.text}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 lg:h-[calc(100vh-11.5rem)]">
        {/* LEFT COLUMN (6 cols): Document Canvas & Interactive Bounding Box Overlays */}
        <div className="lg:col-span-6 rounded-xl border border-slate-800 bg-slate-900/50 flex flex-col overflow-hidden">
          <div className="border-b border-slate-800 px-4 py-2.5 flex flex-wrap items-center justify-between gap-2 bg-slate-900">
            <div className="flex items-center gap-2 text-xs">
              <span className="font-semibold text-slate-300">Document Canvas</span>
              <span className="inline-flex items-center gap-1 text-[11px] text-emerald-300">
                <span className="h-2 w-2 rounded-full bg-emerald-400" /> Conf &gt;= 0.85
              </span>
              <span className="inline-flex items-center gap-1 text-[11px] text-amber-300">
                <span className="h-2 w-2 rounded-full bg-amber-400" /> &lt; 0.85
              </span>
              <span className="inline-flex items-center gap-1 text-[11px] text-rose-300">
                <span className="h-2 w-2 rounded-full bg-rose-500" /> Rule Error
              </span>
            </div>

            <div className="flex items-center gap-1.5">
              {pages.map((p) => (
                <button
                  key={p.page_number}
                  onClick={() => setActivePage(p.page_number)}
                  className={`rounded px-2 py-1 text-xs ${
                    activePage === p.page_number
                      ? "bg-cyan-500/20 text-cyan-300 border border-cyan-500/40"
                      : "bg-slate-800 text-slate-400"
                  }`}
                >
                  P{p.page_number}
                </button>
              ))}
              <div className="h-4 w-px bg-slate-700 mx-1" />
              <ZoomOut className="h-3.5 w-3.5 text-slate-400" />
              {ZOOM_LEVELS.map((z) => (
                <button
                  key={z}
                  onClick={() => setZoom(z)}
                  className={`rounded px-2 py-1 text-xs font-mono ${
                    zoom === z
                      ? "bg-cyan-500 text-slate-950 font-semibold"
                      : "bg-slate-800 text-slate-300 hover:bg-slate-700"
                  }`}
                >
                  {z}%
                </button>
              ))}
              <ZoomIn className="h-3.5 w-3.5 text-slate-400" />
            </div>
          </div>

          <div className="flex-1 overflow-auto p-4 bg-slate-950/80 space-y-6">
            {pages.map((page) => {
              const pageFields = fields.filter(
                (f) => f.page_number === page.page_number && f.bbox && f.bbox.length === 4
              );
              return (
                <div key={page.id} className="space-y-1.5">
                  <div className="text-[11px] font-mono text-slate-500">
                    Page {page.page_number} ({page.width_px}x{page.height_px}px) ·{" "}
                    {pageFields.length} grounded boxes
                  </div>
                  <div className="overflow-auto rounded-lg border border-slate-800 bg-white/5 p-2">
                    <div
                      className="relative inline-block shadow-lg"
                      style={{ width: `${zoom}%`, minWidth: "320px" }}
                    >
                      <img
                        src={`${API_URL}/api/v1/documents/${doc.id}/pages/${page.page_number}/image`}
                        alt={`Page ${page.page_number}`}
                        className="block w-full h-auto select-none"
                      />
                      {pageFields.map((f) => {
                        const [x1, y1, x2, y2] = f.bbox!;
                        const isActive = activeFieldKey === f.field_key;
                        return (
                          <button
                            key={f.id}
                            type="button"
                            ref={(el) => {
                              boxRefs.current[f.field_key] = el;
                            }}
                            onClick={() => focusInputFromCanvas(f.field_key)}
                            title={`${f.field_key}: ${f.field_value} (conf=${f.confidence})`}
                            className={boxStyleClass(f, isActive)}
                            style={{
                              left: `${x1 * 100}%`,
                              top: `${y1 * 100}%`,
                              width: `${Math.max(1.5, (x2 - x1) * 100)}%`,
                              height: `${Math.max(1.5, (y2 - y1) * 100)}%`,
                            }}
                          />
                        );
                      })}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* RIGHT COLUMN (6 cols): Human-in-the-loop Editor, Rules & Audit Logs */}
        <div className="lg:col-span-6 rounded-xl border border-slate-800 bg-slate-900/50 flex flex-col overflow-hidden">
          <div className="border-b border-slate-800 px-4 py-2.5 flex items-center justify-between bg-slate-900">
            <div className="text-xs font-semibold text-slate-300">
              Extracted Schema &amp; Human-in-the-loop Verification
            </div>
            <input
              type="text"
              value={editedBy}
              onChange={(e) => setEditedBy(e.target.value)}
              placeholder="Reviewer email"
              className="rounded border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs w-44"
            />
          </div>

          <div className="flex-1 overflow-y-auto p-4 space-y-5">
            {doc.rule_issues.length > 0 ? (
              <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-3.5 space-y-2">
                <div className="flex items-center justify-between">
                  <div className="text-xs font-semibold text-rose-200 flex items-center gap-1.5">
                    <AlertTriangle className="h-4 w-4" />
                    Decimal Rule Engine Detected {doc.rule_issues.length} Violation(s)
                  </div>
                  <label className="text-[11px] text-rose-200 flex items-center gap-1.5">
                    <input
                      type="checkbox"
                      checked={forceApprove}
                      onChange={(e) => setForceApprove(e.target.checked)}
                    />
                    Force approve override
                  </label>
                </div>
                {doc.rule_issues.map((iss, idx) => (
                  <div
                    key={`${iss.code}-${idx}`}
                    className="rounded bg-slate-950/70 px-3 py-2 text-xs text-rose-200 border border-rose-500/20"
                  >
                    <span className="font-mono font-semibold text-rose-400">[{iss.code}]</span>{" "}
                    <span className="font-mono text-slate-300">{iss.field_key}</span>: {iss.message}
                  </div>
                ))}
              </div>
            ) : (
              <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3.5 py-2 text-xs text-emerald-200 flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                All Decimal intra-document rules (Line Math, Subtotal, VAT + Total, Tax Format) passed.
              </div>
            )}

            <div className="space-y-2.5">
              <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Header Fields
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {scalarFields.map((f) => {
                  const isRuleErr = violatingKeys.has(f.field_key);
                  const isActive = activeFieldKey === f.field_key;
                  return (
                    <div
                      key={f.id}
                      className={`rounded-lg border p-2.5 transition ${
                        isRuleErr
                          ? "border-rose-500/50 bg-rose-950/20"
                          : isActive
                            ? "border-cyan-400 bg-cyan-950/20"
                            : f.needs_review
                              ? "border-amber-500/40 bg-amber-950/15"
                              : "border-slate-800 bg-slate-950/50"
                      }`}
                    >
                      <div className="flex items-center justify-between text-[11px] mb-1">
                        <span className="font-mono text-slate-300">{f.field_key}</span>
                        <span
                          className={
                            isRuleErr
                              ? "text-rose-400 font-semibold"
                              : f.confidence < 0.85
                                ? "text-amber-300"
                                : "text-emerald-400"
                          }
                        >
                          conf {(f.confidence * 100).toFixed(0)}%
                        </span>
                      </div>
                      <input
                        ref={(el) => {
                          inputRefs.current[f.field_key] = el;
                        }}
                        type="text"
                        value={draftValues[f.field_key] ?? ""}
                        onFocus={() => focusFieldOnCanvas(f)}
                        onChange={(e) =>
                          setDraftValues((prev) => ({
                            ...prev,
                            [f.field_key]: e.target.value,
                          }))
                        }
                        className="w-full rounded border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-sm text-slate-100 focus:border-cyan-400 focus:outline-none"
                      />
                    </div>
                  );
                })}
              </div>
            </div>

            {lineRows.length > 0 && (
              <div className="space-y-2">
                <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Line Items ({lineRows.length})
                </div>
                <div className="rounded-lg border border-slate-800 overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-900 text-slate-400 uppercase">
                      <tr>
                        <th className="px-2.5 py-2">#</th>
                        <th className="px-2.5 py-2">Name</th>
                        <th className="px-2.5 py-2 w-16">Qty</th>
                        <th className="px-2.5 py-2 w-28">Unit Price</th>
                        <th className="px-2.5 py-2 w-28">Amount</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {lineRows.map(({ index, cols }) => (
                        <tr key={index}>
                          <td className="px-2.5 py-2 font-mono text-slate-500">{index}</td>
                          {(["name", "qty", "unit_price", "amount"] as const).map((sub) => {
                            const f = cols[sub];
                            if (!f) return <td key={sub} className="px-2 py-2 text-slate-600">-</td>;
                            const isErr = violatingKeys.has(f.field_key);
                            return (
                              <td key={sub} className="px-1.5 py-1.5">
                                <input
                                  ref={(el) => {
                                    inputRefs.current[f.field_key] = el;
                                  }}
                                  type="text"
                                  value={draftValues[f.field_key] ?? ""}
                                  onFocus={() => focusFieldOnCanvas(f)}
                                  onChange={(e) =>
                                    setDraftValues((prev) => ({
                                      ...prev,
                                      [f.field_key]: e.target.value,
                                    }))
                                  }
                                  className={`w-full rounded border px-2 py-1 text-xs ${
                                    isErr
                                      ? "border-rose-500 bg-rose-950/30 text-rose-200"
                                      : "border-slate-700 bg-slate-950 text-slate-100"
                                  }`}
                                />
                              </td>
                            );
                          })}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            <div className="space-y-2">
              <div className="text-xs font-semibold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
                <History className="h-3.5 w-3.5" /> Audit Logs ({audit_logs.length})
              </div>
              {audit_logs.length === 0 ? (
                <div className="rounded-lg border border-slate-800 bg-slate-950/40 p-3 text-xs text-slate-500">
                  No manual field edits recorded yet.
                </div>
              ) : (
                <div className="space-y-1.5">
                  {audit_logs.map((log) => (
                    <div
                      key={log.id}
                      className="rounded-lg border border-slate-800 bg-slate-950/60 px-3 py-2 text-xs flex flex-wrap items-center justify-between gap-2"
                    >
                      <div>
                        <span className="font-mono text-cyan-300">{log.field_key}</span>:{" "}
                        <span className="line-through text-slate-500">{log.old_value || "(empty)"}</span>{" "}
                        -&gt; <span className="text-emerald-300 font-medium">{log.new_value}</span>
                      </div>
                      <div className="text-[11px] text-slate-500">{log.edited_by}</div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
