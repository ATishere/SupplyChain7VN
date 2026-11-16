# SUPPLYCHAIN7VN_CODEBASE_MAP.md

> Bản đồ code nguồn SupplyChain7VN — dành cho AI Agent đọc, không phải tài liệu triển khai.
> Phương pháp: đọc source (backend/app.py, schema.sql, seed_b2b_demo.py, frontend/src/App.js),
> ghi file + function + line number có bằng chứng. Không đoán kiến trúc.
> Ngày bản đồ: 2026-11-16 · Lưu ý: `frontend/src/App.js` = 4275 dòng (không tách thành module),
> `backend/app.py` = 3613 dòng (Flask monolith, không có controller/service/model file riêng).

---

## 1. Project Overview

Single-codebase full-stack ERP/SCM B2B của doanh nghiệp Việt Nam. Đến thời điểm bản đồ này,
source đã chứa **khả năng tổ chức B2B (Organization)** và **3 portal** (Admin / Organization Customer / Retail Customer)
là kết quả của một tiến trình nâng cấp (có migration B2B, seed demo, test acceptance và báo cáo khác).
Bản đồ này mô tả source **thực tế đang có** — bao gồm cả phần cũ và phần mới.

Đặc điểm cấu trúc:
- Backend: **1 file** `backend/app.py` (~3613 dòng) — Flask app, routes + business logic + helpers, không có
  thư mục controller/service/model/scheme.
- Frontend: **1 file** `frontend/src/App.js` (~4275 dòng) — tất cả UI, routes, API client toàn bộ tại đây;
  React 19 CRA không dùng router (state `screen`).
- Database: MySQL 8, schema + seed trong `backend/schema.sql` (~333 dòng), migration B2B trong
  `backend/migration_b2b_v1.sql` (~655 dòng), seed B2B trong `backend/seed_b2b_demo.py` (~694 dòng).
- Nhiều quá trình sửa đổi có thể dồn vào cùng 1 dòng/1 file — thông tin line number trong bản đồ là
  **tham chiếu theo source đang có**; nếu file sau này được refactor xong dòng có thể khác.

---

## 2. Technology Stack

| Layer | Chi tiết (dựa trên source) |
|---|---|
| Frontend framework | React 19 (`react ^19.2.4`), Create React App (`react-scripts 5.0.1`). Không có react-router. |
| Frontend libs | `recharts ^3.7.0` (chart), `react-csv ^2.2.2` (export CSV), `@testing-library/*` (test). |
| Backend framework | Flask (app.py), không có Flask-REST/Blueprint. |
| Backend libs | `flask-cors`, `flask-jwt-extended`, `flask-limiter`, `mysql-connector-python`, `bcrypt`, `python-dotenv`. Không có SQLAlchemy. |
| Database | MySQL 8 / MariaDB 10.4. DB name `chainsync` (xem `backend/.env.example`: `DB_NAME=chainsync`, `DB_PORT=3307`). |
| Auth | JWT HS256 (flask-jwt-extended). Không có session cookie. |
| Query layer | `mysql-connector-python` thuần — không ORM, không migration tool trong repo. |
| OLTP safety | Transaction thủ công (`conn.start_transaction()`), `SELECT ... FOR UPDATE`, sequence row-lock. |
| Config | `.env` (không commit): `DB_HOST/PORT/USER/PASSWORD/NAME`, `JWT_SECRET_KEY` (≥32 ký tự), `CORS_ORIGINS`. |
| Build/Frontend | `npm run build` sản phẩm vào `frontend/build`. |

**Không có**: TypeScript, router, ORM, migration tool (phía dev dùng file .sql trực tiếp), Redis,
WAF reverse proxy, payment gateway.

---

## 3. Architecture Diagram

```
┌──────────────────────────────────────────────────────────────────┐
│  frontend/src/App.js  (React 19 CRA, 1 file, không router)      │
│  - state.screen ∈ {landing, login, customer, app}              │
│  - API client: fetch-based (apiFetch/apiPost/apiPut/apiPatch)   │
│  - localStorage: token, auth, customer                         │
│  - Role/screen routing: LandingPage → LoginPage → CustomerPortal│
│    → App() (admin app hoặc organization app)                     │
└────────────────────────────┬─────────────────────────────────────┘
                             │ fetch (BASE http://localhost:5000/api)
                             ▼
┌──────────────────────────────────────────────────────────────────┐
│  backend/app.py  (Flask monolith, 1 file)                       │
│  - app = Flask(__name__)                                        │
│  - @app.before_request  → require_jwt()   (401 nếu thiếu)     │
│  - PUBLIC_PATHS: login, customer-login                          │
│  - @jwt.token_in_blocklist_loader → check_if_token_revoked()   │
│  - @app.errorhandler ×4  (MySQL / HTTP / KeyError / generic)   │
│  - RBAC helper: admin_required(), role_required(*roles)        │
│  - Route handlers (63 endpoint, trong đó 13+ B2B)              │
│  - Business helpers: next_order_id(), next_entity_id(),          │
│    lock_or_create_inventory(), stock_in(), write_inventory_      │
│    transaction(), write_inventory_adjustment(), extract_         │
│    whitelisted_fields(), cpr_visibility_filter()                │
└────────────────────────────┬─────────────────────────────────────┘
                             │ mysql-connector-python (không ORM)
                             ▼
┌──────────────────────────────────────────────────────────────────┐
│  Database: chainsync (MySQL 8)                                  │
│  - Tables trong schema.sql + migration_b2b_v1.sql               │
│  - Sequence tables: order_id_sequence, entity_id_sequence       │
│  - Token blacklist: token_blacklist                             │
│  - Seed: schema.sql + migration_b2b_v1.sql + seed_b2b_demo.py   │
└──────────────────────────────────────────────────────────────────┘
```

**Nhận xét kiến trúc**: không có tách layer. Backend là monolith single-file; frontend là single-file SPA.
Các "business flow" đi thẳng từ route handler → query SQL → response JSON. Không có service layer.

---

## 4. Folder Structure

```
ChainSync/
├── backend/
│   ├── app.py              # Flask app + toàn bộ route + business logic
│   ├── db.py               # get_connection() (read env, trả mysql.connector)
│   ├── schema.sql          # CREATE DATABASE + tables + seed data
│   ├── migration_b2b_v1.sql   # migration B2B và thêm bảng/cột (655 dòng)
│   ├── migration_b2b_v1_rollback.sql  # rollback (294 dòng)
│   ├── migration_v3.sql    # migration nâng cấp sớm hơn (5231 dòng, số dòng trong repo)
│   ├── fix_business_data.sql   # script chỉnh sửa dữ liệu nghiệp vụ
│   ├── seed_b2b_demo.py   # seed B2B demo (context: DB, transaction)
│   ├── smoke_test_b2b.py  # test acceptance API (Flask test client)
│   └── requirements.txt
└── frontend/
    └── src/
        ├── App.js         # toàn bộ UI (4275 dòng) — đây là file chính duy nhất
        ├── App.css        # CSS bổ sung (nếu có)
        ├── App.test.js
        ├── index.js       # entry point React
        ├── index.css
        ├── logo.svg
        └── ...
```

Không có thư mục `routes/`, `services/`, `models/`, `schemas/`, `components/`,
`middleware/`, `utils/` riêng — tất cả nằm trong file monolithic.

---

## 5. Database Model Map

Source: `backend/schema.sql`, `backend/migration_b2b_v1.sql`. Một số bảng có bản đồ trong schema.sql,
một số bảng B2B mới nằm trong migration. Dưới đây liệt kê **mọi model thực tế tìm thấy trong source**.

### 5.1 User & Role

**Table `user`** — file: `backend/schema.sql` (dòng tạo TABLE), seed trong schema.sql.

| Field | Kiểu (source) | Ghi chú |
|---|---|---|
| UserID | INT AUTO_INCREMENT PK | |
| Username | VARCHAR(50) UNIQUE NOT NULL | login |
| PasswordHash | VARCHAR(100) NOT NULL | bcrypt |
| Role | VARCHAR(20) NOT NULL DEFAULT 'customer' | CHECK IN (admin, customer) trong schema.sql gốc; ở code/app.py Role còn nhận org_manager, org_staff |
| CustomerID | VARCHAR(10) | FK → customer (nullable) |
| OrganizationID | VARCHAR(10) | xuất hiện ở app.py (join organizations), seed B2B (nullable) |
| FullName / Position / Email / Status / CreatedAt | thêm trong migration/seed | |

