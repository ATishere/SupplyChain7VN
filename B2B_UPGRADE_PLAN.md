# KẾ HOẠCH NÂNG CẤP B2B ERP — SUPPLYCHAIN7VN

> Phiên bản: 1.0 · Ngày: 2026-11-16
> Phạm vi: nâng cấp từ E-commerce đơn tuyến thành hệ thống B2B Supply Chain 3 nhóm thực thể,
> giữ nguyên dữ liệu và các chức năng đang chạy.

---

## 1. Mục tiêu

Chuyển SupplyChain7VN thành hệ thống quản trị chuỗi cung ứng B2B hoàn chỉnh:

```
Supplier → Procurement (PR → PO → GRN) → Central Warehouse
        → Sales (CPR → SO) → Organization Customer → Return
```

Ba nhóm thực thể:

| Nhóm | Vai trò hệ thống | Chức năng chính |
|---|---|---|
| Central Enterprise | `admin` | Quản trị danh mục, mua hàng, kho, bán hàng, duyệt CPR, tổ chức khách hàng, báo cáo |
| Organization Customer | `org_manager`, `org_staff` | Portal doanh nghiệp: hồ sơ tổ chức, thành viên, CPR, SO, trả hàng, báo cáo |
| Retail Customer (legacy) | `customer` | Giữ nguyên portal khách lẻ hiện có |

## 2. Hiện trạng (audit)

- Backend: Flask monolith `backend/app.py` (1.960 dòng), 43 endpoint, MySQL/MariaDB 10.4,
  JWT HS256 + blacklist `jti`, bcrypt cost 12, rate-limit, CORS whitelist.
- Frontend: React 19 CRA, toàn bộ UI trong `frontend/src/App.js` (~2.900 dòng),
  không router, Recharts, react-csv.
- Dữ liệu đang có: 5 supplier, 6 product, 4 warehouse, 12 inventory, 5 customer,
  12 orders, 6 user; PR/PO/Return/Stocktake trống.
- Hạn chế:
  - Chưa có Organization, chưa phân quyền org; JWT chỉ chứa `role` + `customer_id`.
  - PR/PO/Đơn bán là **single-line** (1 sản phẩm/dòng), thiếu header–line.
  - Chưa có GRN (biên bản nhận hàng), nhận PO cộng kho toàn bộ một lần.
  - Chưa có Inventory Transaction Ledger — mọi biến động kho rời rạc.
  - Return cộng kho ngay khi duyệt, chưa có bước "xác nhận đã nhận hàng trả".
  - Dashboard chưa có KPI B2B.

## 3. Kiến trúc mục tiêu

### 3.1 Mô hình thực thể

```
organizations 1─n user (org_manager, org_staff)
organizations 1─1 customer (hồ sơ pháp nhân mua hàng)
organizations 1─n customer_purchase_requests ─n items
customer_purchase_requests 1─n orders (Sales Order, SourceCPRID)
supplier 1─n product 1─n inventory (theo warehouse)
purchase_requisitions (header) ─n purchase_requisition_items
purchase_requisitions 1─n purchase_orders ─n purchase_order_items
purchase_orders 1─n goods_receipt_notes ─n goods_receipt_items
mọi biến động inventory → inventory_transactions (ledger)
orders 1─n return_orders
```

### 3.2 Ma trận phân quyền (backend-enforced)

| Chức năng | admin | org_manager | org_staff | customer |
|---|---|---|---|---|
| Danh mục supplier/product/warehouse | CRUD | đọc | đọc | đọc |
| Inventory (điều chỉnh, kiểm kê) | CRUD | – | – | – |
| Organization của mình | CRUD | xem/sửa hồ sơ, quản lý thành viên | xem | – |
| CPR | duyệt/convert | tạo, duyệt nội bộ, hủy | tạo, hủy Draft của mình | – |
| SO | CRUD, duyệt/trừ kho | xem, hủy SO Pending của org | xem, hủy SO Pending của org | xem/hủy đơn của mình |
| PR/PO/GRN | toàn quyền | – | – | – |
| Return | duyệt + xác nhận nhận hàng | tạo, xem | tạo, xem | tạo, xem |
| Dashboard | toàn hệ thống | org | org | – |

Nguyên tắc: `OrganizationID` **luôn lấy từ JWT/DB**, không nhận từ body; quyền hạn kiểm tra
ở backend (không tin UI).

