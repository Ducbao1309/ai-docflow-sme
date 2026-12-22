# AI DocFlow SME — Xử lý & Đối soát Chứng từ Thông minh (Project 03 / 03)

> **CV Ecosystem — Chặng 3/3 (Tuần 7–10 Hoàn Thiện & Live Verified):** SaaS multi-tenant giải quyết bài toán kế toán SME (đối soát hóa đơn GTGT/PO, phát hiện sai lệch tiền/thuế/hàng lạ & rà soát bằng tay có tọa độ khung chữ). Upload PDF/ảnh (`202 Accepted`, SHA-256) lên **MinIO S3**, Worker **PyMuPDF + RapidOCR** trích xuất block chuẩn hóa `[0.0–1.0]`, gọi **AegisGate (Chặng 1)** kèm **`X-Cache-Bypass: true`** sinh **Pydantic JSON Schema** + hợp nhất **Union Bounding Box**, kiểm tra số học tuyệt đối bằng **Python `Decimal` Rule Engine**, sửa tay **Human-in-the-loop** trên **Next.js Split-View (`:3004`)**, bảo vệ bởi **Atomic SQL Quota & PayOS/Stripe Idempotent Webhook (`/billing`)**, triển khai trên **Terraform + k3s Kubernetes**.

Tài liệu kiến trúc chi tiết: [docs/architecture.md](docs/architecture.md) · Báo cáo Benchmark Live cuối cùng: [benchmarks/eval_report_live_final.md](benchmarks/eval_report_live_final.md).

```mermaid
flowchart LR
    U["Next.js Split-View & Billing UI<br/>(:3004)"] --> API["FastAPI Control Plane (:8003)<br/>Atomic SQL Quota + PayOS/Stripe HMAC"]
    API --> S3["MinIO S3<br/>(raw-docs / pages)"]
    API --> DB["PostgreSQL<br/>(tenants, docs, pages, fields, billing)"]
    API --> Q["Redis + ARQ Worker<br/>(3x retry + page refund)"]
    Q --> OCR["PyMuPDF Native + RapidOCR<br/>Normalized bbox [0..1]"]
    OCR --> AG["AegisGate (Chặng 1 :8000)<br/>PII Guardrails + X-Cache-Bypass + Telemetry"]
    AG --> GR["Union BBox Grounding<br/>+ Decimal Rule Engine (2-way PO)"]
    GR --> DB
    API -.->|PATCH /admin/keys| AG
```

---

## Kết quả Benchmark LIVE Tuần 10 (`live_aegis` — 31 file / 35 trang giả lập)

Đánh giá bằng [run_doc_eval.py](benchmarks/run_doc_eval.py) trên bộ dữ liệu 100% giả lập [ground_truth.json](samples/ground_truth.json), gọi trực tiếp qua **AegisGate (`gemini-3.5-flash-lite`)** + **`RapidOCR` ONNX CPU thật** ([results_live_final.json](benchmarks/results_live_final.json) · [eval_report_live_final.md](benchmarks/eval_report_live_final.md)).

### 1. Chỉ số Tổng hợp (Run #3 — Final Live Verified)

| Chỉ số | Kết quả Live thực đo | Chi tiết |
| :--- | :--- | :--- |
| **Field Exact Match (Nhóm 1 — 10 PDF sạch)** | **`100.0%`** | Scalars `60/60` (`100.0%`) · Line Items `64/64` (`100.0%`) *(1–3 trang, VND & USD)* |
| **Reconciliation (Nhóm 3 — 7 cặp PO–Invoice)** | **`100.0%` / `100.0%` / `100.0%`** | Recall / Precision / F1 (`TP 6 / FP 0 / FN 0`) · **Clean FPR `0/2` (`0.0%`)** |
| **Needs-Review (Nhóm 2 — 6 PNG scan khó)** | **`100.0%` ca OCR lỗi** (`3/6` tổng) | `inv_13/14/15` đẩy về `NEEDS_REVIEW`; `inv_08/09/16` đọc đúng `9/9 (100.0%)` → **Silent errors `0/6 (0.0%)`** |
| **Bounding Box Grounding (Nhóm 1)** | **`100.0%`** | `143/143` trường trích xuất có tọa độ `[x1, y1, x2, y2]` hợp lệ `[0..1]` |
| **PII Redaction (Nhóm 4 — Live headers)** | **`100.0%` (`0` FP)** | `8/8` PII thật (`EMAIL`, `PHONE`, `CREDIT_CARD`, `CCCD`, `API_KEY`), Grafana `+8` đúng tuyệt đối |
| **Chi phí & Độ trễ Live (31 docs / 35 trang)** | **`$0.01059420`** (**`$0.00030269`/trang**) | Avg gateway `3546.42 ms` · Wall-clock `4269.42 ms/trang` · Cache poisoning hits: **`0`** |

