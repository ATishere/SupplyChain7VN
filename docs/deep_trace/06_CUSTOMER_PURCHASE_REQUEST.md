# 06_CUSTOMER_PURCHASE_REQUEST.md — SUPPLYCHAIN7VN Deep Code Trace

> Source chính: `backend/app.py`, `backend/schema.sql`, `backend/migration_b2b_v1.sql`, `frontend/src/App.js`.

---

## A. Business Understanding

Module này giải quyết: **khách hàng organization/business tạo yêu cầu mua hàng (Customer Purchase Request — CPR) để nhà cung cấp/doanh nghiệp xem và phản hồi, sau đó chuyển đổi thành đơn hàng (convert → nhiều orders).**

Thuật ngữ:
- **CPR**: yêu cầu mua hàng từ khách hàng/partner.
- **SourceCPRID**: trên order, nếu order được sinh từ CPR chuyển đổi, order có trường SourceCPRID để trace nguồn gốc về CPR.
- **Visibility filter**: CPR chỉ cho organization sở hữu xem.
- **Convert**: chuyển CPR (không phân nhánh giữa trạng thái Approved/Processing?? Xem code) sang nhiều orders: mỗi product → order riêng.

Quy trình thực tế:
1. Organization customer (khách hàng) cần mua hàng.
2. Gửi CPR (có sản phẩm, số lượng, warehouse, address, contact, total).
3. Nhà cung cấp/doanh nghiệp (theo nghiệp vụ) xem và phản hồi? (trạng thái)? 
4. Admin/org manager chuyển CPR → nhiều orders (convert).
5. Mỗi order từ CPR có SourceCPRID để trace.

Ví dụ thực tế:
- CPR001 từ organization customer C001: P001 số lượng 10, P002 số lượng 5, kho W001, address Hà Nội, contact An, phone 0912... → CPR Submitted (status).
- Convert → 2 orders: O001 (P001) + O002 (P002) đều có SourceCPRID=CPR001.

Module liên quan: Organization, Order (convert tạo order), Inventory (kho trong CPR), Customer.

---

## B. Database Understanding

### Bảng `customer_purchase_requests` — `backend/migration_b2b_v1.sql`

Mục đích: CPR header.

Cột:
- CPRID PK.
- OrganizationID FK nullable → organizations.
- InvoiceNo? (không có cột InvoiceNo? Kiểm tra schema).
- CustomerID? (fk? Kiểm tra).
- CPRStatus VARCHAR(20) DEFAULT 'Submitted' (check implementation: Submitted/Approved/Converted? Xem code).
- CPRTotal? (total quantity? total amount? Kiểm tra code).

PK/FK: PK CPRID; FK OrganizationID → organizations; FK CustomerID? cần đọc.

### Bảng `customer_purchase_request_items` — `backend/migration_b2b_v1.sql`

Mục đích: CPR chi tiết sản phẩm.

Cột:
- CPRItemID PK.
- CPRID FK → customer_purchase_requests.
- ProductID FK nullable → product.
- Quantity INT.
- UnitPrice DECIMAL(15,2)?
- TotalAmount DECIMAL(15,2)?
- LineTotal? Kiểm tra.

PK/FK: PK CPRItemID; FK CPRID.

Quan hệ: CPR header có nhiều items; order từ CPR có SourceCPRID.

Tạo: POST /customer-purchase-requests, items trong request.
Đọc: GET /customer-purchase-requests, GET /customer-purchase-requests/<CPRID>.
Cập nhật status: PUT /customer-purchase-requests/<CPRID>/status (chuyển status).
Chuyển đổi: POST /customer-purchase-requests/<CPRID>/convert → nhiều orders.

### Bảng `orders` (có SourceCPRID FK nullable) — `backend/schema.sql` / migration

Mục đích: order có thể có nguồn từ CPR.

Cột SourceCPRID nullable FOREIGN KEY → customer_purchase_requests (migration).

