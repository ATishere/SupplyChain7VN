# P2 FIX REPORT — ChainSync (SupplyChain7VN)

Ngày: 2026-10-12 · Branch: working tree (chưa commit) · Scope: P2 Part A (BƯỚC 1–10) + Part B (BƯỚC 11–15)

## Verify cuối

| Kiểm tra | Kết quả |
|---|---|
| `py -m py_compile backend/app.py` | PASS (`PY_OK`) |
| `npx esbuild frontend/src/App.js --loader:.js=jsx --outfile=NUL` | PASS (exit 0, 137.1kb) |

---

## PART A — Bảo trì & tính năng (BƯỚC 1–10)

### BƯỚC 1 — Dependencies
- `backend/requirements.txt`: thêm `python-dotenv` (nạp `.env` tường minh).

### BƯỚC 2 — Dọn file rác (cần quyền Admin — đã elevate 1 lần, xóa thành công)
- `backend/`: `app.py.backup`, `fix_backend.ps1`, `package.json`, `package-lock.json`, `proc`, `Procfile`, `node_modules/`, `__pycache__/`
- `frontend/src/`: `App.js.backup`, `App.css.backup`, `fix_all.py`
- Còn lại backend: `.env .env.example app.py db.py requirements.txt schema.sql`

### BƯỚC 3 — `.gitignore`
- Ghi lại dạng UTF-8 (file cũ binary/UTF-16), gồm: `.env`, `.env.local`, `*.backup`, `__pycache__/`, `*.pyc`, `node_modules/`, `build/`.

### BƯỚC 4 — Build script
- `frontend/package.json`: `"build": "react-scripts build"` (bỏ `CI=` cứng).

### BƯỚC 5 — CORS theo env
- `backend/app.py`: `CORS_ORIGINS` đọc từ env, mặc định `http://localhost:3000,http://127.0.0.1:3000`.

### BƯỚC 6 — `.env.example`
- Tạo `backend/.env.example`: `DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME, JWT_SECRET_KEY, CORS_ORIGINS`.

### BƯỚC 7 — Cột `Quantity` cho đơn hàng (L13)
- `schema.sql`: orders thêm `Quantity INT DEFAULT 1` + `CHECK (Quantity > 0)`; seed 6 đơn có số lượng (5/20/10/14/80/120).
- `backend/app.py`:
  - `POST /api/orders`: validate `Quantity` (int, ≥1, lỗi 400) + INSERT có Quantity.
  - `PUT /api/orders/<id>`: validate + UPDATE có Quantity.
  - `PATCH /api/orders/<id>/status`: đọc `Quantity` trong transaction `FOR UPDATE`, trừ tồn kho **đúng số lượng** (trước hard-code 1) trên nhiều dòng inventory, thiếu → rollback + 409.
- `frontend/src/App.js`:
  - Orders: ô **SỐ LƯỢNG** trong form (≥1), Bill tự tính lại = đơn giá × số lượng (cả khi đổi sản phẩm), ô gợi ý cập nhật.
  - `blank` thêm `Quantity:1`; bảng đơn hiển thị `× SL`; Customer Portal gửi `Quantity:1`.
  - Invoice: cột SL lấy `order.Quantity` (fallback 1).

### BƯỚC 8 — Badge "chờ duyệt" refresh (L20)
- `App()`: tách `refreshPending()` (`useCallback`), chạy khi `screen/page` đổi, truyền `refreshPending` xuống `<Page>`.
- `Orders`: gọi `refreshPending()` sau mỗi lần `load()` → badge sidebar cập nhật ngay sau duyệt/từ chối/thêm/sửa/xóa.

### BƯỚC 9 — Confirm xóa Products & Orders (L25)
- Thêm state `delTarget` + Modal "Xác nhận xóa" (giống Suppliers/Customers/Inventory): nút Xóa chỉ mở modal, xóa từ modal, lỗi toast + giữ modal.

### BƯỚC 10 — Invoice dùng `VatAmount` từ DB (L24)
- `InvoiceModal`: dòng "Thuế GTGT" và "TỔNG CỘNG" dùng `order.VatAmount` từ DB (fallback tính tạm nếu chưa có), không còn tự tính lệch với backend.

---

## PART B — Việt hóa (BƯỚC 11–15)

