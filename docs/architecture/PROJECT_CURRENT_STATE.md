# SupplyChain7VN: hiện trạng dự án

Tài liệu liên quan: [Lỗi và giới hạn đã biết](KNOWN_LIMITATIONS.md) · [Phân tích khoảng cách sản phẩm](PRODUCT_GAP_ANALYSIS.md)

## 0. Phạm vi và cách đọc

| Đối tượng | Bản được audit |
|---|---|
| Backend, schema, CI, cấu hình | `origin/main` `e938201` (bản production) |
| Frontend | `e755bd8` (giao diện mới nhất, nằm trong PR #1, chưa merge). `feat/promise-atp` (chỉ có ở máy cục bộ) trỏ cùng commit này |

**Lưu ý quan trọng:** `e755bd8` **thiếu 4 commit** của `origin/main` (connection pool, `BCRYPT_ROUNDS`, CORS `max_age`), nên `backend/app.py` và `backend/db.py` trên nhánh làm việc khác bản production. Mọi số dòng backend trong bộ tài liệu này là của `e938201`; số dòng frontend là của `e755bd8`.

Không có dịch vụ thật (Render, Vercel, TiDB, GitHub settings) nào được truy cập.

## 1. Công nghệ

| Lớp | Thành phần |
|---|---|
| Backend | Flask, Flask-JWT-Extended, Flask-Limiter, Flask-Cors, mysql-connector (pool 5), bcrypt, gunicorn. Không ORM, không blueprint, không service layer. `requirements.txt` không ghim phiên bản |
| CSDL | Schema `backend/db_v2/schema_v2.sql` (35 bảng, 12 view), viết cho MySQL 8 |
| Frontend | React 19, react-router 7 (`HashRouter`), recharts, react-scripts 5; state cục bộ bằng `useState`, không có store hay query cache |

## 2. Kiến trúc và triển khai

```mermaid
flowchart LR
  U[Trình duyệt] -->|tải SPA| V[Vercel: React CRA]
  U -->|REST JSON + Bearer JWT| R[Render free: Flask/gunicorn]
  R -->|SQL qua TLS| D[(TiDB, theo mô tả dự án)]
  G[GitHub Actions keep-alive, 14 phút] -->|/api/health| R
  C[GitHub Actions: pytest với FakeDB] -.-> R
```

Các điểm **chưa khớp trong repo** (cần chủ dự án xác nhận):
- `DEPLOY_CONFIG.md:12` ghi CSDL là Aiven MySQL 8; TiDB chỉ xuất hiện trong chú thích `backend/db.py`.
- `DEPLOY_CONFIG.md:15` ghi Render đang lấy code từ một repo backend riêng, không phải repo này. Chưa kiểm chứng đã đổi hay chưa.
- Không có `render.yaml`, `Procfile`, `vercel.json` hay phiên bản Python được ghim: không tái tạo được môi trường triển khai từ repo.

## 3. Bản đồ module

**Backend** (`backend/app.py`, khoảng 4450 dòng; `db.py` là pool; `core_utils.py` xử lý tiền Decimal, hoàn tiền, chính sách mật khẩu):

| Dòng | Miền | Dòng | Miền |
|---|---|---|---|
| 1-341 | cấu hình, JWT, CORS, rate limit, kiểm tra phiên | 2256-2384 | khách hàng |
| 343-569 | RBAC, audit, sinh mã (`next_code` 447), sổ kho (`stock_change` 490), whitelist | 2386-2896 | đơn bán, xuất kho, hóa đơn |
| 572-838 | xác thực, audit log | 2898-3091 | yêu cầu mua (PR) |
| 840-1175 | tổ chức, thành viên | 3093-3621 | đơn mua (PO), nhập kho (GRN) |
| 1177-1562 | CPR và chuyển thành đơn bán | 3623-3939 | trả hàng |
| 1564-1985 | nhà cung cấp, sản phẩm, kho | 3941-4194 | kiểm kê |
| 1987-2254 | tồn kho, sổ kho | 4196-4446 | dashboard |

**Frontend** (`frontend/src`):

| Module | Nội dung |
|---|---|
| `App.js` (khoảng 2600 dòng) | toàn bộ 13 trang admin và hóa đơn, chọn trang theo đoạn đầu URL (`App.js:2487-2503`) |
| `pages/public/` | Landing, Login, CustomerPortal (4 tab, không có URL riêng) |
| `pages/org/` | OrgDashboard, OrgProfile, OrgCatalog, OrgRequests, OrgMembers |
| `api/client.js` | fetch + Bearer; không timeout/abort/retry, không xử lý 429 |
| `auth/`, `components/`, `theme/`, `utils/` | phân vai, UI dùng chung, sidebar, token màu và dark mode |

`components/data/LineItemsEditor.js` không được import ở đâu. Bản production (`origin/main`) vẫn là một `App.js` duy nhất khoảng 4500 dòng.

## 4. Mô hình dữ liệu

```mermaid
erDiagram
  customer ||--o{ app_user : employs
  role ||--o{ app_user : types
  customer ||--o{ customer_purchase_request : submits
  customer_purchase_request ||--o{ customer_purchase_request_item : has
  customer_purchase_request |o--o{ sales_order : converts_to
  customer ||--o{ sales_order : places
  sales_order ||--o{ sales_order_item : has
  sales_order ||--o{ sales_shipment : ships
  sales_shipment ||--o{ sales_shipment_item : has
  sales_order ||--o| sales_invoice : bills
  sales_invoice ||--o{ payment : "unused"
  sales_order ||--o{ sales_return : returns
  sales_return ||--o{ sales_return_item : has
  warehouse ||--o{ stock_balance : holds
  product ||--o{ stock_balance : stocked
  product ||--o{ stock_movement : ledger
  warehouse ||--o{ stock_movement : ledger
  supplier ||--o{ supplier_product : sources
  product ||--o{ supplier_product : sourced
  supplier ||--o{ purchase_order : receives
  purchase_requisition ||--o{ purchase_requisition_item : has
  purchase_requisition ||--o{ purchase_order : converts_to
  purchase_order ||--o{ purchase_order_item : has
  purchase_order ||--o{ goods_receipt : received_by
  goods_receipt ||--o{ goods_receipt_item : has
  stocktake_session ||--o{ stocktake_item : counts
```

Bảng khác: `tax_rate`, `unit_of_measure`, `product_category`, `payment_method`, `doc_sequence`, `revoked_token`, `audit_log`, `migration_issue`.

**Chỉ có trong schema (ứng dụng không dùng hoặc dùng một phần):**

| Đối tượng | Tình trạng |
|---|---|
| `payment`, `v_invoice_balance` | NOT IMPLEMENTED |
| `stock_balance.reserved` | NOT IMPLEMENTED (chỉ đọc, không bao giờ ghi) |
| `product.reorder_level`, `product_category.parent_id`, `supplier_product.unit_cost/lead_time_days/supplier_sku` | NOT IMPLEMENTED |
| `v_so_item_fulfilment`, `v_stock_reconciliation`, `v_over_received`, `v_over_returned`, `v_over_shipped`, `v_sod_violations` | NOT IMPLEMENTED trong ứng dụng (một số được test dùng) |
| `migration_issue` | chỉ công cụ migration dùng |
| `sales_shipment`, `sales_shipment_item`, `sales_invoice` | PARTIAL: được tạo khi duyệt đơn, không có API xem hay trạng thái giao |

`sales_shipment.shipped_at` hiện mang nghĩa "trừ kho lúc duyệt đơn", không phải giao hàng thực tế.

## 5. Bản đồ API

Mọi `/api/*` trừ login, customer-login và health đều yêu cầu JWT và kiểm tra lại tài khoản trong DB. A = admin, M = org_manager, S = org_staff, C = customer, * = mọi vai trò.

| Nhóm | Endpoint | Quyền |
|---|---|---|
| Hệ thống | GET `/health` | công khai |
| Auth | POST `/auth/login`, `/auth/customer-login`; GET `/auth/me`; POST `/auth/logout`, `/auth/change-password` | công khai (5/phút) / * |
| Audit | GET `/audit-logs` | A |
| Tổ chức | GET, POST `/organizations`; PUT `/organizations/<id>` | A (M sửa 4 trường của tổ chức mình) |
| | GET `/organizations/me`, `/organizations/members` | M, S |
| | POST, PUT `/organizations/members[/<u>]` | M |
| CPR | GET, POST `/customer-purchase-requests`; GET `/<id>`; PATCH `/<id>/status`; POST `/<id>/convert` | đọc: * (lọc theo tổ chức); tạo: M, S, C; convert: A |
| Danh mục | GET `/suppliers`, `/products`, `/warehouses`, `/inventory` | **\*** (không chặn vai trò) |
| | POST, PUT, DELETE các tài nguyên trên; POST `/inventory/adjust`; GET `/inventory/transactions` | A |
| Khách hàng | GET, POST, DELETE `/customers`; PUT `/customers/<id>` | A (PUT: chủ hồ sơ được sửa SĐT, địa chỉ) |
| Đơn bán | GET `/orders`; POST `/orders`; PUT, DELETE `/orders/<id>`; PATCH `/orders/<id>/status` | đọc: * (lọc); tạo: A, C; sửa/xóa: A; status: A (C, M, S chỉ hủy đơn Pending của mình) |
| Mua hàng | GET, POST `/purchase-requisitions`, `/purchase-orders`; PATCH `.../status`; GET, POST `/purchase-orders/<id>/receipts`; PATCH `/purchase-orders/<id>/receive` | A |
| Trả hàng | GET, POST `/returns`; PATCH `/returns/<id>/status`; POST `/returns/<id>/receive` | tạo: *; duyệt, nhận: A |
| Kiểm kê | GET, POST `/stocktake-sessions`; GET `/<id>`; PATCH `/<id>/items`, `/<id>/complete` | A |
| Dashboard | GET `/dashboard/summary`; `/dashboard/org` | A; M, S |

Không có `GET /orders/<id>` và không có endpoint trả về dòng đơn bán. Không có endpoint ATP.

**Có API nhưng chưa có giao diện:** đổi mật khẩu, audit log, lịch sử GRN, hủy PO, tạo PO nhiều dòng/ngày dự kiến/phí vận chuyển, xóa kho, chuyển đơn bán sang Processing/Completed/Cancelled (admin), admin tạo đơn, tổ chức tạo phiếu trả.

## 6. Quy trình nghiệp vụ và chuyển trạng thái thực sự được cưỡng chế

Chỉ cưỡng chế ở tầng ứng dụng.

| Chứng từ | Chuyển trạng thái | Tác dụng phụ và ghi chú |
|---|---|---|
| CPR | Draft → Submitted (M) → Approved/Rejected (A, từ chối cần lý do) → Converted (A). Draft/Submitted → Cancelled | Convert tạo một đơn Pending với giá chụp lúc yêu cầu, VAT hiện hành. Approved chỉ còn lối ra là convert |
| Đơn bán | Pending → Accepted/Rejected/Cancelled; Accepted → Processing/Completed/Cancelled; Processing → Completed/Cancelled (`app.py:2836-2843`) | Accept: trừ kho ngay (có thể tách kho), tạo shipment và hóa đơn. Hủy sau Accept (chỉ A) hoàn kho theo sổ, hủy hóa đơn. Processing, Completed không có tác dụng phụ |
| PR | Pending_Approval → Approved/Rejected/Cancelled; Approved → Converted | Draft không bao giờ được tạo |
| PO | Ordered → Sent → Partially_Received → Received. Cancelled chỉ khi chưa nhận gì | Không có bước duyệt; "Completed" không làm gì |
| GRN | Posted | Chặn nhận vượt; cộng kho qua sổ. Không đảo phiếu |
| Trả hàng | Pending → Approved/Rejected → Received | Chỉ cho đơn Completed. Nhận hàng: nhập lại kho và tự đặt `refund_status='Refunded'` (API hiển thị "Completed", `app.py:3631,3911`), không có giao dịch tiền |
| Kiểm kê | Draft → In_Progress → Completed | Sinh bút toán điều chỉnh. Không hủy được |

Đơn Pending **không giữ hàng**; thiếu hàng chỉ bị phát hiện lúc duyệt (kiểm tra tồn ở giao diện khách chỉ là phía client).

## 7. Vai trò và quyền

| Năng lực | admin | org_manager | org_staff | customer |
|---|---|---|---|---|
| Ghi danh mục, kho, mua hàng, kiểm kê | có | - | - | - |
| Đọc sản phẩm, nhà cung cấp, kho, toàn bộ tồn | có | có | có | có |
| Tạo CPR | - | có (Submitted) | có (Draft) | chỉ khi khách loại Business |
| Duyệt nội bộ CPR | - | có | - | - |
| Duyệt, từ chối, convert CPR | có | - | - | - |
| Đặt đơn trực tiếp | có | - | - | có |
| Hủy đơn Pending của mình | có | có | có | có |
| Yêu cầu trả hàng | có | có | có | có |
| Quản lý thành viên | **không có endpoint** | chỉ tạo/sửa staff | - | - |

- Chỉ có một vai trò nội bộ là `admin` (`schema_v2.sql:713-717`).
- Cô lập tổ chức trên chứng từ giao dịch: mã khách lấy từ JWT và đối chiếu lại với DB mỗi request. Không tìm thấy đọc/ghi chéo tổ chức (đã chạy dò). Các điểm yếu còn lại: xem K13, K14 trong [KNOWN_LIMITATIONS](KNOWN_LIMITATIONS.md).

## 8. Test đã chạy

| Bộ test | Kết quả | Ghi chú |
|---|---|---|
| `backend/tests` (FakeDB, offline) | 53 đạt | bộ duy nhất chạy trong CI |
| `db_v2/tests/test_db_v2.py` (MySQL 8.0 dùng tạm) | 39 đạt | không chạy trong CI |
| `db_v2/tests/test_api_v2.py` (MySQL 8.0 dùng tạm) | 7 đạt | không chạy trong CI |
| Frontend (nhánh UI) | 22 đạt, 4 suite | chỉ khung định tuyến, component dùng chung, bảng, tương phản màu |
| Build frontend (nhánh UI) | thành công; main.js 224 kB gzip | không tách code theo route |

**Không test nào ở trên bắt được các lỗi trong KNOWN_LIMITATIONS.** Chưa có test trang nghiệp vụ, test hợp đồng frontend-backend, E2E; CI không build/test frontend; chưa chạy trên TiDB, MariaDB (cho app), trình duyệt thật hay gunicorn nhiều tiến trình.

## 9. Mức độ tính năng

| Mức | Nội dung |
|---|---|
| IMPLEMENTED | đăng nhập và thu hồi token; CPR và duyệt nội bộ tổ chức; sổ biến động kho; duyệt đơn trừ kho và hoàn kho khi hủy (ở API); ghi audit |
| PARTIAL | onboarding, danh mục, đơn bán, PR, PO, GRN, kho, xuất/giao, trả hàng, hóa đơn, hoàn tiền, dashboard, phê duyệt, bảo mật, đánh giá nhà cung cấp |
| NOT IMPLEMENTED | ATP, giữ hàng (reservation), RFQ/báo giá, thanh toán/công nợ, dự báo |

Chi tiết từng năng lực: [PRODUCT_GAP_ANALYSIS](PRODUCT_GAP_ANALYSIS.md).

## 10. Giới hạn kiến trúc và nợ kỹ thuật

- Backend một file, SQL thuần, quy tắc nghiệp vụ trộn với HTTP; `App.js` chứa toàn bộ trang admin.
- Không có cơ chế migration tiến: `schema_v2.sql` chạy một lần, không có bảng phiên bản. Mọi tính năng mới cần schema đều vướng.
- `PUT /orders` xóa rồi chèn lại dòng đơn (`app.py:2658-2662`), `DELETE` xóa cứng: id dòng không ổn định, cản việc gắn reservation/lời hứa giao hàng.
- API giữ hợp đồng JSON v1 trên schema v2 (một dòng cho mỗi đơn) nên che mất đơn nhiều dòng.
- Nhiều tổng hợp bằng view, danh sách PR/PO bị N+1, không phân trang; một số GET không có `try/finally` nên có thể rò kết nối pool.
- Rate limit và cache thu hồi token nằm trong bộ nhớ từng tiến trình.
- Tài liệu cũ gây nhầm: `README.md`, `backend/README.md` vẫn hướng dẫn nạp `schema.sql` (v1, app hiện tại không dùng được); `DATABASE_SCHEMA.md` mô tả v1; nhiều báo cáo cũ ở gốc repo.