### 2. So sánh A/B Live: `LLM-only` vs `Hybrid (OCR + Pydantic + Decimal Engine)` (7 cặp)

| Kiến trúc | Recall | Precision | F1 | BBox Grounding | Chi phí | Độ trễ trung bình |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **LLM-only (Live Gemini)** | `100.0%` | **`60.0%`** *(4 hallucinations)* | **`75.0%`** | `NO (0%)` | `$0.00035700` *(7 cặp)* | `2487.0 ms/cặp` |
| **Hybrid (DocFlow + Decimal)** | **`100.0%`** | **`100.0%`** *(0 FP)* | **`100.0%`** | **`YES (100.0% — 143/143)`** | `$0.01059420` *(full 31 docs)* | `3546.42 ms/doc` |

> **Chi tiết 4 lần báo oan của `LLM-only`:** `pair_clean_02` (hóa đơn khớp sạch `8M + 8% VAT = 8.64M` bị phán sai `VAT_TOTAL_MATCH`), `pair_rigged_price` (bị bịa thêm `LINE_ITEM_MATH` & `VAT_TOTAL_MATCH`), `pair_rigged_math` (bị bịa thêm `PRICE_MISMATCH`). Trong khi đó `Decimal Rule Engine` đạt **`0/2` Clean FPR** và **`0` false positive**.

### 3. Nhật ký Debug Production 3 Vòng (Before → After — Số liệu thật)

| Vòng chạy | Báo cáo | PII Redactions | Field Exact | Hybrid F1 | LLM-only Recall / Prec | Vấn đề thật phát hiện & cách sửa |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **Run #1 (Baseline live)** | [eval_report_live.md](benchmarks/eval_report_live.md) | `44` *(nhiều FP)* | `100.0%` | `90.91%` | `83.33%` / `55.56%` | MST VN đầu `03x` trùng `_VN_PHONE_PATTERN` → bị che `<<PHONE_1>>` làm trượt `pair_rigged_tax` |
| **Run #2 (+ MST fix)** | [eval_report_live_after_fix.md](benchmarks/eval_report_live_after_fix.md) | **`8`** *(0 FP!)* | **`39.52%`** | **`0.0%`** | **`100.0%`** / `66.67%` | **Phát hiện L2 Semantic Cache Poisoning:** 17/31 hóa đơn khác nhau chung prompt schema bị `HIT_SEMANTIC` trả nhầm `inv_01`/`inv_06`! |
| **Run #3 (+ `X-Cache-Bypass`)** | [eval_report_live_final.md](benchmarks/eval_report_live_final.md) | **`8`** *(0 FP!)* | **`100.0%`** | **`100.0%`** | `100.0%` / `60.0%` | Gắn `"X-Cache-Bypass": "true"` (file trùng vẫn tốn `$0` nhờ dedup `file_sha256` trong Postgres) → **0 cache poisoning, `100/100/100`** |

*(Ngoài ra có bản tái lập offline không tốn API key tại [eval_report.md](benchmarks/eval_report.md): `100%` Field Exact, `100%` Reconciliation F1, `86.13 ms/trang` digital PDF vs `4261.89 ms/trang` RapidOCR.)*

---

## Kiểm toán Dogfooding, Secret Hygiene & Live k3s Verification

