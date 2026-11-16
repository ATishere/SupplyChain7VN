# SUPPLYCHAIN7VN — MASTER INDEX: Deep Code Trace & Business Logic Extraction

> Bản đồ học bổ sung cho `SUPPLYCHAIN7VN_CODEBASE_MAP.md`.
> Mục tiêu: một sinh viên đọc lần lượt từng file module sẽ hiểu được code, business flow, SQL,
> transaction, locking, authorization, edge case và cách defense, chứ không trust mù quáng lời giải thích.

---

## 1. Kiến trúc quen thuộc (Xác minh từ source)

| Thành phần | File thực tế | Ghi chú |
|---|---|---|
| Frontend SPA | `frontend/src/App.js` | Single-file, React 19 CRA, không router: route bằng state.screen |
| Backend API | `backend/app.py` | Flask monolith, không layer, không ORM, không blueprint |
| DB connection | `backend/db.py::get_connection` | MySQL connector thuần, read env |
| Schema gốc | `backend/schema.sql` | CREATE DATABASE + tables gốc + seed |
| Migration B2B | `backend/migration_b2b_v1.sql` | Thêm bảng/cột B2B |
| Seed B2B | `backend/seed_b2b_demo.py` | Seed demo có transaction |
| Test acceptance | `backend/smoke_test_b2b.py` | Test API theo module |
| Bài bản đồ nhanh | `SUPPLYCHAIN7VN_CODEBASE_MAP.md` | Bản đồ định vị module |

Flow request chung (xác minh):
1. Frontend component → `apiFetch`/`apiPost`/... (App.js, authHeaders gửi Bearer token)
2. `backend/app.py` @app.before_request require_jwt (line 145) → verify_jwt_in_request
3. Route handler nhận request, làm validation, authz, business logic, SQL, transaction, response JSON
4. Frontend cập nhật state → re-render

---

## 2. Module học (thứ tự khuyến nghị)

Các module nền tảng trước:

1. `01_AUTHENTICATION.md` — JWT, bcrypt, require_jwt, blacklist, login, logout, auth middleware.
2. `02_ORGANIZATION.md` — user role mới (org_manager, org_staff), organizations, customer-organization link, RBAC cơ bản.
3. `04_INVENTORY.md` — inventory CRUD, adjustment, ledger (inventory_transactions), sequence, FOR UPDATE.
4. `05_ORDER.md` — order CRUD, status flow, stock deduction, ownership filter.
5. `09_GOODS_RECEIPT.md` — GRN, partial receipt, ReceivedQuantity, PO status.
6. `10_RETURN_REFUND.md` — return request, approval (không cộng kho), receive (cộng kho).
7. `07_PURCHASE_REQUISITION.md` — PR multiline, approval.
8. `08_PURCHASE_ORDER.md` — PO multiline, từ PR, from PR create PO.
9. `06_CUSTOMER_PURCHASE_REQUEST.md` — CPR multiline, visibility, convert → nhiều orders.
10. `11_STOCKTAKE.md` — phiên kiểm kê, actual quantity, complete → adjustment.
11. `03_PRODUCT_SUPPLIER.md` — product attribute, supplier rating manual.
12. `12_DASHBOARD_REPORTING.md` — aggregate, inventoryByCategory, goodsFlow, topSuppliers, monthlyRevenue.
13. `13_CSV_EXPORT.md` — CSVLink, frontend export.

---

## 3. Quan hệ giữa module (bảng tham chiếu)

| Module nguồn | Module đích | Liên kết nghiệp vụ | File/Bảng liên kết |
|---|---|---|---|
| Auth | Organization, Order, CPR, PR, PO, Returns, Returns, Stocktake | Auth xác thực claim role/customer_id/organization_id | app.py: require_jwt, claims |
| Organization | Order, CPR, Returns | organization_id_acl | app.py: role_required, cpr_visibility_filter, find_org_customer_id |
| Inventory | Order, CPR, GRN, Return, Stocktake | tồn kho + ledger | inventory, inventory_transactions, inventory_adjustments |
| Order | Return, CPR, GRN (PO) | return từ order gốc; CPR convert sinh order; PO tương đương | orders + return_orders, orders + customer_purchase_requests, purchase_orders |
| PO | GRN | GRN gắn PO | purchase_orders → goods_receipt_notes.BuyPOID |
| PR | PO | PO từ PR | purchase_requisitions → purchase_orders.PRID |
| CPR | Order | CPR convert tạo order | customer_purchase_requests → orders.SourceCPRID |

---

## 4. Bảng tổng hợp module → file code → function/handler chính

(Tham chiếu nhanh; chi tiết trong từng file module)