### 3.3 Trạng thái chứng từ

| Chứng từ | Trạng thái |
|---|---|
| CPR | Draft → Submitted → Approved → Converted; Rejected/Cancelled |
| PR | Draft → Pending_Approval → Approved → Converted; Rejected/Cancelled |
| PO | Draft/Ordered → Sent → Partially_Received → Received → Completed; Cancelled |
| SO (orders) | Pending → Accepted → Processing → Completed; Rejected/Cancelled |
| Return | Pending → Approved → Received; Rejected/Cancelled |
| Stocktake | Draft → In_Progress → Completed |

Quy tắc bất biến:
- PO **không tự cộng kho**; chỉ GRN mới cộng tồn theo số thực nhận.
- SO chỉ trừ kho khi `Accepted`; chống bán vượt tồn khả dụng.
- Return chỉ cộng kho khi `Received` (admin xác nhận hàng về).
- Mọi thay đổi inventory đều ghi `inventory_transactions`.
- Chứng từ đã chuyển trạng thái cuối không sửa/xóa; API lặp phải idempotent.

## 4. Thiết kế cơ sở dữ liệu

Bảng mới:

1. `organizations` — pháp nhân khách hàng (code, tên, MST, người đại diện, trạng thái).
2. `customer_purchase_requests` + `customer_purchase_request_items` — nhu cầu mua B2B.
3. `purchase_requisition_items` — dòng hàng PR (giữ các cột legacy cho tương thích).
4. `purchase_order_items` — dòng hàng PO + `ReceivedQuantity`.
5. `goods_receipt_notes` + `goods_receipt_items` — GRN.
6. `inventory_transactions` — ledger biến động kho.

Bảng mở rộng:

- `user`: `OrganizationID`, `FullName`, `Position`, `Email`, `Status`, `CreatedAt`; role mới.
- `customer`: `OrganizationID` (unique), `Email`.
- `purchase_requisitions`: `Reason`, `WarehouseID`, `OrganizationID`, `CreatedByUserID`,
  `ApprovedBy`, `ApprovedAt`; nới `ProductID/Quantity` nullable.
- `purchase_orders`: `ExpectedDate`, `WarehouseID`, `TaxAmount`, `ShippingFee`, `Notes`,
  `SentAt`, `CompletedAt`, `CreatedByUserID`; nới `ProductID/Quantity/UnitPrice` nullable.
- `orders`: `OrganizationID`, `SourceCPRID`, `WarehouseID`, `CreatedByUserID`;
  unique `(SourceCPRID, ProductID)` chống tạo SO trùng.
- `return_orders`: `ReviewedBy/At`, `ReceivedBy/At`, `RefundStatus`, `OrganizationID`.
- `stocktake_sessions`: `CompletedBy/At`.

Migration: `backend/migration_b2b_v1.sql` — idempotent, dùng `information_schema`
để bỏ qua cột/constraint/index đã tồn tại; **không DROP bảng, không reset dữ liệu**.

Rollback: `backend/migration_b2b_v1_rollback.sql` — chỉ drop bảng/constraint mới,
khôi phục check constraint cũ; an toàn vì bảng cũ không bị sửa cấu trúc phá hoại.

## 5. Kế hoạch API (bổ sung)

| Nhóm | Endpoint chính |
|---|---|
| Auth | `POST /auth/login` (trả org + profile), `GET /auth/me` |
| Organization | `GET /organizations`, `POST /organizations`, `PUT /organizations/<id>`, `GET /organizations/me`, `GET/POST/PUT /organizations/members` |
| CPR | `GET/POST /customer-purchase-requests`, `GET /customer-purchase-requests/<id>`, `PATCH .../<id>/status`, `POST .../<id>/convert` |
| SO | `GET/POST /orders`, `PATCH /orders/<id>/status` (mở rộng trạng thái) |
| PR | `GET/POST /purchase-requisitions` (multiline), `PATCH .../<id>/status` |
| PO | `GET/POST /purchase-orders` (multiline), `PATCH /purchase-orders/<id>/status`, `GET/POST /purchase-orders/<id>/receipts` |
| GRN legacy | `PATCH /purchase-orders/<id>/receive` (nhận phần còn lại, tương thích UI cũ) |
| Return | `POST /returns/<id>/receive`; `PATCH /returns/<id>/status` không cộng kho |
| Inventory | `GET /inventory/transactions`; adjust/stocktake ghi ledger |
| Dashboard | `GET /dashboard/summary` (admin), `GET /dashboard/org` (org) |