Helpers mới (đầu `App.js`): `fmtVnd()` (vi-VN + ` ₫`), `CAT_VI`/`catVi()`, `STATUS_VI`.

### BƯỚC 11 — Trạng thái / bộ lọc tiếng Việt
- `StatusBadge`: Đã duyệt / Chờ duyệt / Từ chối (badge ở Dashboard, Portal, Orders, invoice).
- Bộ lọc Orders: `Tất cả / Đã duyệt / Chờ duyệt / Từ chối`; sub-header `chờ duyệt` thay `pending`; toast `Đơn ORDxxx: Đã duyệt!`; pill trạng thái trong invoice.

### BƯỚC 12 — Danh mục sản phẩm
- Hiển thị: chip trên card Sản phẩm (admin + portal), chip trong invoice, legend biểu đồ tròn Dashboard → `Máy móc / Nguyên liệu / Linh kiện / Bao bì`.
- Form sản phẩm: option `value=EN, label=VI` (sửa lỗi `blank.Category="Máy móc"` không khớp option EN → về `"Machinery"`).
- `catGrad` giữ key EN (khớp dữ liệu DB).

### BƯỚC 13 — Định dạng tiền `vi-VN` + `₫`
- `fmtVnd()` áp dụng: Dashboard (doanh thu KPI, đơn gần đây), card sản phẩm, Portal (giá + bill), bảng Đơn hàng, Invoice (đơn giá, thành tiền, tạm tính, thuế, tổng cộng — `95.500 ₫` thay `₫95,500`).

### BƯỚC 14 — Header bảng invoice
- `["#","Sản phẩm","Danh mục","Đơn giá","SL","Thành tiền"]`.

### BƯỚC 15 — Chuỗi Anh còn sót
- `No bản ghi tồn kho yet` → `Chưa có bản ghi tồn kho`; `(x left)` → `(x còn lại)`; `View Invoice` → `Xem hóa đơn`; `Print` → `In hóa đơn`; toast Portal (`Request sent…`/`Failed…`) → tiếng Việt; `Capacity/Stock` → `Sức chứa/Tồn kho`; footer invoice; **landing features + steps** (desc/title Anh) → tiếng Việt toàn bộ.

---

## VIỆC THỦ CÔNG CÒN LẠI

1. **Chạy lại schema**: `mysql -u root -P 3307 < backend/schema.sql` (DB `chainsync` phải tạo lại hoặc ALTER thủ công — schema.sql có `CREATE DATABASE IF NOT EXISTS`).
2. **UPDATE dữ liệu Quantity cho DB đang chạy** (nếu không chạy lại schema):
   ```sql
   ALTER TABLE orders ADD COLUMN Quantity INT DEFAULT 1 AFTER ProductID;
   ALTER TABLE orders ADD CHECK (Quantity > 0);
   UPDATE orders SET Quantity=5  WHERE OrderID='ORD001';
   UPDATE orders SET Quantity=20 WHERE OrderID='ORD002';
   UPDATE orders SET Quantity=10 WHERE OrderID='ORD003';
   UPDATE orders SET Quantity=14 WHERE OrderID='ORD004';
   UPDATE orders SET Quantity=80 WHERE OrderID='ORD005';
   UPDATE orders SET Quantity=120 WHERE OrderID='ORD006';
   ```
3. **pip**: `pip install -r backend/requirements.txt` (thêm flask-jwt-extended, bcrypt, python-dotenv).
4. **.env production**: đặt `JWT_SECRET_KEY` ngẫu nhiên thật (không để default), đổi `CORS_ORIGINS` khi deploy.
5. **Dọn file tạm elevated**: xóa `ChainSync\_cleanup_done.txt` (owned by Admin, cần chạy PowerShell -Verb RunAs để xóa).
6. **Test hiển thị**: chạy `npm start` trong `frontend/` (build CRA đầy đủ chưa chạy được trong môi trường không tương tác — chỉ verify bằng esbuild).
7. **Commit**: tất cả thay đổi đang ở working tree, chưa commit.

## GHI CHÚ
- Seed `Bill` là số tiền tổng đã nhập (không bắt buộc = đơn giá × SL); form admin tự tính lại khi chọn SP/SL, có thể sửa tay.
- `Net 30` trong invoice giữ nguyên (thuật ngữ thanh toán quốc tế).
