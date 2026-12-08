# Bản vẽ Kỹ thuật — Chặng 3: AI DocFlow SME (Tuần 7)

> **Vị trí trong CV Ecosystem:** Đây là **Dự án 03 / 03 (Chặng 3)** — Nền tảng xử lý & đối soát chứng từ doanh nghiệp SME (Hóa đơn GTGT, PO, Biên bản giao hàng, Hợp đồng) sử dụng **MinIO S3**, **PyMuPDF + RapidOCR**, **AegisGate LLM Proxy (Chặng 1)** và được bảo vệ tự động bởi **AI DevSecOps PR Reviewer (Chặng 2)**.

---

## 1. Kiến trúc Pipeline Tuần 7 (Upload -> RapidOCR -> AegisGate -> BBox Grounding)

```mermaid
flowchart TD
    CLIENT["Client / Next.js UI (:3004)"] -->|"POST /api/v1/documents/upload (<=20MB)"| API["FastAPI Ingestion (:8003)"]
    API -->|"1. Check SHA-256 & Put raw-docs/{tenant}/{id}.pdf"| MINIO[("MinIO S3 (:9000)")]
    API -->|"2. Write UPLOADED + 202 Accepted"| DB[("PostgreSQL (:5435) / SQLite")]
    API -->|"3. Enqueue doc_id"| REDIS["Redis + ARQ (:6381)"]
    REDIS --> WORKER["DocFlow Worker (3x Retry)"]

    subgraph PIPELINE["2-Stage Hybrid OCR & Grounded Extraction"]
        direction TB
        P1["4. PyMuPDF render PDF -> PNG 200 DPI"] --> P2["5. Put pages/{id}/page_i.png -> MinIO"]
        P2 --> P3["6. RapidOCR (ONNX CPU) -> [b1, b2...] bbox [0.0..1.0]"]
        P3 -->|"7. Bearer tenant.aegis_virtual_key"| AG["Chặng 1: AegisGate (:8000/v1)"]
        AG -->|"8. Strict JSON + source_block_ids"| P4["9. Union BBox Grounding & Confidence Routing"]
    end

    WORKER --> P1
    P4 -->|"confidence >= 0.85 -> EXTRACTED / < 0.85 -> NEEDS_REVIEW"| DB
```

---

## 2. Database Schema (4 Bảng Cốt Lõi)

```mermaid
erDiagram
    TENANTS ||--o{ DOCUMENTS : owns
    DOCUMENTS ||--o{ DOCUMENT_PAGES : renders
    DOCUMENTS ||--o{ EXTRACTED_FIELDS : grounds

    TENANTS {
        string id PK
        string name
        string slug UK
        string aegis_virtual_key
        string plan
        datetime created_at
    }
    DOCUMENTS {
        string id PK
        string tenant_id FK
        string doc_type
        string file_name
        string file_sha256
        string storage_key
        int page_count
        string status
        int retry_count
        float ai_cost_usd
    }
    DOCUMENT_PAGES {
        string id PK
        string document_id FK
        int page_number
        string image_storage_key
        int width_px
        int height_px
        jsonb raw_ocr_blocks
    }
    EXTRACTED_FIELDS {
        string id PK
        string document_id FK
        int page_number
        string field_key
        text field_value
        json source_block_ids
        float confidence
        json bbox
        boolean needs_review
    }
```

---

## 3. Lộ trình tiếp theo (Tuần 8–10)

- **Tuần 8:** Cross-check Rule Engine (`Invoice ↔ PO ↔ Delivery Note` + check cộng dồn VAT/duy nhất số hóa đơn) & Giao diện **Next.js Split-View (`:3004`)** vẽ khung Highlight BBox tương tác + Human-in-the-loop edit + Export Excel.
- **Tuần 9–10:** SaaS Billing / Credit Quota (PayOS/Stripe sandbox), manifest Kubernetes (`k3s/`) + Terraform, và Benchmark đánh giá trên 20–30 chứng từ thực tế.
