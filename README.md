# AI DocFlow SME — Xử lý & Đối soát Chứng từ Thông minh (Project 03 / 03)

> **Hệ sinh thái AI Engineering & DevOps (Chặng 3/3)** · **Bilingual README (Tiếng Việt / English)**
>
> **VI:** Nền tảng SaaS giúp **kế toán doanh nghiệp SME** tự động đọc hóa đơn GTGT & Đơn đặt hàng (PO), **tô khung highlight đúng vị trí chữ trên PDF/ảnh (`bbox` `[0..1]`)**, **tự bắt lỗi cộng sai tiền/thuế hoặc giao thừa/lệch đơn giá/mã số thuế/hàng lạ bằng toán học chính xác (`Decimal`)**, hỗ trợ **sửa tay (Human-in-the-loop)**, **xuất Excel 3 sheet**, **quản lý hạn mức trang & thanh toán PayOS/Stripe chống cộng đúp**, và **triển khai trên Kubernetes (`k3s`) + Terraform**.
>
> **EN:** Multi-tenant SaaS for SME accounting teams: ingests invoices/POs (`202 Accepted`, SHA-256 dedup), extracts normalized `[0..1]` OCR blocks (**PyMuPDF + RapidOCR**), runs **AegisGate (Project 01)** with **`X-Cache-Bypass: true`** to emit grounded Pydantic JSON schemas + **Union Bounding Boxes**, validates exact arithmetic with a **Python `Decimal` Rule Engine** (2-way PO vs Invoice matching), supports **Next.js Split-View human review**, enforces **atomic SQL page quotas + idempotent PayOS/Stripe webhooks**, and ships with **Terraform + k3s manifests**.

Architecture: [docs/architecture.md](docs/architecture.md) · Free Deploy Guide (`Render Free` + `Vercel`): [docs/DEPLOY_FREE.md](docs/DEPLOY_FREE.md) · Live Benchmark Report: [benchmarks/eval_report_live_final.md](benchmarks/eval_report_live_final.md)

---

## Live Demo (100% Free Tier — `$0` Safe Demo Mode)

> Deploy guide sẵn có tại [docs/DEPLOY_FREE.md](docs/DEPLOY_FREE.md) (**Render Free** [`render.yaml`](render.yaml) + [`Dockerfile.render`](Dockerfile.render) cho Backend + **Vercel** `apps/web` cho Frontend).
> - **Frontend (`Vercel`):** *`<https://ai-docflow-sme.vercel.app>` — cập nhật sau khi bạn import Vercel*
> - **Backend Health (`Render Free`):** *`<https://ai-docflow-sme-api.onrender.com/health>` — cập nhật sau khi tạo Blueprint*
> - *Lưu ý bản Demo miễn phí:* chạy chế độ **deterministic `$0` API** (không đốt quota Gemini), PDF điện tử chạy chính xác 100% với khung `bbox` thật; Render Free ngủ sau 15 phút (lần mở đầu chờ ~30–60s).

---

## 1. Dự án này dùng để làm gì? / What Problem Does It Solve?

| Vấn đề thực tế của SME (Problem) | Cách AI DocFlow giải quyết (Solution) |
| --- | --- |
| Kế toán mất hàng giờ gõ tay hóa đơn vào Excel và dễ bỏ sót chênh lệch đơn giá/số lượng. | Upload PDF/ảnh → tự tách **số hóa đơn, ngày, MST, tiền hàng, VAT, tổng tiền, từng dòng sản phẩm** và xuất `.xlsx` 3 sheet. |
| Dùng LLM thuần tự nhẩm tiền hay **bị bịa/báo oan** và **không chỉ được chữ nằm ở đâu trên ảnh**. | **Hybrid Grounding 2 bước:** OCR lấy tọa độ thật trước → LLM chỉ chọn mã block (`b1`, `b2`…) → Backend hợp nhất `bbox` & chạy **Python `Decimal` Rule Engine** (sai số = `0`). |
| Ảnh chụp mờ/chói sáng nếu auto-duyệt sẽ gây sai sổ sách. | Tự động gắn **`NEEDS_REVIEW`** khi confidence `< 0.85` hoặc thiếu tọa độ để kế toán vào **Split-View** kiểm tra sửa tay (có Audit Log). |
| Khách Free bấm upload 5 file song song khi chỉ còn 1 trang quota, hoặc webhook thanh toán bị gửi lại. | **Atomic SQL Quota** (`HTTP 402` chống race condition, tự hoàn trang nếu worker lỗi) + **3-step HMAC + Savepoint Idempotent Webhook** (`PayOS`/`Stripe`) đồng bộ hạn mức sang AegisGate. |