**Relationships**: 1 user → 0..1 customer (CustomerID); B2B: 1 user → 0..1 organization (OrganizationID).
**Status**: Implemented (model + seed + code sử dụng trong auth).

### 5.2 Customer

**Table `customer`** — schema.sql.

| Field | Ghi chú |
|---|---|
| CustomerID | PK |
| CustomerName | NOT NULL |
| ContactNumber / Address / TaxCode | |
| CustomerType | DEFAULT 'Individual', CHECK IN (Individual, Business) |
| OrganizationID | UNIQUE (migration B2B), FK nullable → organizations |

Seed B2B liên kết OrganizationID với C001 (ORG001). Customer cá nhân: OrganizationID NULL.

**Relationships**: 1 customer ← N orders (CustomerID); 1 customer ← N user (CustomerID); 1 customer → 0..1 organization (B2B).

**Status**: Implemented.

### 5.3 Organization (B2B)

**Table `organizations`** — migration_b2b_v1.sql.

| Field | Ghi chú |
|---|---|
| OrganizationID | PK |
| OrganizationCode | UNIQUE |
| OrganizationName | NOT NULL |
| TaxCode | UNIQUE nullable |
| OrganizationType | OrgCustomer/Supplier/Central |
| Address / Representative / RepresentativePhone / RepresentativeEmail | |
| Status | Active/Inactive |
| CreatedAt / UpdatedAt | |

**Relationships**: 1 organization ← N user (OrganizationID); 1 organization → 0..1 customer (customer.OrganizationID unique).
**Status**: Implemented (schema + seed + routes GET/POST/PUT/me/members).

### 5.4 Product & Category

**Table `product`** — schema.sql.

| Field | Ghi chú |
|---|---|
| ProductID | PK (đồng thời là mã hàng/SKU) |
| ProductName | NOT NULL |
| Category | VARCHAR(50) — không FK, không bảng category riêng |
| UnitPrice | DECIMAL(15,2) NOT NULL |
| SupplierID | FK → supplier (nullable) |
| Unit | DEFAULT 'Cái' |
| Origin | DEFAULT 'Việt Nam' |

Không có bảng `category` riêng — category là string thô (Máy móc, Nguyên liệu, Bao bì, Linh kiện...).
UnitPrice là giá bán — không có bảng giá mua/bán riêng.

**Status**: Implemented. UI dùng `catVi()` để map CHỨC category sang tiếng Việt (App.js:1296 `CAT_VI`).

### 5.5 Supplier

**Table `supplier`** — schema.sql.

| Field | Ghi chú |
|---|---|
| SupplierID | PK |
| SupplierName / ContactNumber / Location / TaxCode / Email | |
| Rating | INT 1-5 |
| OnTimeRate | DECIMAL(5,2) 0-100 |
| Email | UNIQUE |

Rating chỉ là field số — không có bảng đánh giá chi tiết, không có tính toán tự động từ lịch sử (ở source hiện tại).

**Status**: Implemented (CRUD + UI StarRating).

### 5.6 Warehouse

**Table `warehouse`** — schema.sql.

| Field | Ghi chú |
|---|---|
| WarehouseID | PK |
| WarehouseName / Location / Capacity / ProvinceCode | |

**Status**: Implemented.

### 5.7 Inventory / Stock

**Table `inventory`** — schema.sql.

| Field | Ghi chú |
|---|---|
| InventoryID | PK |
| QuantityAvailable | hiện tồn khả dụng (check >=0) |
| ProductID FK → product | NOT NULL |
| WarehouseID FK → warehouse | NOT NULL |

**Table `inventory_adjustments`** — schema.sql: AdjustmentID(PK), InventoryID(FK), OldQuantity, NewQuantity, Reason, CreatedAt.

**Table `inventory_transactions`** — migration_b2b_v1.sql: TransactionID(PK), InventoryID(FK nullable), ProductID(FK NOT NULL),
WarehouseID(FK NOT NULL), TransactionType, QuantityChange, QuantityBefore, QuantityAfter, ReferenceType/ReferenceID(nullable),
Notes, PerformedBy, CreatedAt — đây là **ledger** (sổ cái biến động).

**Status**: Implemented. Có hàm `stock_in()` + `write_inventory_transaction()` + `lock_or_create_inventory()` + `write_inventory_adjustment()` trong app.py.

### 5.8 Orders / Order Items

**Table `orders`** — schema.sql. Mô hình **1 dòng hàng/đơn** (giữ tương thích dữ liệu cũ). Không có bảng order_items riêng.

| Field | Ghi chú |
|---|---|
| OrderID | PK (ORDxxx) |
| OrderDate / Bill / CustomerID / ProductID / Quantity | |
| Status | Pending/Accepted/Rejected/Cancelled (check trong schema); code mở rộng thêm Processing/Completed |
| InvoiceNumber / VatRate / VatAmount / PaymentMethod | |
| OrganizationID | B2B nullable FK → organizations |
| SourceCPRID | B2B nullable FK → customer_purchase_requests |
| WarehouseID / CreatedByUserID | B2B |

**Relationships**: Ứng dụng thực tế hỗ trợ Order nhiều sản phẩm thông qua CPR convert sinh **nhiều orders** (mỗi dòng → 1 order) — nên không phải 1 order nhiều dòng, mà CPR convert tạo nhiều order rows.

**Status**: Implemented (CRUD + PATCH status + stock deduction + ledger).

### 5.9 Sequence tables

- `order_id_sequence` (id=TINYINT PK, next_value INT) — sinh OrderID tuần tự.
- `entity_id_sequence` (entity VARCHAR PK, next_value INT) — sinh PR/PO/GRN/CPR/INV/TXN/ADJ/ST.

### 5.10 Token blacklist

**Table `token_blacklist`** — schema.sql + init trong app.py: jti VARCHAR(64) PK, RevokedAt.

**Status**: Implemented (logout + kiểm tra token blacklisted).

### 5.11 B2B procurement: PR / PO / GRN

- **`purchase_requisitions`** (PRID PK, ProductID nullable FK, Quantity, RequestedBy, Status, Reason, WarehouseID, OrganizationID, CreatedByUserID, ApprovedBy/At, CreatedAt) — multiline Items ở bảng `purchase_requisition_items` (PRID, LineNo PK, ProductID FK, Quantity). File: schema.sql + migration.
- **`purchase_orders`** (POID PK, PRID nullable FK, SupplierID FK, ProductID nullable FK, Quantity, UnitPrice, TotalAmount, Status, OrderDate, ExpectedDate, WarehouseID, TaxAmount, ShippingFee, Notes, SentAt/CompletedAt, CreatedByUserID, CreatedAt) — multiline Items ở `purchase_order_items` (POID, LineNo PK, ProductID FK, Quantity, UnitPrice, LineTotal, ReceivedQuantity). File: schema.sql + migration.
- **`goods_receipt_notes`** (GRNID PK, POID FK, WarehouseID FK, ReceivedBy, ReceivedAt, Notes, Status) — multiline Items ở `goods_receipt_items` (GRNID, LineNo PK, ProductID FK, QuantityReceived).
- **`customer_purchase_requests`** (CPRID PK, OrganizationID FK, CustomerID FK, RequestedByUserID FK, RequestedByName, Status, Note, RejectReason, TotalEstimated, ApprovedByName/At, ConvertedAt, CreatedAt/UpdatedAt) — multiline Items ở `customer_purchase_request_items` (CPRID, LineNo PK, ProductID FK, Quantity, UnitPrice).
- **`return_orders`** (ReturnID PK, OriginalOrderID FK, ProductID FK, Quantity, Reason, Status, RefundAmount, CreatedAt, ReviewedBy/At, ReceivedBy/At, RefundStatus, OrganizationID) — single-line return (không bảng return_items).
- **`stocktake_sessions`** (SessionID PK, WarehouseID FK, CreatedBy, Status, CreatedAt, CompletedBy/At) — items ở `stocktake_items` (SessionID, ProductID PK, SystemQuantity, ActualQuantity, Difference).

**Status**: Implemented (PR/PO/GRN/GRN partial receipt, CPR, return, stocktake đều có route + logic).

### 5.12 Mối quan hệ tổng hợp (ER ngắn)

