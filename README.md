# AI DocFlow SME — Xử lý & Đối soát Chứng từ Thông minh (Project 03 / 03)

> **CV Ecosystem — Chặng 3/3 (Tuần 7 Đã Hoàn Thành Lõi Pipeline):** Upload chứng từ PDF/ảnh bất đồng bộ (`202 Accepted`, chống trùng SHA-256) lên **MinIO S3**, Worker **Redis + ARQ** chạy **PyMuPDF + RapidOCR** trích xuất text kèm tọa độ chuẩn hóa `[0.0–1.0]`, gọi **AegisGate (Chặng 1)** theo từng `tenant.aegis_virtual_key` để sinh **Pydantic JSON Schema** kèm `source_block_ids`, hợp nhất **Union Bounding Box** chính xác 100%, và tự động định tuyến `NEEDS_REVIEW` khi thiếu tự tin.

Tài liệu kiến trúc & schema 4 bảng xem tại [docs/architecture.md](docs/architecture.md).

---

## Tính năng đã hoàn thiện (Tuần 7)

- **Monorepo tách lớp ([packages/docflow_core](packages/docflow_core), [apps/api](apps/api), [apps/worker](apps/worker)):** Dùng chung mô hình PostgreSQL/SQLite 4 bảng (`tenants`, `documents`, `document_pages`, `extracted_fields`) và adapter Object Storage **MinIO S3** (tự động fallback ra đĩa cục bộ khi phát triển local).
- **Upload `202 Accepted` & SHA-256 Deduplication:** `POST /api/v1/documents/upload` kiểm tra định dạng `.pdf/.png/.jpg`, giới hạn `<= 20MB`, chống tải trùng cùng nội dung trong cùng tenant, lưu `raw-docs/{tenant_id}/{doc_id}.ext` và đẩy `doc_id` vào Redis Queue.
- **Worker Tách trang + Hybrid OCR ([pdf_renderer.py](apps/worker/docflow_worker/pipeline/pdf_renderer.py), [ocr_engine.py](apps/worker/docflow_worker/pipeline/ocr_engine.py)):** PyMuPDF chuyển PDF thành ảnh PNG `200 DPI` lưu lên `pages/{doc_id}/page_{i}.png`, **RapidOCR (ONNX CPU)** gắn nhãn `b1, b2...` kèm tọa độ chuẩn hóa `[0.0..1.0]`.
- **AegisGate Extraction & Union BBox Grounding ([aegis_extractor.py](apps/worker/docflow_worker/pipeline/aegis_extractor.py), [grounding.py](apps/worker/docflow_worker/pipeline/grounding.py)):** LLM chỉ chọn `{"value", "source_block_ids", "confidence"}` theo schema chuẩn cho `invoice`, `purchase_order`, `delivery_note`, `contract`; Worker tự ánh xạ ngược `source_block_ids` thành `bbox` bao ngoài.
- **Confidence Routing & 3x Exponential Retry ([processor.py](apps/worker/docflow_worker/pipeline/processor.py)):** Tự retry tối đa **3 lần** khi MinIO/AegisGate nghẽn trước khi chuyển `FAILED`; gắn `NEEDS_REVIEW` nếu bất kỳ trường trọng yếu nào có `confidence < 0.85` hoặc rỗng `source_block_ids`.

---

## Khởi chạy nhanh (Chặng 3 Local Dev — API `:8003`)

```powershell
# Tạo Virtual Environment Python 3.12 & cài đặt
cd E:\CV\03-ai-docflow-sme
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ./packages/docflow_core -e "./apps/api[dev]" -e ./apps/worker

# Chạy lint & unit test
ruff check packages apps tests samples
pytest -v

# Sinh 12 chứng từ mẫu & chạy FastAPI trên cổng 8003
python samples/generate_samples.py
uvicorn docflow_api.main:app --app-dir apps/api --reload --port 8003
```

- Swagger API Docs: `http://localhost:8003/docs`
- Docker Compose (PostgreSQL `:5435`, Redis `:6381`, MinIO `:9000/:9001`, API `:8003`, Worker): `docker compose up --build -d`
