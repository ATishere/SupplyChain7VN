# 📘 OVERVIEW_PROJECT.md — SupplyChain7VN Onboarding Guide

> Dành cho thực tập sinh mới. Đọc ~15 phút để nắm kiến trúc, luồng dữ liệu và 8 module.
> Repo: ChainSync · Database: `chainsync` · Tên sản phẩm: SupplyChain7VN

---

## 1. TỔNG QUAN DỰ ÁN

### 1.1 Mục đích
Hệ thống quản lý chuỗi cung ứng cho doanh nghiệp Việt Nam: quản lý nhà cung cấp,
sản phẩm, kho hàng, tồn kho, khách hàng và đơn hàng. Có **Cổng khách hàng** để
khách tự đặt hàng, theo dõi/hủy đơn; admin duyệt đơn, trừ kho và in hóa đơn.
Hệ thống hỗ trợ các yếu tố đặc thù Việt Nam: MST, thuế GTGT (VAT), hóa đơn, VNĐ.

### 1.2 Tech stack
| Layer | Technology | Ghi chú |
|-------|-----------|---------|
| Frontend | React 19 (Create React App), Recharts | Toàn bộ UI trong 1 file `App.js`, không dùng React Router |
| Backend | Python Flask, Flask-JWT-Extended (HS256), Flask-Limiter, Flask-CORS, bcrypt | Toàn bộ API trong 1 file `app.py` |
| Database | MySQL 8 | `schema.sql` tạo bảng + seed; kết nối qua `db.py` |
| Auth | JWT Bearer + bcrypt cost 12 + blacklist `jti` | Token lưu `localStorage` |
| Deploy | Local (dev), cloud tùy chọn | Không kèm link demo cũ |

### 1.3 Cấu trúc thư mục
```
ChainSync/
├── backend/
│   ├── app.py                  # Toàn bộ route API (~1.100 dòng)
│   ├── db.py                   # Kết nối MySQL, đọc biến môi trường
│   ├── schema.sql              # Tạo DB + bảng + dữ liệu mẫu
│   ├── fix_business_data.sql   # Chuẩn hóa giá/tồn kho/hóa đơn mẫu
│   ├── requirements.txt
│   └── .env.example            # Mẫu biến môi trường (KHÔNG commit .env)
└── frontend/
    ├── src/App.js              # Toàn bộ UI (~2.079 dòng)
    └── package.json
```
> `.env` chứa `DB_PASSWORD`, `JWT_SECRET_KEY` — tuyệt đối không commit.

---

## 2. KIẾN TRÚC & LUỒNG DỮ LIỆU

### 2.1 Sơ đồ tổng quát
```
React (Browser)
   │  fetch JSON + Authorization: Bearer <JWT>
   ▼
Flask (app.py)
   │  mysql-connector-python (parameterized SQL)
   ▼
MySQL (chainsync)
   │  rows → dict
   ▼
Flask → JSON → React setState → render
```

### 2.2 Ví dụ luồng "Admin chấp nhận đơn hàng"
1. Admin bấm **✓ Chấp nhận** (`App.js:1889`) → gọi `updateStatus("ORD003","Accepted")` (`App.js:1810`).
2. `apiPatch('/orders/ORD003/status', { Status:"Accepted" })` → `request()` (`App.js:179-197`)
   gắn header `Authorization: Bearer <token>` và `Content-Type: application/json`.
3. Flask chạy `before_request` xác thực JWT (`app.py:142-156`), rồi vào route
   `PATCH /api/orders/<oid>/status` (`app.py:990`).
4. Route mở transaction, `SELECT ... FOR UPDATE` đơn hàng + tồn kho, trừ kho,
   cập nhật trạng thái, `COMMIT` (`app.py:1015-1076`).
5. Flask trả `{ "message": "Order status updated" }`; React hiện toast và gọi lại
   `GET /api/orders` để render bảng mới.

### 2.3 JWT được lưu và đính kèm thế nào?
- Sau khi login, token lưu tại `localStorage["token"]` (`App.js:683`, `App.js:755`);
  thông tin phiên lưu tại `localStorage["auth"]`, khách hàng tại `localStorage["customer"]`.
- **Mọi** request đi qua `request()`; `authHeaders()` tự thêm
  `Authorization: Bearer <token>` (`App.js:162-165`).
- `bootstrapAuth()` decode payload JWT, kiểm tra hạn `exp`; hết hạn thì xóa token
  và quay về Landing (`App.js:106-160`).
- Nếu API trả **401** (trừ `/auth/*`), frontend tự xóa token và reload
  (`App.js:185-190`).
- Đăng xuất gọi `POST /api/auth/logout` để đưa `jti` vào blacklist (`app.py:288-307`).

---

## 3. CƠ SỞ DỮ LIỆU (Database Schema)