```
supplier 1 ──< product (SupplierID)   (ProductID = SKU)
product 1 ──< inventory (ProductID) ── warehouse (WarehouseID)
orders N ──< customer (CustomerID)
orders N ──> organizations? (OrganizationID nullable)
orders N ──< return_orders (OriginalOrderID)
customer N ──< user (CustomerID nullable)
organizations 1 ──< user (OrganizationID nullable)
customer 1 ──< customer_purchase_requests (CustomerID)
organizations 1 ──< customer_purchase_requests (OrganizationID)
customer_purchase_requests 1 ──< customer_purchase_request_items (CPRID)
customer_purchase_requests 1 ──< orders (SourceCPRID nullable)
purchase_requisitions 1 ──< purchase_requisition_items (PRID)
purchase_orders 1 ──< purchase_order_items (POID)
purchase_orders 1 ──< goods_receipt_notes (POID)
supplier 1 ──< purchase_orders (SupplierID)
goods_receipt_notes 1 ──< goods_receipt_items (GRNID)
stocktake_sessions 1 ──< stocktake_items (SessionID)
inventory (InventoryID) ──< inventory_adjustments
inventory (InventoryID) ──< inventory_transactions
product (ProductID) ──< inventory_transactions
warehouse (WarehouseID) ──< inventory_transactions
```

---

## 6. Module Inventory

Dựa trên source code thực tế, sau đây là các module:

| Module | File backend | File frontend | APIs | Status |
|---|---|---|---|---|
| Auth | app.py (auth_login/customer-login/me/logout) | App.js (LoginPage, CustomerPortal, auth client) | /auth/login/me/customer-login/logout | Implemented/Verified |
| Supplier | app.py (suppliers CRUD) | App.js Suppliers | GET/POST /suppliers, PUT/DELETE /suppliers/<id> | Implemented |
| Product | app.py (products CRUD) | App.js Products | GET/POST /products, PUT/DELETE /products/<id> | Implemented |
| Warehouse | app.py (warehouses CRUD) | App.js Warehouses | GET/POST /warehouses, PUT/DELETE /warehouses/<id> | Implemented |
| Inventory | app.py (inventory CRUD + adjust + transactions) | App.js Inventory + Ledger | GET/POST/PUT/DELETE /inventory, /inventory/adjust, /inventory/transactions | Implemented/Verified |
| Customer | app.py (customers CRUD) | App.js Customers | GET/POST /customers, PUT/DELETE /customers/<id> | Implemented |
| Organization (B2B) | app.py (organizations + members) | App.js Organizations, OrgProfile, OrgMembers, header | GET/POST /organizations, /organizations/me, PUT /organizations/<id>, members | Implemented/Verified |
| Order (Sales) | app.py (orders CRUD + status) | App.js Orders + InvoiceModal | GET/POST/PUT/DELETE /orders, PATCH /orders/<oid>/status | Implemented/Verified |
| CPR → SO (B2B) | app.py (customer_purchase_requests) | App.js CustomerRequests, OrgCatalog, OrgRequests | GET/POST /customer-purchase-requests, .../<cprid>, .../status, .../convert | Implemented/Verified (smoke test) |
| Procurement PR/PO/GRN | app.py (purchase_requisitions, purchase_orders, receipts, receive legacy) | App.js PurchaseRequisitions, PurchaseOrders | GET/POST /purchase-requisitions, .../<prid>/status, GET/POST /purchase-orders, .../receipts, .../receive, .../status | Implemented/Verified (smoke test) |
| Return/Refund | app.py (returns) | App.js Returns | GET/POST /returns, PATCH /returns/<rid>/status, POST /returns/<rid>/receive | Implemented/Verified (smoke test) |
| Stocktake | app.py (stocktake_sessions) | App.js Stocktake | GET/POST /stocktake-sessions, GET /<sid>, PATCH /<sid>/items, PATCH /<sid>/complete | Implemented/Verified (smoke test) |
| Dashboard | app.py (dashboard summary + org) | App.js Dashboard + OrgDashboard | GET /dashboard/summary, /dashboard/org | Implemented/Verified |
| Excel Export | CSVLink frontend (react-csv), không backend export | App.js Orders | UI dùng react-csv | Partially Implemented (CSV, không .xlsx file) |
| Supplier Rating (self-input) | app.py (Rating/OnTimeRate CRUD) | App.js Suppliers (StarRating) | rating manual | Partially Implemented (không tính tự động) |

**Các module còn thiếu trong source**: Vendor/Partner portal, Reservation/Holding stock,
SKU/MOQ/Packaging, Inventory valuation method (FIFO/avg), Reorder point automation,
Barcode/QR scanning, Payment integration, Email/Notification, Audit trail chi tiết administración,
Document attachments, Multi-currency.

---

## 7. API Endpoint Map

File khai báo: `backend/app.py`. Method/Route/Handler/description ngắn.

### 7.1 Auth

| Method | Route | Handler | Auth/Authz | Thu nhận | Response | Lỗi |
|---|---|---|---|---|---|---|
| POST | /api/auth/login | auth_login | public (5 req/phút) | username, password | access_token, role, customer_id, organization_id, full_name, organization | 400, 401, 403 |
| POST | /api/auth/customer-login | auth_customer_login | public | customer_id, password | access_token, customer | 400, 401 |
| POST | /api/auth/logout | auth_logout | client cần token | — | message | 400, 401, 500 |
| GET | /api/auth/me | auth_me | đã đăng nhập | — | profile (user + organization join) | 401, 404 |

### 7.2 Organizations & Members

| Method | Route | Handler | Authz | Thu nhận | Response |
|---|---|---|---|---|---|
| GET | /api/organizations | get_organizations | admin | — | list (CustomerID, MemberCount, CPRCount) |
| POST | /api/organizations | add_organization | admin | ORG_FIELDS + OrganizationID, CustomerID | OrganizationID |
| GET | /api/organizations/me | get_my_organization | org roles | — | org + CustomerID, MemberCount |
| PUT | /api/organizations/<oid> | update_organization | admin hoặc org_manager (chỉ sửa 4 trường liên hệ cho manager) | ORC_FIELDS (whitelisted) | message |
| GET | /api/organizations/members | get_org_members | org roles | — | list user của org |
| POST | /api/organizations/members | add_org_member | org_manager | Username, Password, FullName, Position, Email | Username, Role |
| PUT | /api/organizations/members/<username> | update_org_member | org_manager | FullName/Position/Email/Status/Password | message |

### 7.3 Customer Purchase Request (CPR → SO)

| Method | Route | Handler | Authz | Thu nhận | Response |
|---|---|---|---|---|---|
| GET | /api/customer-purchase-requests | get_customer_purchase_requests | admin + ORG_ALL_ROLES | — | list (visibility filter theo org/customer) |
| POST | /api/customer-purchase-requests | add_customer_purchase_request | ORG_ALL_ROLES | Items[], Note | CPRID, TotalEstimated, ItemCount |
| GET | /api/customer-purchase-requests/<cprid> | get_customer_purchase_request | admin + ORG_ALL_ROLES | — | CPR + Items + ConvertedOrders |
| PATCH | /api/customer-purchase-requests/<cprid>/status | update_customer_purchase_request_status | admin (duyệt/từ chối), org_manager/customer (hủy) | Status, RejectReason | message |
| POST | /api/customer-purchase-requests/<cprid>/convert | convert_customer_purchase_request | admin | — | OrderIDs |

### 7.4 Suppliers

| Method | Route | Handler | Authz |
|---|---|---|---|
| GET | /api/suppliers | get_suppliers | public (đã login) |
| POST | /api/suppliers | add_supplier | admin |
| PUT | /api/suppliers/<sid> | update_supplier | admin |
| DELETE | /api/suppliers/<sid> | delete_supplier | admin |

### 7.5 Products

| Method | Route | Authz |
|---|---|---|
| GET | /api/products | public (đã login) |
| POST | /api/products | admin |
| PUT | /api/products/<pid> | admin |
| DELETE | /api/products/<pid> | admin |

### 7.6 Warehouse

| Method | Route | Authz |
|---|---|---|
| GET | /api/warehouses | public (đã login) |
| POST | /api/warehouses | admin |
| PUT | /api/warehouses/<wid> | admin |
| DELETE | /api/warehouses/<wid> | admin |

### 7.7 Inventory

| Method | Route | Authz |
|---|---|---|
| GET | /api/inventory | public (đã login) |
| POST | /api/inventory | admin |
| PUT | /api/inventory/<iid> | admin |
| DELETE | /api/inventory/<iid> | admin |
| POST | /api/inventory/adjust | admin |
| GET | /api/inventory/transactions | admin |

### 7.8 Customers

| Method | Route | Authz |
|---|---|---|
| GET | /api/customers | admin |
| POST | /api/customers | admin |
| PUT | /api/customers/<cid> | admin hoặc customer (sửa SĐT/Địa chỉ của chính mình) |
| DELETE | /api/customers/<cid> | admin |

### 7.9 Orders (Sales)

