# P1 FIX REPORT — SupplyChain7VN

**Ngày:** 2026-10-10  
**Phạm vi:** 9 bước P1 (JWT, frontend error handling, transaction tồn kho, CORS, rowcount, schema, dashboard, ORDER BY)  
**Trạng thái:** ✅ Hoàn tất — verify pass (py_compile OK, esbuild syntax OK)

---

## Tổng quan

| # | Vấn đề (từ AUDIT_REPORT) | Trạng thái |
|---|---|---|
| BƯỚC 1 | Backend không có JWT — mọi endpoint public | ✅ |
| BƯỚC 2 | Frontend không gửi `Authorization` header | ✅ |
| BƯỚC 3 | Frontend nuốt lỗi (không `r.ok`, `.catch` trống) | ✅ |
| BƯỚC 4 | `PATCH status` không trừ tồn kho, không transaction | ✅ |
| BƯỚC 5 | CORS `origins: "*"` | ✅ |
| BƯỚC 6 | PUT/DELETE trả 200 dù id không tồn tại | ✅ |
| BƯỚC 7 | Schema thiếu CHECK/UNIQUE | ✅ |
| BƯỚC 8 | Dashboard tính tổng Pending + Accepted | ✅ |
| BƯỚC 9 | GET không có `ORDER BY` | ✅ |

---

## Chi tiết từng bước

### BƯỚC 1 — JWT backend (`backend/app.py`, `requirements.txt`, `.env`, `schema.sql`)
- Cài `flask-jwt-extended` (4.7.4), `bcrypt` (5.0.0), `PyJWT` (2.15.1).
- `requirements.txt`: thêm `flask-jwt-extended`, `bcrypt` (chưa thêm `python-dotenv` — ghi nhận việc còn lại).
- `.env`: thêm `JWT_SECRET_KEY` (32-byte hex).
- `app.py`:
  - `JWTManager(app)`, `app.config["JWT_SECRET_KEY"]` từ env.
  - `@app.before_request` + `PUBLIC_PATHS = {"/api/auth/login", "/api/auth/customer-login"}` — mọi `/api/*` khác bắt buộc token hợp lệ; `OPTIONS` (preflight) được bỏ qua.
  - `POST /api/auth/login`: verify bcrypt theo `Username` → token + `role` + `customer_id`.
  - `POST /api/auth/customer-login`: verify bcrypt theo `CustomerID` (Role='customer') → token + row customer.
- `schema.sql`: thêm bảng `user` (AUTO_INCREMENT PK, Username UNIQUE, PasswordHash, Role CHECK, CustomerID FK) + seed `admin/admin123` và `C001..C005/customer123` (hash bcrypt cost 12).
- **Verify:** `python -m py_compile app.py` → OK.

### BƯỚC 2+3 — Frontend JWT + r.ok/.catch (`App.js`)
- Viết lại helpers: `authHeaders()` gắn `Bearer` token; `parseResp()` đọc `b.error || b.msg`, throw `Error` có `status`; `request()` central — tự `localStorage.removeItem("token")` + reload khi 401 (trừ path `/auth/*` để tránh reload loop khi sai mật khẩu); thêm `apiPatch`.
- `LoginPage`: bỏ hard-code `admin/admin123` — gọi `/auth/login`, lưu `access_token`, toast lỗi từ server.
- `CustomerPortal`: login qua `/auth/customer-login` (thêm ô mật khẩu), check tồn kho trước khi request (nếu tổng inventory < 1 → toast "đã hết hàng"), `.catch` cho mọi `loadProducts`/`loadOrders`.
- 6 CRUD pages + Dashboard + App(): mọi `load()` có `.catch(showToast)`, mọi `save()`/`del()` hiển thị `e.message` từ server, `updateStatus` dùng `apiPatch` + try/catch.
- `App()`: logout/onBack xóa `token`; `pendingCount` `.catch`.
- **Verify:** `npx esbuild src/App.js --loader:.js=jsx` → OK (136.4kb, 17ms).

### BƯỚC 4 — Transaction trừ tồn kho (`PATCH /api/orders/<oid>/status`)
- Validate `Status ∈ {Pending, Accepted, Rejected}` → 400 nếu sai.
- `SELECT ProductID, Status FROM orders WHERE OrderID=%s FOR UPDATE`.
- Khi chuyển sang `Accepted` (và đơn chưa từng Accepted): đọc các dòng `inventory` của ProductID (`FOR UPDATE`, ưu tiên dòng nhiều nhất), trừ lần lượt 1 đơn vị; thiếu hàng → `rollback` + 409 `Sản phẩm đã hết hàng`.
- Rollback toàn bộ nếu có exception; `finally` đóng cursor/conn.
- **Verify:** py_compile OK; logic test bằng mắt (không có MySQL live trong phiên này).

### BƯỚC 5 — CORS cụ thể (`app.py`)
- `origins: ["http://localhost:3000", "http://127.0.0.1:3000"]` + `supports_credentials=True`.
- **Verify:** rg confirm.

### BƯỚC 6 — rowcount 404 (`app.py`, 12 handler)
- 6 PUT: `SELECT 1 ... WHERE id` trước → 404 `Không tìm thấy ...` nếu không có.
- 6 DELETE: `cursor.rowcount == 0` → `rollback` + 404.
- **Verify:** rg → đúng 6 `rowcount == 0` (PUT dùng existence-check, không đếm).

