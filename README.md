# AI DocFlow SME — Xử lý & Đối soát Chứng từ Thông minh (Project 03 / 03)

> **CV Ecosystem — Chặng 3/3 (Tuần 7–8 Đã Hoàn Thành):** Upload chứng từ PDF/ảnh (`202 Accepted`, SHA-256) lên **MinIO S3**, Worker **PyMuPDF + RapidOCR** trích xuất block `[0.0–1.0]`, **AegisGate (Chặng 1)** sinh **Pydantic JSON Schema** + hợp nhất **Union Bounding Box**, kiểm tra số học tuyệt đối bằng **Python `Decimal` Rule Engine**, đối chiếu chéo **PO vs Hóa đơn**, sửa tay **Human-in-the-loop** trên giao diện **Next.js Split-View (`:3004`)**, ghi **Audit Log**, xuất **Excel `.xlsx` (3 sheets)** và bắn Webhook ký **HMAC-SHA256 (`X-DocFlow-Signature`)**.

Tài liệu kiến trúc chi tiết xem tại [docs/architecture.md](docs/architecture.md).

---

## Tính năng đã hoàn thiện (Tuần 7–8)

- **Tuần 7 — Ingestion & Grounded Extraction:** Upload (`<= 20MB`), MinIO S3 (`raw-docs/`, `pages/`), Worker `PyMuPDF` (`200 DPI`) + `RapidOCR` `[0.0..1.0]`, gọi **AegisGate (`:8000`)** theo từng `tenant.aegis_virtual_key`, ánh xạ `source_block_ids -> Union BBox`, định tuyến `NEEDS_REVIEW` (`< 0.85`), 3x retry.
- **Tuần 8 — Deterministic Decimal Rule Engine ([invoice_rules.py](apps/api/docflow_api/services/rules/invoice_rules.py), [matching_rules.py](apps/api/docflow_api/services/rules/matching_rules.py)):**
  - *Intra-document:* `LINE_ITEM_MATH` (dung sai `<= 1 VND` hoặc `<= 0.01 USD`), `SUBTOTAL_MATCH`, `VAT_TOTAL_MATCH`, `TAX_CODE_FORMAT` (`^\d{10}(-\d{3})?$`).
  - *2-Way Matching (`POST /api/v1/reconciliations`):* Chuẩn hóa bỏ dấu tiếng Việt + token similarity khớp từng dòng PO vs Hóa đơn và phát hiện `PRICE_MISMATCH`, `QTY_OVERBILLED`, `UNORDERED_ITEM`, `TAX_ID_MISMATCH`.
- **Tuần 8 — Next.js Split-View Canvas & PO Reconciliation UI ([apps/web](apps/web), `:3004`):**
  - Màn hình `/documents/[id]`: Chia 2 cột cuộn độc lập — bên trái hiển thị ảnh chứng từ + Zoom (`75%/100%/150%`) + khung BBox 3 màu (**Xanh** `>= 0.85`, **Cam** `< 0.85`, **Đỏ** lỗi Rule Engine); click vào ô bên phải tự cuộn đúng trang & sáng khung BBox bên trái.
  - Màn hình `/reconciliations/[id]`: Bảng so sánh song song PO vs Hóa đơn kèm nút **Approve with Exception** / **Reject**.
- **Audit Log, Excel & HMAC Webhook ([exporter.py](apps/api/docflow_api/services/exporter.py)):**
  - `PATCH /api/v1/documents/{id}/fields` lưu vết bảng `audit_logs` và chạy lại Rule Engine.
  - `GET /api/v1/documents/{id}/export` xuất file `.xlsx` 3 sheet (`Summary`, `Line_Items`, `Discrepancies`); `POST .../approve` ký `HMAC-SHA256` ở header `X-DocFlow-Signature`.

---

## Khởi chạy nhanh (Chặng 3 — API `:8003` + Web `:3004`)

1. **Backend API (`:8003`):**
   ```powershell
   cd E:\CV\03-ai-docflow-sme
   .\.venv\Scripts\uvicorn.exe docflow_api.main:app --app-dir apps/api --reload --port 8003
   ```
2. **Frontend Split-View Next.js (`:3004`):**
   ```powershell
   cd E:\CV\03-ai-docflow-sme\apps\web
   npm install
   npm run dev
   ```
- Split-View UI: `http://localhost:3004` · Swagger API: `http://localhost:8003/docs`
- Kiểm thử: `ruff check packages apps tests samples` · `pytest -v` · `npm run build`