**Ví dụ sử dụng trực quan / Real-world Walkthrough:**
1. Upload `samples/po_02_office_furniture.pdf` (PO đặt *Ergonomic Mesh Chair*) và `samples/inv_03_multi_items.pdf` (Hóa đơn tính thêm *Dual Monitor Arm*).
2. Mở **Split-View (`/documents/[id]`)** → bấm vào từng trường số tiền/MST bên phải để thấy khung highlight sáng đúng vị trí trên PDF bên trái.
3. Mở **PO vs Invoice Match (`/reconciliations`)** → hệ thống tự gắn **`DISCREPANCY`** — **`[UNORDERED_ITEM] Dual Monitor Arm`** trong khi *Ergonomic Mesh Chair* khớp `100%`!
4. Mở **Quota & Billing (`/billing`)** → test thanh toán **PayOS Sandbox** rồi bấm **Replay Same Event** → trả `already_processed | idempotent=true`, sổ giao dịch chỉ ghi đúng 1 dòng.

---

## 2. Kiến trúc hệ thống / System Architecture

```mermaid
flowchart LR
    U["Next.js Split-View & Billing UI<br/>(:3004 / Vercel)"] --> API["FastAPI Control Plane (:8003 / Render)<br/>Atomic SQL Quota + PayOS/Stripe HMAC"]
    API --> S3["MinIO S3<br/>(or local fallback)"]
    API --> DB["PostgreSQL<br/>(tenants, docs, pages, fields, billing)"]
    API --> Q["Redis + ARQ Worker<br/>(or asyncio inline · 3x retry)"]
    Q --> OCR["PyMuPDF Native + RapidOCR<br/>Normalized bbox [0..1]"]
    OCR --> AG["AegisGate (Project 01 :8000)<br/>PII Guardrails + X-Cache-Bypass"]
    AG --> GR["Union BBox Grounding<br/>+ Decimal Rule Engine (2-way PO)"]
    GR --> DB
    API -.->|PATCH /admin/keys| AG
```

---

## 3. Kết quả Benchmark LIVE (`live_aegis` — 31 file / 35 trang giả lập)

Chạy bằng [run_doc_eval.py](benchmarks/run_doc_eval.py) trên bộ dữ liệu 100% giả lập [ground_truth.json](samples/ground_truth.json) (`10` PDF sạch 1–3 trang/VND & USD, `6` ảnh PNG mờ/chói/nghiêng, `7` cặp PO–Invoice gồm `2` khớp sạch + `5` gài lỗi, `4` file PII giả lập) qua **AegisGate (`gemini-3.5-flash-lite`) + `RapidOCR` ONNX CPU thật**:

### A. Chỉ số Tổng hợp (Run #3 — Final Live Verified, [eval_report_live_final.md](benchmarks/eval_report_live_final.md))

| Chỉ số / Metric | Kết quả Live thực đo | Chi tiết / Detail |
| :--- | :--- | :--- |
| **Field Exact Match (Nhóm 1 — 10 PDF)** | **`100.0%`** | Scalars `60/60` · Line Items `64/64` *(1–3 trang, VND & USD)* |
| **Reconciliation (Nhóm 3 — 7 cặp)** | **`100.0%` / `100.0%` / `100.0%`** | Recall / Precision / F1 (`TP 6 / FP 0 / FN 0`) · **Clean FPR `0/2` (`0.0%`)** |
| **Needs-Review (Nhóm 2 — 6 PNG khó)** | **`100.0%` ca OCR lỗi** (`3/6` tổng) | `inv_13/14/15` về `NEEDS_REVIEW`; `inv_08/09/16` đọc đúng `9/9 (100%)` → **Silent errors `0/6`** |
| **Bounding Box Grounding (Nhóm 1)** | **`100.0%`** | `143/143` trường có tọa độ `[x1, y1, x2, y2]` hợp lệ `[0..1]` |
| **PII Redaction (Nhóm 4 — Live headers)** | **`100.0%` (`0` FP)** | `8/8` PII thật (`EMAIL`, `PHONE`, `CREDIT_CARD`, `CCCD`, `API_KEY`), Grafana `+8` chính xác |
| **Chi phí & Độ trễ Live (31 docs)** | **`$0.01059420`** (**`$0.00030269`/trang**) | Avg gateway `3546.42 ms` · Wall-clock `4269.42 ms/trang` · Cache poisoning hits: **`0`** |

### B. So sánh A/B Live: `LLM-only` vs `Hybrid (OCR + Pydantic + Decimal)`

| Kiến trúc | Recall | Precision | F1 | BBox Grounding | Chi phí | Độ trễ trung bình |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **LLM-only (Live Gemini)** | `100.0%` | **`60.0%`** *(4 hallucinations)* | **`75.0%`** | `NO (0%)` | `$0.00035700` *(7 cặp)* | `2487.0 ms/cặp` |
| **Hybrid (DocFlow + Decimal)** | **`100.0%`** | **`100.0%`** *(0 FP)* | **`100.0%`** | **`YES (100.0% — 143/143)`** | `$0.01059420` *(full 31 docs)* | `3546.42 ms/doc` |

> **4 lần báo oan thật của `LLM-only`:** `pair_clean_02` (hóa đơn khớp sạch `8M + 8% VAT = 8.64M` bị phán sai `VAT_TOTAL_MATCH`), `pair_rigged_price` (bị bịa thêm `LINE_ITEM_MATH` & `VAT_TOTAL_MATCH`), `pair_rigged_math` (bị bịa thêm `PRICE_MISMATCH`).