### BƯỚC 7 — Schema CHECK/UNIQUE (`schema.sql`)
- `supplier.Email` UNIQUE; `product.UnitPrice >= 0`; `warehouse.Capacity > 0`; `inventory.QuantityAvailable >= 0`; `customer.CustomerType IN (...)`; `orders.Bill >= 0`, `orders.Status IN (...)`, `orders.VatRate BETWEEN 0 AND 100`; `user.Role IN (...)`.
- Thêm `CREATE DATABASE IF NOT EXISTS chainsync; USE chainsync;`.
- Sửa toàn bộ sample INSERT có column list; orders mẫu có đủ `ProductID` + `Status` (3 Accepted, 2 Pending, 1 Rejected — để dashboard có số liệu).
- **Verify:** rg → 8 CHECK.

### BƯỚC 8 — Dashboard chỉ tính Accepted (`App.js`)
- `totalBill = o.filter(x => x.Status === "Accepted").reduce(...)`.
- Subtext: `"từ đơn đã duyệt"`.

### BƯỚC 9 — ORDER BY (`app.py`)
- `supplier/product/warehouse/inventory/customer`: `ORDER BY <id>`.
- `orders`: `ORDER BY OrderDate DESC, OrderID DESC`.
- **Verify:** rg → 7 (6 GET + 1 `inventory` FOR UPDATE trong transaction).

---

## Verify cuối cùng

```
python -m py_compile app.py          → OK
npx esbuild src/App.js (jsx)         → OK (136.4kb, 17ms)
```

`npm run build` / `npm start` đầy đủ CRA không chạy được trong phiên hội thoại này (timeout >5 min, môi trường Windows không tương tác) — cần verify tay (xem below).

---

## VIỆC CẦN LÀM THỦ CÔNG (bạn)

1. **Chạy lại schema** (xóa DB cũ vì đã thêm bảng `user` + CHECK):
   ```bash
   mysql -u root -P 3307 -p < backend/schema.sql
   ```
   (hoặc `mysql -u root -p chainsync < backend/schema.sql` nếu DB đã tồn tại — nhưng CHECK chỉ áp cho bản ghi mới; nên DROP DATABASE cũ rồi chạy lại để clean).

2. **Cài dependencies backend** (nếu máy khác / môi trường mới):
   ```bash
   cd backend
   pip install -r requirements.txt
   ```

3. **Chạy backend:**
   ```bash
   cd backend
   python app.py
   ```

4. **Chạy frontend** (verify JWT thật):
   ```bash
   cd frontend
   npm start
   ```
   - Đăng nhập admin: `admin` / `admin123` → vào Dashboard.
   - Đăng nhập customer portal: `C001` / `customer123` → duyệt sản phẩm, gửi request.
   - Thử duyệt 1 đơn Pending trên trang Đơn hàng → kiểm tra tồn kho trừ 1.
   - Thử duyệt đơn đã Accepted → tồn kho **không** trừ thêm.
   - Logout, thử gọi API không token (F12 → Console) → phải thấy 401.

5. **CORS nếu deploy** (Render/Railway/etc.): thêm origin thật vào list trong `app.py` dòng ~15:
   ```python
   origins = ["http://localhost:3000", "http://127.0.0.1:3000", "https://your-app.vercel.app"]
   ```

6. **Đổi secrets trước khi production:**
   - `.env`: `JWT_SECRET_KEY` = chuỗi ngẫu nhiên mới.
   - Đổi hash admin/customer trong bảng `user` (dùng `bcrypt.hashpw` hoặc route đăng ký — chưa có route register, nên đổi thủ công).
   - `requirements.txt` vẫn thiếu `python-dotenv` — thêm dòng `python-dotenv` rồi `pip install` lần nữa.

7. **Backup file cũ:** `frontend/src/App.js.backup` còn bản trước P0/P1 — có thể xóa sau khi verify ổn định.

---

## Files đã sửa

| File | Thay đổi chính |
|---|---|
| `backend/app.py` | JWT + 2 auth route + before_request; CORS list; transaction PATCH status; rowcount 404 ×12; ORDER BY ×6 |
| `backend/schema.sql` | CREATE DATABASE; CHECK ×8; UNIQUE Email; column-list INSERT; bảng `user` + seed |
| `backend/requirements.txt` | +flask-jwt-extended, +bcrypt |
| `backend/.env` | +JWT_SECRET_KEY |
| `frontend/src/App.js` | Helpers JWT/r.ok/.catch; LoginPage API; CustomerPortal mật khẩu + stock check; 6 CRUD + Dashboard .catch; logout xóa token |

---

## Known limitations / scope ngoài P1

- Route đăng ký customer mới (tạo user + hash password) chưa có — seed manual hoặc script tách riêng.
- Rate limiting / refresh token chưa làm (P2).
- `python-dotenv` chưa thêm vào requirements.txt (chỉ ghi nhận).
- Không verify được end-to-end với MySQL live trong phiên này (cần chạy tay theo mục VIỆC CẦN LÀM THỦ CÔNG).