Chi tiết request/response: `API_DOCUMENTATION.md`.

## 6. Kế hoạch UI

- Giữ design system hiện tại (Be Vietnam Pro, đỏ #DA251D / vàng #FFCD00, sidebar + card).
- Tách portal theo role ngay sau đăng nhập:
  - **Admin Portal**: thêm menu Organizations, CPR (duyệt/convert), mua hàng multiline,
    GRN, ledger kho, KPI B2B; giữ nguyên các module cũ.
  - **Organization Portal**: Dashboard, Yêu cầu mua (CPR), Đơn bán (SO), Trả hàng,
    Tổ chức & Thành viên; header hiển thị tên tổ chức + vai trò.
  - **Customer Portal**: giữ nguyên.
- Bảng dữ liệu có trạng thái màu, filter, export CSV như hiện tại.
- Form multiline dùng trình soạn dòng hàng (thêm/xóa dòng, tính tổng realtime).

## 7. Seed demo (idempotent)

`backend/seed_b2b_demo.py`:
- Organization `ORG001` — Công ty TNHH ABC, MST `0301234567`, liên kết customer `C001`.
- User: `an.nguyen` / `<DEMO_PASSWORD>` (org_manager), `binh.tran` / `<DEMO_PASSWORD>` (org_staff).
- ≥3 supplier (dùng S001–S005), 3 CPR (Submitted/Approved/Converted), SO từ CPR,
  3 PR, 3 PO (Ordered, Partially_Received, Received kèm GRN), 2 Return (Pending, Received),
  1 phiên kiểm kê hoàn tất, ledger tương ứng.
- Chạy lại không nhân đôi dữ liệu, không đổi mật khẩu đã đổi.

## 8. Kiểm thử & tiêu chí hoàn thành

- `python -m py_compile backend/app.py backend/seed_b2b_demo.py`.
- `npm run build` (frontend) — bắt buộc pass.
- Smoke test API thật trên DB:
  1. Login 3 role → đúng org context.
  2. Org_staff tạo CPR → manager duyệt → admin convert → SO xuất hiện.
  3. Convert lặp → không tạo SO trùng.
  4. Duyệt SO → trừ kho + ledger; vượt tồn → 409.
  5. Tạo PO → chưa cộng kho; GRN một phần → cộng đúng, PO Partially_Received;
     nhận phần còn lại → Received; nhận lặp → idempotent.
  6. Return Approved → chưa cộng kho; Receive → cộng kho + ledger.
  7. Org_staff gọi API admin → 403; org khác truy cập CPR → 403/404.
  8. Export CSV và các trang cũ vẫn hoạt động.
- Definition of Done: 4 tài liệu (plan/report/schema/API), migration + rollback + seed,
  backend RBAC, UI 3 portal, build pass, test pass.

## 9. Rủi ro & biện pháp

| Rủi ro | Biện pháp |
|---|---|
| Migration lỗi CHECK/FK trên DB đang chạy | Migration idempotent, kiểm tra `information_schema`, chạy backup trước |
| Trùng ID chứng từ | Dùng `entity_id_sequence` + row lock; unique `(SourceCPRID, ProductID)` |
| Race condition tồn kho | `SELECT ... FOR UPDATE`, cập nhật có điều kiện, transaction |
| Leo thang quyền qua body | Lấy org/user từ JWT; whitelist field; kiểm tra ownership mọi bản ghi |
| UI quá tải do file đơn | Giữ cấu trúc hiện tại, thêm component theo module, tránh refactor rủi ro |
| Mất dữ liệu cũ | Không DROP; chỉ thêm bảng/cột; giữ endpoint tương thích |

## 10. Lộ trình thực thi

1. **Phase 1** — Migration + rollback + seed demo.
2. **Phase 2** — Backend RBAC/Organization/Auth.
3. **Phase 3** — Backend CPR → SO + trạng thái SO + ledger.
4. **Phase 4** — Backend PR/PO multiline + GRN.
5. **Phase 5** — Backend Return receive, ledger API, dashboard.
6. **Phase 6** — Frontend 3 portal + module B2B.
7. **Phase 7** — Test, build, tài liệu, báo cáo.