### C. Nhật ký Debug Production 3 Vòng (Before → After — Thực tế!)

| Vòng chạy | Báo cáo | PII Redactions | Field Exact | Hybrid F1 | LLM-only R / P | Phát hiện thật & cách xử lý |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **Run #1 (Baseline)** | [eval_report_live.md](benchmarks/eval_report_live.md) | `44` *(FP MST)* | `100.0%` | `90.91%` | `83.33%` / `55.56%` | MST VN đầu `03x` trùng `_VN_PHONE_PATTERN` → bị che `<<PHONE_1>>`, trượt `pair_rigged_tax` |
| **Run #2 (+ MST fix)** | [eval_report_live_after_fix.md](benchmarks/eval_report_live_after_fix.md) | **`8`** *(0 FP)* | **`39.52%`** | **`0.0%`** | **`100.0%`** / `66.67%` | **L2 Semantic Cache Poisoning:** 17/31 hóa đơn chung prompt schema dính `HIT_SEMANTIC` trả nhầm `inv_01`/`inv_06`! |
| **Run #3 (+ `X-Cache-Bypass`)** | [eval_report_live_final.md](benchmarks/eval_report_live_final.md) | **`8`** *(0 FP)* | **`100.0%`** | **`100.0%`** | `100.0%` / `60.0%` | Gắn `"X-Cache-Bypass": "true"` (file trùng vẫn tốn `$0` nhờ `file_sha256` dedup) → **`0` cache poisoning, `100/100/100`** |

*(Bản tái lập offline không cần API key tại [eval_report.md](benchmarks/eval_report.md): `100%` Field Exact, `100%` F1, PDF điện tử **`86.13 ms/trang`** vs `RapidOCR` **`4261.89 ms/trang`**.)*

---

## 4. Kiểm toán Bảo mật, Secret Hygiene & Kiểm thử k3s (DevOps)

- **Chặng 2 Dogfooding (`02-ai-devsecops-reviewer` quét `03-ai-docflow-sme`):** **`100.0/100`** (`0` findings trên `apps/`, `infra/k3s/`, `infra/terraform/` — chế độ `builtin_fallback`).
- **Quét regex secret toàn bộ `git log --all -p` cả 3 repo:** `13` commit / `266` file duy nhất → **`0` file nhạy cảm** & **`0` secret thật lộ** (`03-ai-docflow-sme`: `0` hits).
- **Live k3s trên Ubuntu WSL2:** `8/8` pods `1/1 Running` (`postgres-0`, `redis-0`, `minio-0`, `2x api`, `2x web`, `worker`) · **Rolling Update (`0.1.0 -> 0.1.1`)** trả `200` liên tục · **Self-Healing** phục hồi 2 pod API bị xóa về `1/1 Running` trong **`6s`** · **HPA** đo CPU live (`api 4%/75%`, `worker 1%/70%`).

---

## 5. Khởi chạy nhanh / Quick Start

```powershell
# 1. Backend API (:8003) — tự fallback SQLite + local storage + inline worker khi không bật Docker
cd E:\CV\03-ai-docflow-sme
.\.venv\Scripts\uvicorn.exe docflow_api.main:app --app-dir apps/api --reload --port 8003

# 2. Frontend Split-View & Billing Next.js (:3004)
cd E:\CV\03-ai-docflow-sme\apps\web
npm install
npm run dev

# 3. Kiểm thử & Tái lập Benchmark
ruff check packages apps tests samples benchmarks
pytest -v
.\.venv\Scripts\python.exe benchmarks/run_doc_eval.py
```
- Web UI: `http://localhost:3004` (`/`, `/reconciliations`, `/billing`) · Swagger API: `http://localhost:8003/docs`
- Triển khai public miễn phí lên **Render Free + Vercel**: xem [docs/DEPLOY_FREE.md](docs/DEPLOY_FREE.md).

---

## Part of the AI Engineering & DevOps Ecosystem

| Chặng | Repository | Công dụng ngắn gọn / Role | Số liệu thực đo nổi bật / Verified Highlights |
| --- | --- | --- | --- |
| **01 / 03** | [`ai-gateway-guardrails`](https://github.com/Ducbao1309/ai-gateway-guardrails) | Cổng kiểm soát AI, che PII, chặn Injection, cache & Grafana | **`73.3%`** Cache Hit Rate · **`-99.8%`** HIT latency (`12 ms`) · **`~73.7%`** cost saved |
| **02 / 03** | [`ai-devsecops-reviewer`](https://github.com/Ducbao1309/ai-devsecops-reviewer) | Bot tự động quét bảo mật PR & phân tích CI log lỗi | **`100%`** Recall/Precision/F1 (15 PR tuned) · **`-81.9%`** cost/PR vs LLM-only |
| **03 / 03** | **[`ai-docflow-sme`](https://github.com/Ducbao1309/ai-docflow-sme)** *(hiện tại)* | Đọc & đối soát hóa đơn/PO có khung highlight `bbox`, Billing & k3s | **`100%`** Live Field Exact & Reconciliation F1 · **`$0.0003/page`** · `0/6` silent errors |