| Method | Route | Authz | Ghi chú |
|---|---|---|---|
| GET | /api/orders | admin + org (danh sách tổ chức) + customer (đơn của mình) | visibility filter trong query |
| POST | /api/orders | admin + org + customer | admin sinh OrderID, org/customer sinh tự động; order_organization_id từ JWT |
| PUT | /api/orders/<oid> | admin | không cho phép cập nhật Status tại đây (chuyển sang proses duyệt) |
| DELETE | /api/orders/<oid> | admin | chỉ xóa đơn Pending |
| PATCH | /api/orders/<oid>/status | admin (duyệt) + org/customer (hủy đơn của mình) | transition matrix; chuyển Accepted → trừ kho + ledger |

### 7.10 Purchase Requisitions (PR)

| Method | Route | Authz |
|---|---|---|
| GET | /api/purchase-requisitions | admin |
| POST | /api/purchase-requisitions | admin |
| PATCH | /api/purchase-requisitions/<prid>/status | admin |

### 7.11 Purchase Orders (PO) & GRN

| Method | Route | Authz | Ghi chú |
|---|---|---|---|
| GET | /api/purchase-orders | admin | kèm Items, ReceivedQuantity |
| POST | /api/purchase-orders | admin | hỗ trợ PRID (tạo từ PR đã duyệt) hoặc Items trực tiếp |
| GET | /api/purchase-orders/<poid>/receipts | admin | list GRN + Items |
| POST | /api/purchase-orders/<poid>/receipts | admin | tạo GRN, nhận từng phần (Partial Receipt), cập nhật ReceivedQuantity, status PO |
| PATCH | /api/purchase-orders/<poid>/receive | admin | legacy: nhận toàn bộ phần còn lại trong 1 GRN (giữ cho UI cũ) |
| PATCH | /api/purchase-orders/<poid>/status | admin | Sent (từ Ordered), Completed (từ Received), Cancelled |

### 7.12 Returns

| Method | Route | Authz | Ghi chú |
|---|---|---|---|
| GET | /api/returns | admin + org (đơn của tổ chức) + customer (đơn của mình) | visibility filter |
| POST | /api/returns | admin + org + customer | chặn vượt số lượng đơn gốc; chặn tổng đã yêu cầu |
| PATCH | /api/returns/<rid>/status | admin | Approved/Từ chối; Approval tính RefundAmount, chưa cộng kho |
| POST | /api/returns/<rid>/receive | admin | nhận hàng trả → cộng kho + ledger CustomerReturn + RefundStatus Completed |

### 7.13 Stocktake

| Method | Route | Authz | Ghi chú |
|---|---|---|---|
| GET | /api/stocktake-sessions | admin | kèm Items |
| POST | /api/stocktake-sessions | admin | tạo phiên, nạp toàn bộ sản phẩm tồn kho |
| GET | /api/stocktake-sessions/<sid> | admin | session + items |
| PATCH | /api/stocktake-sessions/<sid>/items | admin | ghi nhận ActualQuantity, chuyển Draft → In_Progress |
| PATCH | /api/stocktake-sessions/<sid>/complete | admin | điều chỉnh kho + ledger StocktakeAdjustment, chuyển Completed |

### 7.14 Dashboard

| Method | Route | Authz | Ghi chú |
|---|---|---|---|
| GET | /api/dashboard/summary | admin | totals, inventoryByCategory (tổng hợp theo Category, không lặp tên product), goodsFlow (nhập/xuất theo tháng), topSuppliers, monthlyRevenue, lowStockItems, recentTransactions |
| GET | /api/dashboard/org | org roles | organization + totals (PendingRequests, ApprovedRequests, TotalOrders, TotalSpend, ActiveOrders, PendingReturns) + recent lists |

---

## 8. Important Function Index

Source: `backend/app.py` (dòng tham chiếu theo source đang có). Một số hàm helper.

### 8.1 Authentication & JWT

| Tên hàm | File:line | Mô tả |
|---|---|---|
| check_if_token_revoked | app.py:45 | Load jwt.payload.jti, kiểm tra token_blacklist DB + in-memory _BLACKLISTED_JTIS; fail-closed nếu lỗi |
| init_blacklist_table | app.py:67 | CREATE TABLE IF NOT EXISTS token_blacklist, đọc jti hiện có vào memory |
| require_jwt | app.py:145 | @app.before_request, except login/customer-login → verify_jwt_in_request; fail-closed → 401 |
| admin_required | app.py:160 | fail-closed: claims.role == 'admin' → None; else 403 |
| role_required | app.py:182 | fail-closed: role ∈ roles → None; else 403 |
| current_identity | app.py:194 | trả JWT subject (sub) truncated 50 ký tự — dùng làm performed_by/audit |
| auth_login | app.py:380 | bcrypt check + dummy hash timing protection; sinh JWT với role/customer_id/organization_id/full_name claims; trả organization nếu có |
| auth_customer_login | app.py:460 | tìm user CustomerID + Role='customer'; bcrypt dummy timing; trả customer record |
| auth_logout | app.py:493 | lấy jti, thêm vào blacklist DB + memory |
| auth_me | app.py:435 | join user + organizations, trả profile |

### 8.2 RBAC helpers

| Tên hàm | Mô tả |
|---|---|
| cpr_visibility_filter | trả SQL WHERE theo role (admin: không filter; org_roles: OrganizationID; customer: CustomerID) — dùng cho list CPR/detail CPR |

### 8.3 Serialization & helpers

| Tên hàm | Mô tả |
|---|---|
| json_safe | recursive convert Decimal/date/datetime → JSON-safe |
| parse_iso_date | validate YYYY-MM-DD |
| extract_whitelisted_fields | chống mass assignment: chỉ giữ allowed_fields, reject extra if True |

### 8.4 Sequence & locking

| Tên hàm | Mô tả |
|---|---|
| next_order_id | row-lock order_id_sequence.id=1, LAST_INSERT_ID(next_value+1), trả ORD%03d |
| next_entity_id | entity_id_sequence INSERT IGNORE + UPDATE row-lock, trả PREFIX%03d |
| lock_inventory_for_product | lock hàng tồn kho ưu tiên W001, sau đó kho nhiều tồn nhất |
| lock_or_create_inventory | lock tồn kho; nếu không có thì tạo dòng tồn 0 (dùng trong stock_in) |

### 8.5 Inventory + ledger

| Tên hàm | Mô tả |
|---|---|
| write_inventory_transaction | INSERT inventory_transactions (TXN%03d) — ledger mọi biến động |
| write_inventory_adjustment | INSERT inventory_adjustments (ADJ%03d) — lịch sử điều chỉnh nhanh |
| stock_in | cộng tồn (lock_or_create_inventory) + ghi adjustment + ledger — dùng trong GRN/nhận hàng/trả hàng |

### 8.6 Business handlers (chọn lọc)

| Tên handler | Mô tả |
|---|---|
| add_customer_purchase_request | multi-line Items, tính TotalEstimated theo UnitPrice product × Quantity, xác định OrganizationID/CustomerID từ JWT, insert CPR + items |
| convert_customer_purchase_request | CPR Approved → insert nhiều orders (mỗi item 1 order) Status Pending, Updated CPR ConvertedAt — chống tạo trùng nếu đã Converted |
| update_customer_purchase_request_status | approval flow: chỉ duyệt Submitted/Approved, chặn trạng thái cuối, chặn org chỉ được hủy |
| add_order | xác định customer_id/organization_id từ JWT; admin sinh OrderID hoặc client gửi; bill server-side (không tin client Bill cho org/customer) |
| update_order_status | Accepted → trừ kho (dùng FOR UPDATE inventory, trải qua nhiều kho nếu cần,使う – dùng Hàm FOR UPDATE sản phẩm, trừ bớt từng kho, ghi ledger SalesIssue), chặn sell vượt tồn (409) |
| add_purchase_order | từ PRID (Approved) → lấy items multiline → insert PO + PO items, chuyển PR Converted; hoặc Items trực tiếp |
| create_goods_receipt | GRN multiline Partial Receipt: insert goods_receipt_notes + items, cập nhật purchase_order_items.ReceivedQuantity, status PO → Partially_Received/Received, stock_in từng line |
| receive_purchase_order (legacy) | nhận toàn bộ dòng còn lại trong 1 GRN (giữ cho UI cũ) |
| update_purchase_order_status | Sent/Completed/Cancelled – Completed chỉ được từ Received; hủy chỉ khi chưa nhận hàng |
| add_return_order | chặn vượt số lượng đơn gốc và tổng đã yêu cầu, insert return_orders Pending |
| update_return_status | Approved → tính RefundAmount = (Bill/Quantity) × Quantity trả, kiểm tra tổng đã duyệt, chưa cộng kho |
| receive_return_order | chỉ nhận khi Approved, stock_in (CustomerReturn), RefundStatus Completed |
| create_stocktake_session | tạo session, nạp toàn bộ sản phẩm có tồn kho tại kho |
| update_stocktake_items | ghi ActualQuantity, chuyển Draft → In_Progress |
| complete_stocktake_session | điều chỉnh kho khi có chênh lệch, ghi ledger StocktakeAdjustment, chuyển Completed |
| get_dashboard_summary | query aggregate: totals, inventoryByCategory (GROUP BY p.Category), goodsFlow (GROUP BY tháng), topSuppliers, monthlyRevenue |
| get_org_dashboard | query theo organization_id trong JWT |