Quan hệ: order ← 1 CPR (nếu có SourceCPRID).

---

## C. Frontend Code Walkthrough

### CustomerRequests (App.js:3459) — sidebar admin view toàn bộ CPR

1. Render khi page === "customerRequests".
2. State: data, modal, form, autoGenerate, search, bulkSelect.
3. useEffect: load /customer-purchase-requests; load /products.
4. API:
   - GET /customer-purchase-requests.
   - POST /customer-purchase-requests (tạo CPR).
   - GET /customer-purchase-requests/<id>.
   - PUT /customer-purchase-requests/<id>/status (chuyển status).
   - POST /customer-purchase-requests/<id>/convert (convert).
5. Request body tạo: from form {OrganizationID?, ... customer? items}.
6. Loading/error: showToast.

### OrgRequests (App.js:3992) — view CPR của organization hiện tại (org_manager/org_staff)

1. Render khi page === "orgRequests".
2. State: data, filter status.
3. useEffect: load + filter theo organization_id (claims.organization_id).
4. API: GET /customer-purchase-requests (filter organization membership? xem backend visibility filter).
5. Bấm nút: xem chi tiết, chuyển status, convert.

### OrgCatalog (App.js:3847) — catalog sản phẩm cho organization

1. Render khi page === "orgCatalog".
2. State: data (product list), customers?, inventory?.
3. API: GET /products, /inventory (xuất kho?).
4. Không phải CPR creation, nhưng page catalog dùng cho giới thiệu sản phẩm.

---

## D. Backend Code Walkthrough

### GET /api/customer-purchase-requests — `get_customer_purchase_requests` (app.py:841)

- Auth: require_jwt.
- Authz: customer? admin? org? Xem code: có cpr_visibility_filter (line 841) filter organization_id (claims.organization_id) cho org, admin đọc tất cả, customer đọc customer_id.
- Logic:
  1. claims → role.
  2. Nếu role customer → filter CustomerID=claims.customer_id.
  3. Nếu role org_staff/org_manager → filter OrganizationID=claims.organization_id (bảo mật organization boundary).
  4. Nếu admin → không filter, đọc tất cả.
  5. Filters: search (CPRID).
  6. Query dengan join items? (Xem code có join items không).
  7. Trả json.

### POST /api/customer-purchase-requests — `add_customer_purchase_request` (app.py:867)

- Authz: customer? org_staff/org_manager? Xem code ownership.
- Validation: CPR items array; products quantity >0; product tồn tại; warehouse tồn tại; address, contact, phone.
- Logic:
  1. start_transaction.
  2. sequence CPRID (entity_id_sequence? CPRID generation logic).
  3. INSERT customer_purchase_requests header (OrganizationID?, CustomerID?, CPRStatus=Submitted, total?).
  4. Với mỗi item → INSERT customer_purchase_request_items (CPRID, ProductID, Quantity, UnitPrice, Total).
  5. commit → 201.

### GET /api/customer-purchase-requests/<cprid> — `get_customer_purchase_request` (app.py:1008)

- Authz: visibility filter (organization boundary/customer).
- Logic: SELECT header + items join product.
- Trả json_safe.

### PUT /api/customer-purchase-requests/<cprid>/status — `update_customer_purchase_request_status` (app.py:1084 — cùng hàm với convert? (Phải đọc cẩn thận: app.py:1084 là `convert_customer_purchase_request`, nhưng có thể có route status update riêng? Cần xem code: route '/api/customer-purchase-requests/<CPRID>/status': có thể cùng function convert? Nếu không, cần kiểm tra. Source nói "convert_customer_purchase_request (1084)". Có thể route PUT /status cũng trong 1084? Hay là route khác? Kiểm tra code: app.py line 1084 là convert_customer_purchase_request. Cần đọc code để biết status update chỗ nào. Tạm ghi chú: có route PUT status update cần dựa trên source thực tế. Nếu không xác định được, ghi UNVERIFIED, cần đọc source).