### 3.1 Danh sách bảng (9 bảng)
| # | Bảng | Vai trò |
|---|------|---------|
| 1 | `supplier` | Nhà cung cấp |
| 2 | `product` | Sản phẩm, thuộc 1 nhà cung cấp |
| 3 | `warehouse` | Kho hàng, sức chứa |
| 4 | `inventory` | Tồn kho của sản phẩm tại từng kho |
| 5 | `customer` | Khách hàng (cá nhân/doanh nghiệp) |
| 6 | `orders` | Đơn hàng (1 sản phẩm/đơn) |
| 7 | `order_id_sequence` | Sinh OrderID tuần tự, chống race condition |
| 8 | `user` | Tài khoản đăng nhập (admin/customer) |
| 9 | `token_blacklist` | Thu hồi JWT khi logout |

### 3.2 Quan hệ giữa các bảng
```
supplier 1───N product
product  1───N inventory N───1 warehouse     (N-N product ↔ warehouse)
customer 1───N orders    N───1 product
customer 1───0..1 user                        (tài khoản cổng khách hàng)
user     1───N token_blacklist (theo jti)
```
- `orders.CustomerID` → `customer` (`ON DELETE CASCADE`).
- `orders.ProductID` → `product` (`ON DELETE SET NULL`).
- `inventory` là bảng **N-N** giữa `product` và `warehouse`, có cột số lượng.
- `inventory` **chưa có** `UNIQUE(ProductID, WarehouseID)` → có thể tạo trùng cặp.

### 3.3 Trường đặc thù Việt Nam vừa thêm
| Trường | Bảng | Ý nghĩa |
|--------|------|---------|
| `TaxCode` | `supplier`, `customer` | Mã số thuế (MST) |
| `CustomerType` | `customer` | `Individual` (Cá nhân) / `Business` (Doanh nghiệp) |
| `VatRate` | `orders` | % thuế GTGT (0–100), mặc định 10 |
| `VatAmount` | `orders` | Tiền thuế = `Bill × VatRate / 100` |
| `InvoiceNumber` | `orders` | Số hóa đơn; quy ước chỉ đơn `Accepted` mới có |
| `PaymentMethod` | `orders` | Tiền mặt / Chuyển khoản / Ví điện tử |
| `ProvinceCode` | `warehouse` | Mã tỉnh/thành |
| `Unit` | `product` | Đơn vị tính: Chiếc, Bao, Thùng, Bộ, Cây, Cuộn... |

### 3.4 Quy ước tính tiền (áp dụng toàn hệ thống)
```
Bill      = UnitPrice × Quantity        (tạm tính TRƯỚC VAT)
VatAmount = Bill × VatRate / 100        (thuế GTGT)
Tổng thanh toán hóa đơn = Bill + VatAmount
```
- Tiền lưu `DECIMAL(15,2)`, **không dùng FLOAT** để tránh sai số.
- Phân bón `P002` áp dụng VAT **0%** (miễn thuế GTGT theo quy định).

---

## 4. CÁC MODULE CHỨC NĂNG CHÍNH

| Module | Giao diện (App.js) | API (app.py) | Logic đặc biệt |
|--------|-------------------|--------------|----------------|
| **Dashboard** | `Dashboard` (1134) | `GET /suppliers`, `/products`, `/customers`, `/orders`, `/inventory`, `/warehouses` | Gọi song song `Promise.all`; doanh thu chỉ tính đơn `Accepted`; cảnh báo tồn kho `< 50`; biểu đồ Recharts (tồn kho, danh mục, sử dụng kho, đơn gần đây) |
| **Nhà cung cấp** | `Suppliers` (1276) | `GET/POST /api/suppliers` (313–336); `PUT/DELETE /api/suppliers/<sid>` (338–378) | CRUD admin; hiển thị MST/Email; tìm kiếm phía client; xóa cứng |
| **Sản phẩm** | `Products` (1370) | `GET/POST /api/products`; `PUT/DELETE /api/products/<pid>` (385–462) | Card theo danh mục; đơn vị + xuất xứ; giá VNĐ; chọn nhà cung cấp bằng dropdown |
| **Kho hàng** | `Warehouses` (1481) | `GET/POST /api/warehouses`; `PUT/DELETE /api/warehouses/<wid>` (469–541) | `% sử dụng = SUM(inventory)/Capacity`; đổi màu >60% / >85%; hiển thị sức chứa |
| **Tồn kho** | `Inventory` (1571) | `GET/POST /api/inventory`; `PUT/DELETE /api/inventory/<iid>` (548–625) | Join Product/Warehouse phía client; màu cảnh báo `<100` / `<500`; chặn số lượng âm |
| **Khách hàng** | `Customers` (1681) | `GET/POST /api/customers`; `PUT/DELETE /api/customers/<cid>` (632–732) | Admin CRUD; **customer chỉ được tự sửa SĐT/Địa chỉ** của chính mình (whitelist, 659–718) |
| **Đơn hàng** | `Orders` (1777) | `GET` (739), `POST` (762), `PUT` (902), `DELETE` (976), `PATCH /status` (990) | Lọc trạng thái; duyệt/từ chối; sửa/xóa; mở `InvoiceModal` in hóa đơn; `PUT` không được đổi `Status` |
| **Cổng khách hàng** | `CustomerPortal` (724) | `POST /auth/customer-login`; `GET /products`, `/inventory`, `/orders`; `POST /orders`; `PATCH /orders/<oid>/status`; `PUT /customers/<cid>` | Đăng nhập bằng mã KH; xem tồn kho tổng theo sản phẩm; gửi yêu cầu `Pending`; hủy đơn `Pending`; sửa hồ sơ |