---

## 9. Business Flow Tracing

### Flow 1: Authentication

```
LoginPage (App.js:721) → fetch('/api/auth/login', {username,password}) (App.js: authHeaders)
  → auth_login (app.py:380)
     - bcrypt.checkpw(password, passwordHash) (có dummy hash để chống timing)
     - create_access_token(identity=u.Username, additional_claims={role, customer_id, organization_id, full_name})
     - trả access_token + organization (nếu user có OrganizationID)
  → localStorage.setItem("token", access_token)
  → setAuth("app", {...}) (App.js: setAuth) → localStorage.setItem("auth", JSON.stringify(auth))
  → handleLogin(authUser) → setUser + setPage + setScreen("app")
```

Sau login, mọi request API gửi `Authorization: Bearer <token>` (authHeaders trong App.js).
`require_jwt` (app.py:145) → `verify_jwt_in_request()` cho tất cả /api/* (trừ login/customer-login).
`check_if_token_revoked` kiểm tra blacklist.

### Flow 2: Product Management

```
Products (App.js:1634) → apiFetch('/products') + apiFetch('/suppliers')
  → get_products (app.py:1251) / add_product (app.py:1261) / update_product (app.py:1282) / delete_product (app.py:1316)
  → SELECT/INSERT/UPDATE/DELETE product (schema.sql product table)
  → trả JSON (json_safe)
```

### Flow 3: Order Management (Sales)

Customer/org tạo đơn:
```
Orders (App.js:2105) → apiPost('/orders', {...}) (App.js: save)
  → add_order (app.py:1746)
     - xác định customer_id (từ JWT customer_id, hoặc org → find_org_customer_id), organization_id từ JWT
     - sinh OrderID (next_order_id) hoặc client gửi (admin)
     - bill = UnitPrice × Quantity (client không quan tầm bill cho org/customer)
     - INSERT orders (Status Pending, VatRate 10 mặc định)
  → trả OrderID
Admin duyệt:
  → API PATCH /orders/<oid>/status {Status: "Accepted"} (App.js: updateStatus)
  → update_order_status (app.py:2005)
     - transaction + SELECT ... FOR UPDATE orders
     - chặn customer/org chỉ được hủy (Cancele)
     - chuyển Accepted → trừ kho:
        SELECT InventoryID, QuantityAvailable, WarehouseID FROM inventory WHERE ProductID=%s ... FOR UPDATE
        trải qua nhiều kho (hoặc kho có tồn), UPDATE inventory SET QuantityAvailable = QuantityAvailable - take WHERE ... AND QuantityAvailable >= take
        viết ledger SalesIssue (write_inventory_transaction)
     - nếu không đủ tồn → 409
  → trả OrderID, Status
```

### Flow 4: Inventory Management (đọc + điều chỉnh)

```
Inventory (App.js:1835) → apiFetch('/inventory') → get_inventory (app.py:1414) → SELECT inventory
/api/inventory/transactions → get_inventory_transactions (app.py:1560) → query ledger (filter product_id/warehouse_id/transaction_type/reference_id, limit)
POST /inventory/adjust → adjust_inventory (app.py:1493)
   - kiểm tra Reason ∈ {'Kiểm kê', 'Hàng hỏng', 'Nhập thêm', 'Xuất kho'}
   - transaction + SELECT ... FOR UPDATE inventory → UPDATE QuantityAvailable → ghi adjustment + ledger ManualAdjustment
```

### Flow 5: Stock Deduction (Order Approval → trừ kho)

Đã mô tả trong Flow 3 phần Accept. Điểm then chốt:
- Transaction bắt đầu (app.py:2060 `conn.start_transaction()`).
- Lock hàng hóa: `SELECT InventoryID, QuantityAvailable, WarehouseID FROM inventory WHERE ProductID=%s ORDER BY QuantityAvailable DESC FOR UPDATE` (app.py:2070).
- Tính tổng tồn `total_available`; nếu `< need → 409`.
- Đối với mỗi kho, cập nhật `QuantityAvailable - take` với điều kiện `QuantityAvailable >= take`; nếu rowcount=0 → rollback 409 (chống race).
- Ghi ledger `SalesIssue` (write_inventory_transaction).
- Nếu hết hàng cần → rollback 409.
- Cuối: `UPDATE orders SET Status = 'Accepted'` + commit.

### Flow 6: Procurement (PR → PO → GRN)

Tạo PR (admin):
```
PurchaseRequisitions (App.js:2607) → apiPost('/purchase-requisitions', {Items, Reason, WarehouseID})
  → add_purchase_requisition (app.py:2161) → PRID, Status Pending_Approval, insert purchase_requisition_items
Admin duyệt PR:
  → apiPatch('/purchase-requisitions/<prid>/status', {Status:'Approved'})
  → update_purchase_requisition_status (app.py:2248) → UPDATE Status Approved, ApprovedBy, ApprovedAt
Tạo PO từ PR:
  PurchaseOrders (App.js:2376) → apiPost('/purchase-orders', {PRID, SupplierID, ...})
    → add_purchase_order (app.py:2334)
       - nếu PRID → lấy items multiline từ purchase_requisition_items, chuyển PR Converted
       - insert purchase_orders + purchase_order_items, Status Ordered
       - khôông cộng kho
Nhận hàng (GRN):
  PurchaseOrders → apiPost('/purchase-orders/<poid>/receipts', {Items:[{ProductID, QuantityReceived}]})
    → create_goods_receipt (app.py:2535)
      - transaction + FOR UPDATE purchase_orders + FOR UPDATE purchase_order_items
      - tính remaining_by_product, chặn vượt
      - insert goods_receipt_notes + goods_receipt_items
      - cập nhật ReceivedQuantity
      - stock_in (GoodsReceipt) cho mỗi line
      - cập nhật status PO (Partially_Received / Received)
      - trả GRNID, Status, Lines
Nhận lại (idempotent): nếu đã Received/Completed → 409; nếu gọi lại khi chưa đủ → nhận phần còn lại.
Legacy receive: PATCH /purchase-orders/<poid>/receive (app.py:2689) nhận toàn bộ phần còn lại.
```

### Flow 7: Return & Refund

Khách/org tạo yêu cầu:
```
Returns (App.js:2811) → apiPost('/returns', {OriginalOrderID, Quantity, Reason})
  → add_return_order (app.py:2876)
     - transaction + FOR UPDATE orders → chặn vượt số lượng đơn gốc và tổng đã yêu cầu trả
     - insert return_orders Status Pending
Admin duyệt:
  → apiPatch('/returns/<rid>/status', {Status:'Approved'})
    → update_return_status (app.py:3033)
       - không cộng kho; chỉ tính RefundAmount = (Bill/Quantity đơn gốc) × Quantity trả
       - RefundStatus Pending
Admin nhận hàng trả:
  → apiPost('/returns/<rid>/receive', {WarehouseID})
    → receive_return_order (app.py:3107)
       - chỉ khi Status Approved → stock_in (CustomerReturn) + RefundStatus Completed + Status Received
       - gọi lại idempotent (đã Received → trả message, không cộng kho lần hai)
```

### Flow 8: Stocktake

```
Stocktake (App.js:2941) → apiPost('/stocktake-sessions', {WarehouseID})
  → create_stocktake_session (app.py:3125) → nạp toàn bộ sản phẩm tồn kho tại kho, insert stocktake_items (SystemQuantity)
Ghi nhận thực tế:
  → apiPatch('/stocktake-sessions/<sid>/items', {Items:[{ProductID, ActualQuantity}]})
    → update_stocktake_items (app.py:3213) → ghi ActualQuantity, chuyển Draft → In_Progress
Hoàn tất:
  → apiPatch('/stocktake-sessions/<sid>/complete')
    → complete_stocktake_session (app.py:3279) → điều chỉnh kho + ledger StocktakeAdjustment, chuyển Completed
```

### Flow 9: Supplier Management

```
Suppliers (App.js:1533) → CRUD
  → get_suppliers/add_supplier/update_supplier/delete_supplier (app.py:1157-1232)
Supplier rating do client nhập thủ công (Rating 1-5, OnTimeRate 0-100) — không có tính tự động
```

### Flow 10: Reporting / Dashboard

```
Dashboard (App.js:1297) → apiFetch('/dashboard/summary') (sau đó fetch thêm suppliers/products/...)
  → get_dashboard_summary (app.py:3364)
     - scalar query nhiều chỉ số
     - inventoryByCategory = SELECT p.Category, SUM(QuantityAvailable), SUM(QuantityAvailable*UnitPrice) GROUP BY p.Category
     - goodsFlow = SELECT tháng, SUM(in) + SUM(out) GROUP BY tháng
     - topSuppliers = SELECT supplier JOIN purchase_orders GROUP BY supplier ORDER BY PurchaseValue DESC LIMIT 5
     - monthlyRevenue = SELECT tháng, SUM(Bill) GROUP BY tháng
     - trả JSON → frontend vẽ chart Recharts (Pie/Bar)
OrgDashboard (App.js:3123) → apiFetch('/dashboard/org') → get_org_dashboard (app.py:3483) → query theo organization_id trong JWT
```

Export Excel/Csv:
```
Orders (App.js) → CSVLink (react-csv) với data = filtered.map(...csvRows) + headers csvHeaders
  → frontend export CSV (UTF-8 BOM) không phải file .xlsx backend
Tiện ích tương tự có thể dùng ở các màn hình khác nếu có CSVLink, nhưng source chỉ thấy trên Orders
```

---

## 10. Authentication & Authorization

### 10.1 Auth mechanism (đã xác minh trong source)

- JWT HS256, `JWT_SECRET_KEY` từ env (app.py:18 check >=32 ký tự, app.py:21 `JWT_DECODE_ALGORITHMS` = ["HS256"] – white-list decode algorithms, chặn alg=none).
- Token sinh bởi `create_access_token` với claims: role, customer_id, organization_id, full_name (app.py:380, 460). JTI có trong payload (sử dụng trong logout).
- Lưu token client: localStorage `token`.
- Token blacklist: `token_blacklist` DB + memory `_BLACKLISTED_JTIS`; `check_if_token_revoked` load jti + kiểm tra.
- Logout: `POST /api/auth/logout` (app.py:493) → thêm jti vào blacklist.
- Middlware authentication: `@app.before_request` `require_jwt` (app.py:145) → fail-closed: mọi /api/* cần token (trừ login/customer-login). Nếu verify lỗi → 401.

### 10.2 Authorization

- Admin: `admin_required()` (app.py:160).
- Role-based: `role_required(*roles)` (app.py:182) — dùng cho org routes, CPR, dashboard org.
- Org roles: `ORG_ROLES = ('org_manager','org_staff')`, `ORG_ALL_ROLES` thêm customer (app.py:178).
- Boundary forcing (organization/customer isolation):
  - CPR list/detail: `cpr_visibility_filter` (app.py:841) WHERE theo organization_id (org) hoặc customer_id (customer).
  - Orders: GET /orders filter theo organization_id (org) hoặc customer_id (customer) (app.py:1711); PATCH status chỉ cho phép hủy nếu là đơn của chính mình.
  - Returns: visibility filter theo customer_id/org_id (app.py:2860).
  - Organizations: admin CRUD, org_manager chỉ sửa 4 trường liên hệ của tổ chức mình, org_staff không sửa được.
  - OrganizationID **không nhận từ body** — lấy từ JWT (claims.organization_id) hoặc xác định từ customer (find_org_customer_id).
- Mass assignment defense: `extract_whitelisted_fields`reject extra (app.py:294).

### 10.3 Giới hạn

- Không có cơ chế refresh token trong source (chỉ có access token, expiry mặc định của flask-jwt-extended — xem document library).
- Token lưu localStorage — không HttpOnly cookie → tiềm ẩn XSS nếu frontend bị compromised (nhưng đây là Single-file React SPA, năng lực review XSS ngoài phạm vi này).
- Không có 2FA, không có IP allowlist nhiệm vụ.

---

## 11. Security Findings

(Dựa trên source, không test)

| Vấn đề an toàn | Có/Không | File, function | Ghi chú rủi ro |
|---|---|---|---|
| Password hashing (bcrypt cost 12) | Có | app.py: bcrypt.hashpw, auth_login | implement hợp lý |
| JWT signing HS256, secret từ env | Có | app.py: JWT_SECRET_KEY, HS256 | secret không commit |
| Algorithm whitelist decode ["HS256"] | Có | app.py:21 | chặn algorithm confusion |
| JWT blacklist (jti) + fail-closed revocation | Có | app.py:45, 493, 145 | có memory cache, DB fallback |
| Auth middleware @before_request require_jwt | Có | app.py:145 | fail-closed |
| RBAC helper admin_required / role_required | Có | app.py:160, 182 | fail-closed |
| Resource ownership check (CPR/Returns/Orders) | Có | app.py:841, 2860, 2005 | isolation theo org/customer |
| Organization/tenant isolation đểu JWT | Có | app.py: nhiều handler | OrganizationID không từ body |
| SQL parameterization (parameterized query) | Có | app.py: hầu hết cursor.execute(...,(params,)) | không tìm thấy concatenate SQL từ input |
| Input validation (require field, regex, numeric) | Có | app.py: nhiều handler | validate Quantity, Reason, username, password, ISO date, status enum |
| CORS whitelist (không wildcard) | Có | app.py: CORS_ORIGINS = dc parse env, lọc '*' | security CORS |
| Rate limiting (Flask-Limiter) | Có | app.py: limiter, các route @limiter.limit | bảo vệ brute force login | 
| Transaction (conn.start_transaction) | Có | app.py: nhiều handler nghiệp vụ | lưu konsistent |
| Row-level locking (SELECT ... FOR UPDATE) | Có | app.py: nhiều handler (orders, inventory, PR, PO, CPR, return, stocktake) | chống race condition |
| Ledger audit (inventory_transactions) | Có | app.py: write_inventory_transaction | mọi biến động kho ghi ledger |
| Adjustment history (inventory_adjustments) | Có | app.py: write_inventory_adjustment | |
| XSS: frontend xử lý data từ API như plain text trong JSX (React escape cơ bản) | Nhiều UI dùng JSX text → React escape | Tuy nhiên có render HTML string trong InvoiceModal (iframe doc.write/cloneNode) — review kỹ hơn nếu cần | Potential XSS ở nơi render nội dung từ API khi dùng cloneNode/innerHTML — trong App.js InvoiceModal: cloneNode(true) giữ kết xuất DOM, nhưng <script> bị remove; tuy nhiên vẫn có nội dung từ API vào template HTML. Phạm vi review không đi sâu hơn ở đây. |
| Không commit .env (gitignore) | Có | .gitignore | |
| Không có ORM giúp injection-free | Không | — | code query thủ công nhưng parameterize, không join string SQL |

**Không có bằng chứng** về: CSRF token (SPA API-only, không form submit cookie), input sanitization HTML nghiêm ngặt toàn trang, CSP, audit trail admin action chi tiết (ngoài performed_by trên ledger).

---

## 12. Frontend Component Map

Source chính: `frontend/src/App.js`. File này là **single-file SPA**, không có router.

### 12.1 Pages / components (thứ tự trong file)

| Component | Ánh xạ | Chức năng | API |
|---|---|---|---|
| LandingPage | App.js:576 | Landing page, danh sách tính năng, nút đăng nhập → setScreen("login") | — |
| LoginPage | App.js:721 | Form đăng nhập Admin + nút "Cổng khách hàng" → setScreen("customer") | API /auth/login |
| CustomerPortal | App.js:779 | Portal khách lẻ: login C001/C002..., danh sách sản phẩm, đơn hàng của mình, trả hàng, sửa hồ sơ | /auth/customer-login, /products, /orders, /returns, /customers/<cid> |
| Dashboard | App.js:1297 | Admin dashboard: KPI, chart tồn kho, danh mục, sử dụng kho, đơn hàng gần đây, chart thôn kho/một số chart mới (nhập/xuất, doanh thu, top supplier) | /dashboard/summary, /suppliers, /products, /customers, /orders, /inventory, /warehouses |
| Suppliers | App.js:1533 | CRUD nhà cung cấp + Rating/OnTimeRate | /suppliers, PUT/DELETE /suppliers/<id> |
| Products | App.js:1634 | CRUD sản phẩm, gợi ý UnitPrice supplier | /products, PUT/DELETE /products/<id> |
| Warehouses | App.js:1745 | CRUD kho | /warehouses |
| Inventory | App.js:1835 | Danh sách tồn kho + điều chỉnh (adjust) modal | /inventory, /inventory/adjust |
| Customers | App.js:2009 | CRUD khách hàng + CustomerType (Individual/Business) | /customers |
| Orders | App.js:2105 | Danh sách đơn hàng, filter trạng thái/ngày, trapprove/reject, sửa, xóa (Pending), xuất CSV, xem hóa đơn (InvoiceModal) | /orders, PATCH status, PUT/DELETE |
| PurchaseOrders | App.js:2376 | Danh sách PO + tạo PO (single/link PR) + GRN nhận hàng (partial) | /purchase-orders, POST receipts, PATCH status/receive |
| PurchaseRequisitions | App.js:2607 | Danh sách PR + tạo PR + duyệt/từ chối + tạo PO từ PR | /purchase-requisitions, PATCH status |
| Returns | App.js:2811 | Quản lý yêu cầu trả hàng (admin duyệt/nhận hàng trả; org/customer xem/dùng tương ứng) | /returns, PATCH status, POST receive |
| Stocktake | App.js:2941 | Phiên kiểm kê: tạo phiên, nhập ActualQuantity, hoàn tất | /stocktake-sessions |
| OrgDashboard | App.js:3123 | Dashboard tổ chức: KPI, yêu cầu mua gần đây, đơn hàng, trả hàng | /dashboard/org |
| Organizations | App.js:3358 | Admin quản lý organization: list, tạo/sửa modal | /organizations (GET/POST/PUT) |
| CustomerRequests | App.js:3459 | Admin duyệt CPR: list, chi tiết, duyệt/từ chối, convert SO, tạo PR bổ sung | /customer-purchase-requests, PATCH status, POST convert, POST purchase-requisitions |
| OrgProfile | App.js:3654 | Tổ chức xem/sửa (chỉ org_manager sửa 4 trường liên hệ) | /organizations/me, members, PUT /organizations/<id> |
| OrgMembers | App.js:3745 | Quản lý thành viên (org_manager): thêm/sửa/Password/disable | /organizations/members (GET/POST/PUT) |
| OrgCatalog | App.js:3847 | Danh mục B2B: thêm vào yêu cầu mua (cart), ghi chú, gửi CPR | /products, /inventory, POST /customer-purchase-requests |
| OrgRequests | App.js:3992 | Danh sách CPR của tổ chức: chi tiết, hủy (org_manager) | /customer-purchase-requests, PATCH status |

### 12.2 Global helper / state

- API client: `apiFetch`, `apiPost`, `apiPut`, `apiPatch`, `apiDel` (App.js: define fetch wrapper), `request`, `authHeaders`.
- Auth state: localStorage `token`, `auth`; `bootstrapAuth`, `setAuth`, `getAuth`, `clearAuth` (App.js:108+).
- Constant mapping: `CAT_VI`, `STATUS_VI`, `ROLE_VI`, `TXN_VI`, `UNIT_BY_CAT`, `CAT_GRAD`, `CATS` (App.js:209-236).
- Component helper: `GlassCard`, `Card3D`, `GlassInput`, `GlassSelect`, `Label`, `ProfileRow`, `IdBadge`, `StatusBadge`, `StarRating`, `EmptyState`, `PageHeader`, `Modal`, `StatCard`, `TableHeader`, `CSVLink` usage, `ToastContainer`, `SkeletonRow`, `SkeletonCard`, `CustomTooltip`.

### 12.3 Route (không dùng router)

State `screen` ∈ {landing, login, customer, app}. App() render:
- landing → LandingPage
- login → LoginPage
- customer → CustomerPortal
- app → App() với sidebar menu NAV (admin) hoặc NAV_ORG (org) và section rendering từ PAGES map.

### 12.4 Status/role logic

- `ORG_ROLE_IDS = ["org_manager","org_staff"]` (App.js:4149).
- Header context B2B: ứng dụng fetch `/organizations/me` (App.js: useEffect) sau khi đăng nhập org → hiển thị tên tổ chức, MST, mã KH, vai trò.
- Orders component nhận `role` prop → hiển thị "chỉ xem" cho org/ khác admin.

---

## 13. Incomplete Features & Gaps

(Đến thời điểm source hiện tại)

| Vấn đề | Module | Evidence (source) | Severity | Ghi chú |
|---|---|---|---|---|
| Không có bảng category | Product | schema.sql không có bảng category; chỉ có product.Category VARCHAR | Thấp | Dùng string thô, dùng CatVi để hiển thị |
| Supplier rating tự nhập thủ công | Supplier | add_supplier/update_supplier chỉ nhận Rating/OnTimeRate từ client; không có tính từ lịch sử giao hàng | Thấp | Nếu cần tính tự động, phải thêm bảng/log lịch sử |
| Order vẫn 1 sản phẩm/đơn (legacy single-line) | Order | orders schema: ProductID, Quantity (không bảng order_items) — CPR convert sinh many orders thay vì order_items | Trung bình | Tương thích dữ liệu cũ; CPR convert sinh nhiều Order rows; nếu cần order nhiều dòng thật thì cần bảng order_items |
| Không có reservation/holding stock | Inventory | Không có cột ReservedQuantity hay bảng reservation trong schema | Trung bình | Chỉ QuantityAvailable; concurrency bằng FOR UPDATE nhưng không có cơ chế giữ chỗ cho đơn chờ xử lý |
| Không có SKU/MOQ/Packaging thực tế ngoài ProductID | Product | ProductID đóng vai SKU; không có cột MOQ, Packaging | Thấp | UI B2B đề cập "SKU/MOQ nếu có" nhưng source không có |
| Export chỉ CSV (react-csv), không .xlsx file thật | Reporting | App.js dùng CSVLink (react-csv); không tìm thấy backend export file Excel | Thấp/Phần nào | Tùy nghiệp vụ |
| Không có refresh token, logout chỉ blacklist access token | Auth | Không tìm thấy refresh token endpoint/logic | Trung bình | Phụ thuộc expiry JWT, logout chỉ hủy token hiện tại |
| UX: không có bộ lọc nâng cao thống nhất cho mọi danh sách | Frontend | Các danh sách filter khác nhau (Orders filter trạng thái/ngày; CPR status; sản phẩm search) | Thấp | Không phải lỗi, chỉ khác nhau |
| Không có API export dữ liệu nghiệp vụ toàn diện (nói chung) | Backend | Chỉ CSVLink frontend; không có /export endpoint sản xuất file | Thấp | |
| InvoiceModal render HTML từ data (nếu có) | Frontend | InvoiceModal App.js chèn nội dung vào iframe doc; CloneNode(true) giữ DOM nhưng vẫn có chèn content từ API vào template — cần review XSS nếu data không kiểm soát | Thấp (nếu data từ API cố').
| Logout đều blacklist + không có cơ chế rotate secret/key rotation | Auth | Không tìm thấy | Thấp | Phụ thuộc operator |
| Không có cơ chế audit log hành động admin (ngoài ledger kho) | Audit | Ledger chỉ kho; không có bảng audit admin action | Trung bình | Nghiệm vụ audit hành động admin chưa có |
| File monolithic lớn, khó bảo trì, dễ trùng tên function nếu không chú ý | Codebase organization | app.py, App.js lớn | Trung bình | Không phải lỗi nghiệp vụ, nhưng ảnh hưởng bảo trì |

**Không tìm thấy** (theo source): kiểu file modular, service layer, ORM layer, unit/integration test trong repo (chỉ thấy smoke_test_b2b.py là test acceptance thủ công, không phải framework test tự động); file config frontend qua nhiều environment configs; CI/CD pipeline trong repo.

---

## 14. Important Files to Read First

| File | Nội dung chính | Ghi chú |
|---|---|---|
| backend/app.py | Flask app + 63 route + business logic + helpers | Dòng 1-160: cấu hình JWT, blacklist, error handlers, require_jwt, admin_required; 160-380: RBAC helpers, ledger helpers, sequence, mass assignment; 380+: route handlers theo module |
| backend/schema.sql | CREATE DATABASE, bảngschema gốc, seed data | Đọc để biết model nghiệp vụ cốt lõi |
| backend/migration_b2b_v1.sql | Migration thêm bảng/cột B2B | Đọc để biết entity B2B mới (organizations, CPR, PR/PO multiline, GRN, ledger, return B2B, stocktake B2B) |
| backend/seed_b2b_demo.py | Seed demo B2B | Đọc để biết dữ liệu minh họa và sequence đèn |
| backend/db.py | get_connection() từ env | Nhất 4 dòng |
| frontend/src/App.js | Tất cả UI + API client + auth + routes state | Dòng 1-100: API base, auth helper, constants; ~100-420: component helper, InvoiceModal, Landing/Login/CustomerPortal; 420+: Dashboard, Suppliers, Products, Warehouses, Inventory, Customers, Orders, PurchaseOrders, PurchaseRequisitions, Returns, Stocktake, OrgDashboard, Organizations, CustomerRequests, OrgProfile, OrgMembers, OrgCatalog, OrgRequests, NAV/PAGES |
| backend/smoke_test_b2b.py | Test acceptance API | Đọc để biết các luồng nghiệp vụ đã kiểm thử và assertion |

---

## 15. Verification Status and Limitations

### 15.1 Những gì đã xác minh từ source

- Flask 1 app.py, React 19 1 app.js: xác minh bằng đọc file.
- Route 63 endpoint: xác minh bằng grep `@app.route`.
- Bảng DB: xác minh từ schema.sql + migration_b2b_v1.sql.
- Các hàm helper: xác minh bằng đọc function definition trong app.py.
- Auth flow: xác minh auth_login/auth_me/customer-login/logout + require_jwt + check_if_token_revoked.
- RBAC: xác minh admin_required/role_required + visibility filter CPR + ownership check orders/returns.
- Luồng CPR→SO, PR→PO→GRN partial receipt, return receive, stocktake: xác minh bằng đọc handler + helper.
- Export CSV: xác minh dùng CSVLink trong Orders component.
- Supplier rating manual: xác minh add_supplier/update_supplier nhận Rating/OnTimeRate.

### 15.2 Những gì NOT VERIFIED (chỉ đọc source, không chạy)

- Chạy thực tế server/live API không được thực hiện trong phạm vi bản đồ này.
- Không chạy migration, không query DB thật, không xác nhận duplicate constraint thực tế.
- Không test frontend click/traffic, không test browser render.
- Không phân tích bảo mật sâu (XSS, CSRF, CWE cụ thể) — chỉ ghi nhận pattern tìm thấy.
- Không đảm bảo dữ liệu seed thực tế khớp với demo yêu cầu (nếu có seed chạy).

### 15.3 Mối hạn chế của bản đồ

- File monolithic, một số function helper chia sẻ logic → bản đồ ghi tham chiếu file + line, nhưng khi file refactor sau này sẽ khác.
- Line number có thể thay đổi nếu source bị chỉnh sửa sau khi bản đồ tạo.
- Bản đồ mô tả **source hiện tại**, không phải tài liệu yêu cầu.

---

## 16. Module Summary Table

| Module | Frontend Files | Backend Files | Models | APIs | Main Functions | Status |
|---|---|---|---|---|---|---|
| Auth | App.js (LoginPage, CustomerPortal, bootstrapAuth) | app.py (auth_login, auth_me, auth_customer_login, auth_logout) | user, customer, token_blacklist, organizations | /auth/login, /auth/me, /auth/customer-login, /auth/logout | bcrypt check, create_access_token, verify_jwt_in_request, check_if_token_revoked, require_jwt, admin_required, role_required | Implemented/Verified |
| Supplier | App.js Suppliers | app.py get_suppliers/add_supplier/update_supplier/delete_supplier | supplier | GET/POST /suppliers, PUT/DELETE /suppliers/<sid> | Rating/OnTimeRate validation | Implemented |
| Product | App.js Products | app.py get_products/add_product/update_product/delete_product | product | GET/POST /products, PUT/DELETE /products/<pid> | product CRUD, unit price validation | Implemented |
| Warehouse | App.js Warehouses | app.py get_warehouses/add_warehouse/update_warehouse/delete_warehouse | warehouse | GET/POST /warehouses, PUT/DELETE /warehouses/<wid> | warehouse CRUD | Implemented |
| Inventory | App.js Inventory, Ledger | app.py get_inventory/add_inventory/update_inventory/delete_inventory/adjust_inventory/get_inventory_transactions | inventory, inventory_adjustments, inventory_transactions | GET/POST/PUT/DELETE /inventory, /inventory/adjust, /inventory/transactions | lock_or_create_inventory, stock_in, write_inventory_adjustment, write_inventory_transaction | Implemented/Verified |
| Customer | App.js Customers | app.py get_customers/add_customer/update_customer/delete_customer | customer | GET/POST /customers, PUT/DELETE /customers/<cid> | customer CRUD; org/customer ownership | Implemented |
| Organization (B2B) | App.js Organizations, OrgProfile, OrgMembers, header | app.py get_organizations/add_organization/get_my_organization/update_organization/get_org_members/add_org_member/update_org_member | organizations, user, customer | GET/POST /organizations, /organizations/me, PUT /organizations/<oid>, members GET/POST/PUT | org CRUD, member CRUD, org_manager restricted fields | Implemented/Verified |
| Order (Sales) | App.js Orders, InvoiceModal | app.py get_orders/add_order/update_order/delete_order/update_order_status | orders, customer, product, organizations, inventory, inventory_transactions | GET/POST/PUT/DELETE /orders, PATCH /orders/<oid>/status | order CRUD, stock deduction + ledger SalesIssue, ownership filter | Implemented/Verified |
| CPR → SO (B2B) | App.js CustomerRequests, OrgCatalog, OrgRequests | app.py get_customer_purchase_requests/add_customer_purchase_request/get_customer_purchase_request/update_customer_purchase_request_status/convert_customer_purchase_request | customer_purchase_requests, customer_purchase_request_items, orders, organizations, customer, user | GET/POST /customer-purchase-requests, GET/<cprid>, PATCH /<cprid>/status, POST /<cprid>/convert | CPR multi-line, convert nhiều orders, visibility filter, approval flow | Implemented/Verified (smoke test) |
| Procurement (PR/PO/GRN) | App.js PurchaseRequisitions, PurchaseOrders | app.py get_purchase_requisitions/add_purchase_requisition/update_purchase_requisition_status/get_purchase_orders/add_purchase_order/get_purchase_order_receipts/create_goods_receipt/receive_purchase_order/update_purchase_order_status | purchase_requisitions, purchase_requisition_items, purchase_orders, purchase_order_items, goods_receipt_notes, goods_receipt_items, supplier, product, inventory, inventory_transactions | GET/POST /purchase-requisitions, PATCH /<prid>/status, GET/POST /purchase-orders, GET/POST /<poid>/receipts, PATCH /<poid>/receive, PATCH /<poid>/status | multiline PR/PO, GRN partial receipt, ReceivedQuantity update, status PO, legacy receive | Implemented/Verified (smoke test) |
| Return/Refund (B2B) | App.js Returns | app.py get_returns/add_return_order/update_return_status/receive_return_order | return_orders, orders, product, inventory, inventory_transactions | GET/POST /returns, PATCH /<rid>/status, POST /<rid>/receive | return validation (chặn vượt số lượng, tổng đã yêu cầu), approval không cộng kho, receive cộng kho + ledger CustomerReturn | Implemented/Verified (smoke test) |
| Stocktake | App.js Stocktake | app.py get_stocktake_sessions/create_stocktake_session/get_stocktake_session/update_stocktake_items/complete_stocktake_session | stocktake_sessions, stocktake_items, warehouse, inventory, inventory_adjustments, inventory_transactions | GET/POST /stocktake-sessions, GET /<sid>, PATCH /<sid>/items, PATCH /<sid>/complete | tạo phiên nạp tồn, ghi Actual, hoàn tất điều chỉnh + ledger StocktakeAdjustment | Implemented/Verified (smoke test) |
| Dashboard | App.js Dashboard, OrgDashboard | app.py get_dashboard_summary, get_org_dashboard | (aggregate query trên nhiều bảng) | GET /dashboard/summary, /dashboard/org | KPI, inventoryByCategory (GROUP BY category), goodsFlow, topSuppliers, monthlyRevenue | Implemented/Verified |
| Excel Export | App.js Orders (CSVLink) | — | — | UI CSV export | Partially Implemented (CSV) |
| **Supplier Rating tự động** | — | — | — | — | Planned/Not Found (nay manual) |

---

*Kết thúc bản đồ. Báo cáo dựa trên source code thực tế tại ChainSync/; không sửa file nào.*