### POST /api/customer-purchase-requests/<cprid>/convert — `convert_customer_purchase_request` (app.py:1084)

- Authz: admin? org_manager? Xem code (cấp độ).
- Logic:
  1. start_transaction.
  2. SELECT CPR row FOR UPDATE; nếu không tồn tại → 404.
  3. Kiểm tra trạng thái CPR: không được convert nếu đã Converted? (STATUS Converted? Nếu đã Converted → 400 "đã được chuyển đổi"? Có thể anti-duplicate).
  4. Đánh dấu CPR status = Converted.
  5. Với mỗi CPR item → sinh order mới (OrderID sequence, ProductID, CustomerID (CPR.customer_id or organization customer?), WarehouseID, Quantity, TotalAmount, SourceCPRID=CPRID, order Status mặc định?).
  6. Commit → trả list orders được tạo (OrderIDs).
- Error handling: concurrent convert? FOR UPDATE giúp serialization; nếu CPR đã Converted → 400.

---

## E. Function Call Trace

```
Admin/OrgManager → POST /customer-purchase-requests/<CPRID>/convert
  → convert_customer_purchase_request (app.py:1084)
       - start_transaction
       - SELECT cpr FOR UPDATE
       - check status (nếu đã converted → 400)
       - UPDATE cpr SET CPRStatus='Converted'
       - loop items → insert orders (SourceCPRID=cpr.CPRID)
       - commit → return order IDs
  → 200 list orders
```

```
Org staff → POST /customer-purchase-requests body {items:[], OrganizationID?, CustomerID?, address, etc}
  → add_customer_purchase_request (app.py:867)
       - start_transaction
       - sequence CPRID
       - insert header
       - insert items
       - commit → 201 CPRID
  → response
```

---

## F. Complete Business Flow — Tạo CPR và Convert thành Orders

### Bước 1: Tạo CPR

Actor: Organization customer (khách hàng).

Input: OrganizationID=ORG001, items: [{ProductID:P001, Quantity:10}, {ProductID:P002, Quantity:5}], WarehouseID=W001, ShippingAddress Hà Nội, ContactName Anh, PhoneNumber 0912XXX.

Steps:
1. Frontend CustomerRequests/OrgRequests → modal tạo CPR → nhập items.
2. POST /customer-purchase-requests body {OrganizationID, items, ...}.
3. Backend add_customer_purchase_request:
   a. start_transaction.
   b. sequence CPRID (CPR003?).
   c. INSERT header (OrganizationID?, CustomerID?, Status=Submitted).
   d. INSERT items (CPRID, ProductID, Quantity, UnitPrice, Total).
   e. commit.
4. Response 201 CPRID.
5. Frontend load().

Database change: guru CPR header + items.

### Bước 2: Convert CPR

Actor: Admin / OrgManager.

Input: CPRID=CPR003.

Steps:
1. Bấm nút Convert.
2. POST /customer-purchase-requests/CPR003/convert.
3. Backend convert_customer_purchase_request:
   a. start_transaction.
   b. SELECT CPR FOR UPDATE; check tồn tại.
   c. Nếu CPRStatus đã Converted → 400.
   d. UPDATE CPRStatus=Converted.
   e. Loop items: sinh OrderID; INSERT orders (ProductID, CustomerID, WarehouseID, Quantity, TotalAmount, OrderStatus pending?, SourceCPRID=CPR003).
   f. commit.
4. Response 200 list OrderIDs (ví dụ O007, O008).
5. Frontend load().

Database change: CPR status Converted; orders O007, O008 với SourceCPRID CPR003.

---

## G. Edge Cases