Phụ trợ: `LandingPage` (528), `LoginPage` (673), `InvoiceModal` (357).

---

## 5. CÁC ĐIỂM SÁNG CẦN LƯU Ý

### 5.1 Phân quyền Admin vs Customer
- **Lớp 1 — Xác thực:** `before_request` bắt buộc JWT hợp lệ cho mọi `/api/*`,
  trừ `/api/auth/login` và `/api/auth/customer-login` (`app.py:140-156`). Thiếu/sai/hết hạn → **401**.
- **Lớp 2 — Phân quyền:** `admin_required()` đọc claim `role`; không phải `admin` → **403**
  (`app.py:158-169`). Dùng cho toàn bộ thao tác ghi (POST/PUT/DELETE) trên 6 module quản trị.
- **Customer bị giới hạn dữ liệu:** `GET /orders` chỉ trả đơn của chính mình;
  `POST /orders` ép `CustomerID` từ JWT, `Status='Pending'`, `InvoiceNumber=NULL`,
  `VatRate=10`, `Bill` do server tính từ giá catalog (`app.py:762-842`).

### 5.2 Transaction khi duyệt đơn (điểm kỹ thuật quan trọng nhất)
`PATCH /api/orders/<oid>/status` (`app.py:990-1086`):
1. `conn.start_transaction()` + `SELECT ... FOR UPDATE` khóa dòng đơn hàng (chống TOCTOU).
2. Idempotent: nếu trạng thái đã đúng → trả luôn, không xử lý lại.
3. Chỉ hủy được đơn `Pending`.
4. Khi chuyển `Accepted`: khóa toàn bộ dòng `inventory` của sản phẩm, cộng tồn khả dụng;
   nếu thiếu → rollback + `409`; nếu đủ → trừ **từ kho có tồn lớn nhất trước (greedy)**, có thể
   tách sang kho khác; mỗi lệnh `UPDATE` có điều kiện `QuantityAvailable >= take` chống âm kho.
5. Cập nhật `Status`, `COMMIT`; mọi lỗi → `ROLLBACK`.

### 5.3 Tiền tệ VNĐ và VAT
- `fmtVnd()` dùng `toLocaleString("vi-VN")` + ký hiệu `₫` (`App.js:199`).
- `Bill` là tạm tính trước VAT; `VatAmount` tính ở server khi tạo đơn.
- `InvoiceModal` hiển thị: Tạm tính → Thuế GTGT (x%) → Tổng cộng; có nút in
  (iframe clone DOM, không `doc.write` HTML từ API — chống XSS).
- VAT mặc định 10%; phân bón 0%; `VatRate` bị giới hạn 0–100.

### 5.4 Bảo mật đã có
bcrypt cost 12 + dummy hash chống timing attack; rate limit (5–30 req/phút);
blacklist JWT theo `jti`; CORS whitelist (không `*`); whitelist field chống
Mass Assignment; lỗi DB luôn trả JSON chung, không lộ tên bảng.

### 5.5 Lưu ý cho người mới (cần biết trước khi sửa)
- `API` hardcode `http://127.0.0.1:5000/api` (`App.js:4`) — khi deploy phải đổi hoặc dùng biến môi trường.
- **Chỉ `PATCH /status` mới trừ kho.** Nếu admin `POST /orders` với `Status='Accepted'` thì kho **không** bị trừ.
- `InvoiceNumber` không tự sinh khi duyệt; dữ liệu mẫu quy ước `HD-<OrderID>` cho đơn `Accepted`.
- `PUT /orders/<oid>` reset `Status='Pending'` và tin `VatAmount` từ client (chỉ chặn sửa đơn `Accepted/Rejected`).
- Không có lịch sử xuất kho, không lưu đơn đã trừ kho nào; `Capacity` hiển thị "Tấn" nhưng tồn kho là theo đơn vị sản phẩm.
