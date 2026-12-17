# AI DocFlow SME — Xử lý & Đối soát Chứng từ Thông minh (Project 03 / 03)

> **CV Ecosystem — Chặng 3/3 (Tuần 7–9 Đã Hoàn Thành):** Upload chứng từ PDF/ảnh (`202 Accepted`, SHA-256) lên **MinIO S3**, Worker **PyMuPDF + RapidOCR** trích xuất block `[0.0–1.0]`, **AegisGate (Chặng 1)** sinh **Pydantic JSON Schema** + hợp nhất **Union Bounding Box**, kiểm tra số học tuyệt đối bằng **Python `Decimal` Rule Engine**, đối chiếu chéo **PO vs Hóa đơn**, sửa tay **Human-in-the-loop** trên **Next.js Split-View (`:3004`)**, thực thi **Atomic SQL Quota & PayOS/Stripe Idempotent Webhook (`/billing`)** đồng bộ giới hạn Virtual Key sang Chặng 1, kèm hạ tầng **Terraform (`infra/terraform/`)** & **k3s Kubernetes (`infra/k3s/`)**.

Tài liệu kiến trúc chi tiết xem tại [docs/architecture.md](docs/architecture.md).

---

## Tính năng đã hoàn thiện (Tuần 7–9)

- **Tuần 7 — Ingestion & Grounded Extraction:** Upload (`<= 20MB`), MinIO S3 (`raw-docs/`, `pages/`), Worker `PyMuPDF` (`200 DPI`) + Hybrid OCR (`pymupdf_native` + `RapidOCR` `[0.0..1.0]`), gọi **AegisGate (`:8000`)** theo từng `tenant.aegis_virtual_key`, ánh xạ `source_block_ids -> Union BBox`, định tuyến `NEEDS_REVIEW` (`< 0.85`), 3x retry.
- **Tuần 8 — Deterministic `Decimal` Rule Engine & Split-View UI:**
  - *Intra-document:* `LINE_ITEM_MATH` (dung sai `<= 1 VND` / `<= 0.01 USD`), `SUBTOTAL_MATCH`, `VAT_TOTAL_MATCH`, `TAX_CODE_FORMAT` (`^\d{10}(-\d{3})?$`).
  - *2-Way Matching (`POST /api/v1/reconciliations`):* phát hiện `PRICE_MISMATCH`, `QTY_OVERBILLED`, `UNORDERED_ITEM`, `TAX_ID_MISMATCH`.
  - *Human-in-the-loop, Audit Log, Excel & HMAC Webhook:* `PATCH /api/v1/documents/{id}/fields`, `GET /api/v1/documents/{id}/export` (`.xlsx` 3 sheet), `POST .../approve` (`X-DocFlow-Signature`).
- **Tuần 9 — FinTech Quota, PayOS/Stripe Sandbox Webhook, Terraform & k3s ([billing.py](apps/api/docflow_api/api/v1/billing.py), [quota.py](packages/docflow_core/docflow_core/quota.py)):**
  - **Atomic SQL Quota chống Race Condition:** `UPDATE tenants SET pages_used_this_month = pages_used_this_month + :est WHERE ... RETURNING ...` chặn ngay `402 Payment Required` khi vượt hạn mức tháng (và tự hoàn trả trang khi Worker lỗi vĩnh viễn).
  - **3-Step Idempotent Webhook (`POST /api/v1/billing/webhook`):** Xác thực chữ ký `Stripe-Signature` / `X-PayOS-Signature` (`401` nếu sai) -> kiểm tra `external_event_id` duy nhất trong `payment_events` (`200 OK` nếu lặp lại, không cộng đúp) -> nâng cấp gói (`subscriptions`) và gọi `PATCH /admin/keys/{id}` sang **Chặng 1 AegisGate** nới `rpm_limit` & `daily_budget_usd`.
  - **Billing UI (`/billing`) & Header Quota Meter:** Thanh tiến độ `Đã dùng X / Y trang tháng này` đổi vàng (`>80%`) / đỏ (`100%`) và màn hình test PayOS/Stripe Sandbox + Idempotency Replay.
  - **IaC & Kubernetes:** [infra/k3s](infra/k3s/00-namespace.yaml) (`RollingUpdate` zero-downtime, `non-root securityContext`, `readinessProbe`, `HorizontalPodAutoscaler` `1->4` Worker pods, `Traefik Ingress`) và [infra/terraform](infra/terraform/main.tf) (`local_k3s` & `vps_firewall` khóa cổng DB/Redis/MinIO `5432/6379/9000`).

---

## Khởi chạy nhanh (Chặng 3 — API `:8003` + Web `:3004`)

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
- Web UI: `http://localhost:3004` (`/`, `/billing`, `/reconciliations`) · Swagger API: `http://localhost:8003/docs`
- Kiểm thử: `ruff check packages apps tests samples` · `pytest -v` · `npm run build`

---

## Kịch bản kiểm thử DevOps trên k3s (Zero-Downtime & Self-Healing)

```bash
# 1. Cấp phát namespace, ResourceQuota & NetworkPolicy bằng Terraform (Method B local k3s)
cd infra/terraform && terraform init && terraform apply

# 2. Áp dụng cấu hình Secret (từ file mẫu) & triển khai toàn bộ workload k3s
cp infra/k3s/01-config-secret.yaml.example infra/k3s/01-config-secret.yaml
kubectl apply -f infra/k3s/

# 3. Test Zero-Downtime Rolling Update (terminal 1 loop /health, terminal 2 roll image mới)
while true; do curl -s -o /dev/null -w "%{http_code}\n" http://docflow.local/health; sleep 0.5; done
kubectl set image deployment/docflow-api docflow-api=docflow-api:0.1.0 -n docflow

# 4. Test Self-Healing (xóa nóng 1 pod API và xem ReplicaSet dựng lại pod mới)
kubectl delete pod -n docflow -l app=docflow-api
kubectl get pods -n docflow -w
```