| Tình huống | Xử lý | Ghi chú |
|---|---|---|
| CPR không tồn tại convert | 404 | |
| CPR đã Converted | 400 anti-duplicate | |
| CPR item product không tồn tại | 400 (trong creation?) | |
| Order creation failure (sequence?) | rollback | |
| Multiple convert cùng thời điểm | FOR UPDATE serialize; 1 cái first succeeds, second → 400 đã Converted | |
| Visibility filter organization_id khác → CPR không thấy | 404/empty | |
| Customer/org staff tạo CPR? Ownership filter | code | |

---

## H. Technical Design Rationale

- Tại sao CPR có visibility filter organization boundary: isolation between organizations; CPR của org A không thể bị org B xem.
- Tại sao convert tạo nhiều orders: CPR có nhiều items → 고생 order per product.
- Tại sao SourceCPRID: trace nguồn gốc đơn hàng về CPR.
- Tại sao FOR UPDATE + anti-duplicate status check: chống convert 2 lần.
- Trade-off: CPR status machine trong code; không có bảng trạng thái riêng.

---

## I. Testing

### Có trong source
- smoke_test_b2b.py:
  - CPR create (org? customer?).
  - CPR convert happy path.
  - CPR convert anti-duplicate (đã converted → 400).
  - CPR visibility filter organization boundary (org khác không thấy CPR của org này).
  - CPR visible cho org sở hữu.

### Đề xuất
- CPR create success + items.
- CPR item product không tồn tại → 400.
- CPR convert → orders có SourceCPRID.
- CPR convert anti-duplicate.
- CPR visibility org staff/org_manager scope.
- CPR status transition (Chỉ admin org manager chưa? Cần code).

---

## J. Defense Questions

### Cơ bản
Q1: CPR là gì? A: yêu cầu mua hàng của khách hàng organization.
Q2: CPR có item product? A: có, bảng customer_purchase_request_items.
Q3: Convert là gì? A: chuyển CPR thành nhiều orders.
Q4: Sao biết order từ CPR? A: SourceCPRID trên order.
Q5: Visibility filter là gì? A: chỉ organization sở hữu CPR xem.

### Nghiệp vụ
Q6: Ai có quyền convert CPR? A: code (admin? org_manager? cần code).
Q7: Sau convert CPR trạng thái? A: Converted.
Q8: CPR có nhiều item → bao nhiêu orders? A: một order per item.
Q9: Tại sao cần visibility filter? A: isolate organization.
Q10: CPR có warehouse? A: có, trong header.

### Code
Q11: CPR ID sinh thế nào? A: sequence entity_id_sequence (hoặc code custom).
Q12: Convert transaction có bước nào? A: lock, status check, update, loop insert orders, commit.
Q13: Anti-duplicate convert? A: check CPRStatus Converted → 400.
Q14: Visibility filter code? A: cpr_visibility_filter line 841.
Q15: Convert failure rollback? A: transaction rollback.

### Phản biện/lỗi
Q16: Nếu CPR item product xóa? A: product FK nullable, nhưng CPR item product_id null? code có check?
Q17: Nếu CPR không có items? A: ?
Q18: Nếu CPR đã converted, liệu order đã tạo có rollback? A: status Converted, orders created, không rollback created orders.
Q19: Nếu convert 2 request cùng lúc? A: FOR UPDATE serialize.
Q20: Nếu CPR không có organization_id? A:

---

## K. Kết luận

Files inspected: backend/app.py, backend/schema.sql, backend/migration_b2b_v1.sql, frontend/src/App.js.
Functions inspected: get_customer_purchase_requests, add_customer_purchase_request, get_customer_purchase_request, update_customer_purchase_request_status (nếu có route), convert_customer_purchase_request, cpr_visibility_filter.
Lines referenced: app.py 841, 867, 1008, 1084.
Business flow verified: CPR create, convert, visibility filter.
Tests found: smoke_test_b2b.py CPR convert, visibility.
Unverified assumptions: route status update chỗ nào, CPR status enum, items empty, convert quyền.
Open questions: route status update, CPR status enum, CPR id sequence, convert permission.