- **Chặng 2 Dogfooding (`02-ai-devsecops-reviewer` quét toàn bộ `03-ai-docflow-sme`):** **`100.0/100`** (`0` findings: `0` CRITICAL / `0` HIGH / `0` MEDIUM / `0` LOW — chế độ `builtin_fallback` trên cả `apps/`, `infra/k3s/`, `infra/terraform/`).
- **Quét lịch sử Git theo regex secret cả 3 repo (`git log --all -p`):** `13` commit / `266` file duy nhất → **`0` file nhạy cảm** và **`0` secret thật lộ** (ở `03-ai-docflow-sme`: `0` file, `0` regex hits).
- **Kiểm thử Live k3s trên Ubuntu WSL2 (Tuần 9):**
  - `8/8` pods `1/1 Running` (`postgres-0`, `redis-0`, `minio-0`, `2x docflow-api`, `2x docflow-web`, `docflow-worker`).
  - **Rolling Update (`0.1.0 -> 0.1.1`):** `successfully rolled out`, `/health` trả `200` liên tục không gián đoạn.
  - **Self-Healing (`kubectl delete pod -l app=docflow-api`):** tự phục hồi cả 2 pod về `1/1 Running` trong **`6s`** (chỉ gián đoạn thoáng qua `502, 502, 502, 504` khi xóa đồng thời cả 2 replica → tự hồi về `200`).
  - **HPA Live Metrics:** `docflow-api-hpa` `cpu: 4%/75%` (`2/5`), `docflow-worker-hpa` `cpu: 1%/70%` (`1/4`).
- **Kiểm thử Live Billing (`/billing`, PayOS Sandbox):** Idempotency Replay trả `Status: already_processed | idempotent=true | plan=pro (2000 pages) | aegis_sync=already_synced`, ledger chỉ ghi duy nhất 1 dòng `PROCESSED`.

---

## Khởi chạy nhanh & Tái lập Benchmark

1. **Backend API (`:8003`):**
   ```powershell
   cd E:\CV\03-ai-docflow-sme
   .\.venv\Scripts\uvicorn.exe docflow_api.main:app --app-dir apps/api --reload --port 8003
   ```
2. **Frontend Split-View & Billing Next.js (`:3004`):**
   ```powershell
   cd E:\CV\03-ai-docflow-sme\apps\web
   npm install
   npm run dev
   ```
3. **Kiểm thử & Benchmark:**
   ```powershell
   ruff check packages apps tests samples benchmarks
   pytest -v
   .\.venv\Scripts\python.exe benchmarks/run_doc_eval.py
   # Live qua AegisGate (:8000):
   .\.venv\Scripts\python.exe benchmarks/run_doc_eval.py --live-aegis --ab-llm-only --out-json benchmarks/results_live_final.json --out-md benchmarks/eval_report_live_final.md
   ```
- Web UI: `http://localhost:3004` (`/`, `/billing`, `/reconciliations`) · Swagger API: `http://localhost:8003/docs`

---

## Part of the AI Engineering & DevOps Ecosystem

| Chặng | Repository | Vai trò | Số liệu thực đo nổi bật |
| --- | --- | --- | --- |
| **01 / 03** | [`ai-gateway-guardrails`](https://github.com/Ducbao1309/ai-gateway-guardrails) | AI Gateway, PII/Injection Guardrails, L1/L2 Cache & Observability | `73.3%` Cache Hit Rate · `-99.8%` HIT latency (`12 ms`) · `~73.7%` cost saved |
| **02 / 03** | [`ai-devsecops-reviewer`](https://github.com/Ducbao1309/ai-devsecops-reviewer) | Multi-tenant PR Security Reviewer & CI Log Analyzer (Dogfooding Chặng 3) | `100%` Recall/Precision/F1 (15 PR tuned) · `-81.9%` cost/PR vs LLM-only |
| **03 / 03** | **[`ai-docflow-sme`](https://github.com/Ducbao1309/ai-docflow-sme)** *(hiện tại)* | Document OCR Grounding, Decimal Rule Engine, Billing & k3s/Terraform | **`100%`** Live Field Exact & Reconciliation F1 · **`$0.0003/page`** · `0/6` silent errors |
