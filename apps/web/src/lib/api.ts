export const API_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8003";

export interface RuleIssue {
  code: string;
  severity: string;
  field_key: string;
  expected?: string;
  actual?: string;
  difference?: string;
  message: string;
}

export interface DocumentItem {
  id: string;
  tenant_id: string;
  tenant_slug: string;
  doc_type: string;
  file_name: string;
  file_sha256: string;
  page_count: number;
  status: string;
  retry_count: number;
  ai_provider: string | null;
  ai_cost_usd: number;
  rule_status: string;
  rule_issues: RuleIssue[];
  webhook_status: string;
  error_message: string | null;
  created_at: string;
  completed_at: string | null;
}

export interface OcrBlock {
  id: string;
  text: string;
  bbox: [number, number, number, number];
  conf: number;
}

export interface DocumentPageItem {
  id: string;
  page_number: number;
  image_storage_key: string;
  width_px: number;
  height_px: number;
  raw_ocr_blocks: OcrBlock[];
}

export interface ExtractedFieldItem {
  id: string;
  page_number: number;
  field_key: string;
  field_value: string;
  source_block_ids: string[];
  confidence: number;
  bbox: [number, number, number, number] | null;
  needs_review: boolean;
  is_line_item: boolean;
}

export interface AuditLogItem {
  id: string;
  field_key: string;
  old_value: string;
  new_value: string;
  edited_by: string;
  edited_at: string;
}

export interface DocumentDetailResponse {
  document: DocumentItem;
  pages: DocumentPageItem[];
  fields: ExtractedFieldItem[];
  audit_logs: AuditLogItem[];
}

export interface LineComparisonItem {
  invoice_index: number;
  po_index: number | null;
  item_name_invoice: string;
  item_name_po: string | null;
  similarity: number;
  po_qty: string | null;
  invoice_qty: string;
  po_unit_price: string | null;
  invoice_unit_price: string;
  po_amount: string | null;
  invoice_amount: string;
  issues: string[];
}

export interface ReconciliationDiscrepancy {
  code: string;
  severity: string;
  field_key: string;
  po_value: string;
  invoice_value: string;
  message: string;
}

export interface ReconciliationItem {
  id: string;
  tenant_id: string;
  po_document_id: string;
  invoice_document_id: string;
  po_file_name: string | null;
  invoice_file_name: string | null;
  status: string;
  po_total: string;
  invoice_total: string;
  variance_amount: string;
  line_comparisons: LineComparisonItem[];
  discrepancies: ReconciliationDiscrepancy[];
  decision_note: string | null;
  decided_by: string | null;
  decided_at: string | null;
  created_at: string;
}

export interface BillingPlan {
  code: string;
  name: string;
  monthly_page_quota: number;
  price_vnd: number;
  price_usd: number;
  aegis_rpm_limit: number;
  aegis_daily_budget_usd: number;
}

export interface PaymentEventItem {
  id: string;
  tenant_id: string;
  provider: string;
  external_event_id: string;
  target_plan: string;
  amount: number;
  currency: string;
  status: string;
  processed_at: string;
}

export interface BillingStatusResponse {
  tenant: {
    id: string;
    slug: string;
    name: string;
    plan: string;
    pages_used_this_month: number;
    monthly_page_quota: number;
    usage_pct: number;
    aegis_key_id: string;
  };
  subscription: {
    plan: string;
    monthly_page_quota: number;
    status: string;
    current_period_end: string;
  };
  plans: BillingPlan[];
  payment_events: PaymentEventItem[];
}

export interface CheckoutResponse {
  checkout_id: string;
  provider: string;
  tenant_id: string;
  tenant_slug: string;
  target_plan: string;
  amount: number;
  currency: string;
  checkout_url: string;
  sandbox_webhook_raw_body?: string;
  sandbox_signature_header?: string;
  sandbox_signature_value?: string;
}

export function getSavedTenantSlug(): string {
  if (typeof window === "undefined") return "saigon-sme";
  return window.localStorage.getItem("docflow_tenant_slug") || "saigon-sme";
}

export function setSavedTenantSlug(slug: string): void {
  if (typeof window === "undefined") return;
  const clean = slug.trim().toLowerCase() || "saigon-sme";
  window.localStorage.setItem("docflow_tenant_slug", clean);
  window.dispatchEvent(new Event("docflow-billing-updated"));
}

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const isFormData = typeof FormData !== "undefined" && init?.body instanceof FormData;
  const res = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: {
      ...(isFormData ? {} : { "Content-Type": "application/json" }),
      ...(init?.headers || {}),
    },
    cache: "no-store",
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`HTTP ${res.status}: ${text}`);
  }
  return res.json() as Promise<T>;
}
