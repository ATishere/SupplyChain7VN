# ⬡ SupplyChain7VN — Hệ thống Quản lý Chuỗi cung ứng

<div align="center">

![Frontend](https://img.shields.io/badge/Frontend-React%2019-61DAFB?style=for-the-badge&logo=react&logoColor=black)
![Backend](https://img.shields.io/badge/Backend-Flask-000000?style=for-the-badge&logo=flask)
![Database](https://img.shields.io/badge/Database-MySQL-4479A1?style=for-the-badge&logo=mysql&logoColor=white)

</div>

Ứng dụng full-stack quản lý chuỗi cung ứng: nhà cung cấp, sản phẩm, kho, tồn kho, khách hàng, đơn hàng và hóa đơn.

## Tính năng chính

- **Dashboard** — thống kê realtime, biểu đồ doanh thu và tồn kho.
- **Quản lý danh mục** — nhà cung cấp, sản phẩm, kho, khách hàng (CRUD + tìm kiếm).
- **Tồn kho đa kho** — theo dõi số lượng theo từng kho, cảnh báo ngưỡng.
- **Đơn hàng** — tạo/duyệt/hủy; khi duyệt tự động trừ kho trên nhiều kho, chống bán vượt tồn (transaction + `SELECT ... FOR UPDATE`).
- **Hóa đơn** — tính `Bill`, VAT (`VatAmount`), hiển thị tiền VND.
- **Phân quyền** — Admin (toàn quyền) và Customer (chỉ xem/tạo đơn của mình qua Customer Portal).
- **Bảo mật** — JWT HS256 + blacklist `jti`, bcrypt cost 12, rate limiting, CORS whitelist.

## Công nghệ

| Layer | Công nghệ |
|-------|-----------|
| Frontend | React 19 (Create React App), Recharts |
| Backend | Python, Flask, Flask-JWT-Extended, Flask-Limiter, Flask-CORS |
| Database | MySQL 8 |
| Auth | JWT Bearer + bcrypt |

## Cấu trúc thư mục

```
ChainSync/
├── backend/
│   ├── app.py               # API Flask
│   ├── db.py                # Kết nối MySQL (đọc từ .env)
│   ├── schema.sql           # Schema + seed
│   ├── fix_business_data.sql
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/App.js           # Toàn bộ UI
│   └── package.json
└── OVERVIEW_PROJECT.md      # Tài liệu onboarding
```

## Cơ sở dữ liệu

9 bảng: `supplier`, `product`, `warehouse`, `inventory`, `customer`, `orders`, `order_id_sequence`, `user`, `token_blacklist`.

```
supplier ──< product ──< inventory >── warehouse
                │
              orders >── customer
```

- Một nhà cung cấp cung cấp nhiều sản phẩm.
- Một sản phẩm có thể nằm trong nhiều kho qua bảng `inventory`.
- Một khách hàng có nhiều đơn hàng; mỗi đơn gắn với một sản phẩm.

## API

| Nhóm | Endpoints |
|------|-----------|
| Auth | `POST /api/auth/login`, `POST /api/auth/customer-login`, `POST /api/auth/logout` |
| Suppliers | `GET/POST /api/suppliers`, `PUT/DELETE /api/suppliers/<id>` |
| Products | `GET/POST /api/products`, `PUT/DELETE /api/products/<id>` |
| Warehouses | `GET/POST /api/warehouses`, `PUT/DELETE /api/warehouses/<id>` |
| Inventory | `GET/POST /api/inventory`, `PUT/DELETE /api/inventory/<id>` |
| Customers | `GET/POST /api/customers`, `PUT/DELETE /api/customers/<id>` |
| Orders | `GET/POST /api/orders`, `PUT/DELETE /api/orders/<id>`, `PATCH /api/orders/<id>/status` |

## Cài đặt

### Backend

```bash
cd backend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
# Sửa .env: DB_* và JWT_SECRET_KEY (tối thiểu 32 ký tự)
mysql -u root -p < schema.sql
python app.py
```

### Frontend

```bash
cd frontend
npm install
npm start
```

Frontend chạy tại `http://localhost:3000`, API tại `http://127.0.0.1:5000`.

## Bảo mật

- Không commit `.env`.
- Đổi `JWT_SECRET_KEY` và mật khẩu tài khoản admin seed trước khi deploy.
- Giới hạn `CORS_ORIGINS` đúng domain thật khi deploy.

## Nhóm thực hiện

**Nhóm SupplyChain7VN** — AIT.