| Module | File backend | Handler/Route chính | File frontend | Component chính |
|---|---|---|---|---|
| Auth | app.py: auth_login(380), auth_me(435), auth_customer_login(460), auth_logout(493) | login, logout, me, customer-login | App.js: LoginPage(721), CustomerPortal(779), bootstrapAuth(108+) |
| Organization | app.py: get_organizations(538), add_organization(558), get_my_organization(618), update_organization(641), get_org_members(693), add_org_member(712), update_org_member(762) | get/put/org members | App.js: Organizations(3358), OrgProfile(3654), OrgMembers(3745), header useEffect org context |
| Inventory | app.py: get_inventory(1414), add_inventory(1424), update_inventory(1445), delete_inventory(1479), adjust_inventory(1493), get_inventory_transactions(1560) | inventory CRUD, adjust, transactions | App.js: Inventory(1835), Ledger(3149) |
| Order | app.py: get_orders(1711), add_order(1746), update_order(1912), delete_order(1986), update_order_status(2005) | order CRUD, status, stock deduction | App.js: Orders(2105), InvoiceModal(405) |
| CPR | app.py: get_customer_purchase_requests(841), add_customer_purchase_request(867), get_customer_purchase_request(1008), update_customer_purchase_request_status(1084), convert_customer_purchase_request(1084) | CPR multiline, visibility, convert | App.js: CustomerRequests(3459), OrgCatalog(3847), OrgRequests(3992) |
| PR | app.py: get_purchase_requisitions(2133), add_purchase_requisition(2161), update_purchase_requisition_status(2248) | PR multiline, approval | App.js: PurchaseRequisitions(2607) |
| PO | app.py: get_purchase_orders(2302), add_purchase_order(2334), get_purchase_order_receipts(2505), create_goods_receipt(2535), receive_purchase_order(2689), update_purchase_order_status(2781) | PO multiline, from PR, GRN, status | App.js: PurchaseOrders(2376) |
| GRN | app.py: create_goods_receipt(2535), receive_purchase_order(2689) | GRN, partial receipt, ReceivedQuantity, stock_in | App.js: PurchaseOrders (GRN modal) |
| Return/Refund | app.py: get_returns(2847), add_return_order(2876), update_return_status(2956), receive_return_order(3033) | return request, approval, receive | App.js: Returns(2811) |
| Stocktake | app.py: get_stocktake_sessions(3107), create_stocktake_session(3125), get_stocktake_session(3184), update_stocktake_items(3213), complete_stocktake_session(3279) | phiên kiểm kê, actual, complete | App.js: Stocktake(2941) |
| Product/Supplier | app.py: get_products(1251), add_product(1261), update_product(1282), delete_product(1316); supplier: get_suppliers(1157), add_supplier(1167), update_supplier(1191), delete_supplier(1232) | product CRUD, supplier rating | App.js: Products(1634), Suppliers(1533) |
| Dashboard | app.py: get_dashboard_summary(3364), get_org_dashboard(3483) | aggregate, category value, goodsFlow, topSuppliers, monthlyRevenue | App.js: Dashboard(1297), OrgDashboard(3123) |
| CSV Export | — | — | App.js: Orders CSVLink(2105) |

---

## 5. Hướng dẫn cách đọc tài liệu module

Mỗi module (ví dụ `05_ORDER.md`) có cấu trúc:

- A. Business Understanding
- B. Database Understanding
- C. Frontend Code Walkthrough
- D. Backend Code Walkthrough
- E. Function Call Trace
- F. Complete Business Flow
- G. Edge Cases
- H. Technical Design Rationale
- I. Testing
- J. Defense Questions

Sinh viên đọc tuần tự A→B→C→D→E→F→G→H→I→J của 1 module, sau đó sang module tiếp theo theo thứ tự trong mục 2.

Đối chiếu source: mỗi khẳng định trong tài liệu module đều có file + function + line number.
Nếu đọc source không tìm thấy, tài liệu ghi `UNVERIFIED` hoặc `NOT FOUND`.

---

## 6. Hướng dẫn defend (m mikp giúp sinh viên chuẩn bị trước giảng viên)

- Giảng viên hỏi nghiệp vụ → đọc phần A module đó + phần F (business flow).
- Giảng viên hỏi code/handler → đọc phần D module đó.
- Giảng viên hỏi SQL/transaction/locking → đọc phần D + phần H.
- Giảng viên hỏi edge case → đọc phần G module đó.
- Giảng viên hỏi test → đọc phần I.

---

## 7. Tài liệu liên kết

- Bản đồ nhanh: `SUPPLYCHAIN7VN_CODEBASE_MAP.md`
- Source chính: `backend/app.py`, `backend/schema.sql`, `backend/migration_b2b_v1.sql`, `backend/seed_b2b_demo.py`, `backend/db.py`, `frontend/src/App.js`
- Test acceptance: `backend/smoke_test_b2b.py`

---

*Chỉ là master index, không thay thế chi tiết từng module. Đọc từng file module riêng.*
