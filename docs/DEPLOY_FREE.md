# Hướng dẫn Deploy Miễn phí 100% (`Render Free` + `Vercel`) — Demo Mode `$0`

> **EN:** Zero-cost public demo deployment for **AI DocFlow SME (`03-ai-docflow-sme`)**. Runs in safe deterministic **Demo Mode** (`AEGISGATE_API_KEY=""`, `$0` LLM API cost, no Redis required, lightweight `Dockerfile.render` without `rapidocr-onnxruntime` to fit Render's 512 MB RAM tier).

## Lưu ý thực tế (Good to know)
- **Render Free** ngủ sau 15 phút không truy cập → lần mở đầu tiên chờ ~30–60 giây.
- **SQLite & file upload** trên Render Free là tạm thời (reset khi service sleep/redeploy). Nếu muốn lưu dữ liệu bền vững miễn phí, đổi `DATABASE_URL` sang **Neon Postgres** (`postgresql+asyncpg://...`).
- **PDF điện tử** (có text layer — gồm toàn bộ 10 hóa đơn Nhóm 1, 7 PO, 4 hóa đơn lỗi & 4 file PII trong `samples/`) hoạt động **100% chính xác** với tọa độ `bbox` thật `[0..1]`. Ảnh PNG mờ/không có text layer sẽ tự đẩy về `NEEDS_REVIEW` an toàn thay vì crash RAM.

---

## Bước 1 — Push code mới nhất lên GitHub
```powershell
git -C E:\CV\03-ai-docflow-sme push origin main
```

## Bước 2 — Deploy Backend lên Render (`*.onrender.com`)
1. Đăng nhập **https://render.com** bằng GitHub.
2. Bấm **New + → Blueprint** (hoặc **Web Service** nếu chọn thủ công):
   - Chọn repo **`Ducbao1309/ai-docflow-sme`** (branch `main`).
   - Render tự đọc file [`render.yaml`](../render.yaml) và build bằng [`Dockerfile.render`](../Dockerfile.render) (`plan: free`, `healthCheckPath: /health`).
3. Bấm **Apply / Deploy** và chờ ~3–5 phút.
4. Sao chép URL Backend được cấp, ví dụ:
   `https://ai-docflow-sme-api.onrender.com`
5. Kiểm tra mở `https://ai-docflow-sme-api.onrender.com/health` thấy `{"status":"ok","service":"ai-docflow-api","env":"production"}` là xong Backend!

*(Mẹo: nếu dùng Blueprint lần đầu mà Render hỏi `CORS_ORIGIN_REGEX`, cứ để mặc định `^https://.*\.vercel\.app$`.)*

## Bước 3 — Deploy Frontend Next.js lên Vercel (`*.vercel.app`)
1. Đăng nhập **https://vercel.com** bằng GitHub.
2. Bấm **Add New… → Project** → Import **`Ducbao1309/ai-docflow-sme`**.
3. **Quan trọng:**
   - **Root Directory:** chọn **`apps/web`** (bấm *Edit*).
   - **Framework Preset:** Next.js (Vercel tự nhận).
   - **Environment Variables:** thêm 1 biến duy nhất:
     - Name: `NEXT_PUBLIC_API_URL`
     - Value: `https://ai-docflow-sme-api.onrender.com` *(đúng URL Bước 2, **không** có dấu `/` cuối!)*
4. Bấm **Deploy** và chờ ~2 phút.
5. Nhận link public HTTPS dạng `https://ai-docflow-sme.vercel.app`!

## Bước 4 — Test trực tiếp trên tên miền vừa tạo
- Mở `https://<ten-cua-ban>.vercel.app` → Upload thử `samples/inv_01_saigon_tech.pdf` & `samples/po_01_server_parts.pdf` (trên máy bạn).
- Mở **Split-View** kiểm tra khung highlight `bbox` khớp chữ.
- Mở tab **PO vs Invoice Match** → đối chiếu `po_02_office_furniture.pdf` vs `inv_03_multi_items.pdf` (`UNORDERED_ITEM`).
- Mở tab **Quota & Billing** → test `PayOS Sandbox` + `Replay Same Event (Idempotency)`.
- Dán link Vercel & Render vào mục **Live Demo** trong [README.md](../README.md)!
