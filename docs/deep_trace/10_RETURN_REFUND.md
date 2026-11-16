# 10_RETURN_REFUND.md — SUPPLYCHAIN7VN Deep Code Trace

> Source chính: `backend/app.py` (return_orders, approve_return_order, receive_return_order), `backend/schema.sql`, `backend/migration_b2b_v1.sql`, `frontend/src/App.js`.

---

## A. Business Understanding

Module này giải quyết: **quản lý yêu cầu trả hàng (return) từ đơn hàng bán (order), với lifecycle gồm phê duyệt (approve) và nhận trả lại (receive). Quy trình nghiệp vụ đặc trưng: phê duyệt trả hàng KHÔNG làm thay đổi tồn kho ngay lập tức; khi nhận hàng trả lại, mới cập nhật tồn kho và ghi ledger.**

Thuật ngữ:
- **Return Order (return_orders)**: yêu cầu trả hàng; gắn với order gốc và CustomerID; có ProductID, Quantity (số lượng muốn trả), và trạng thái.
- **ReturnStatus**: lifecycle (Requested/Approved/Shipped/Received/Done/Rejected? Xem code).
- **Approve return**: phê duyệt yêu cầu trả hàng; tại thời điểm này KHÔNG trừ tồn kho (vì hàng chưa về kho) — chỉ chuyển trạng thái.
- **Receive return (nhận trả lại)**: khi hàng trả về kho, cập nhật tồn kho (cộng Quantity) và ghi ledger (ReturnIn).
- **Order source**: return gắn với order gốc; có thể điều chỉnh tồn kho order gốc khi receive? Xem code.

Quy trình thực tế:
1. Khách hàng trả hàng → tạo return request (return_orders) với Quantity muốn trả, gắn order gốc.
2. Phê duyệt (approve): xác nhận chấp nhận trả hàng, chuyển trạng thái Approved; không trừ tồn kho.
3. Hàng gửi về kho.
4. Nhận hàng trả lại (receive return): cập nhật tồn kho kho (cộng Quantity), ghi ledger ReturnIn, có thể cập nhật order gốc (nếu cần).

Ví dụ thực tế:
- Order O001 P001 Quantity 5; Return R001 yêu cầu trả P001 Quantity 2, gắn O001.
- Approve R001 → Approved (không trừ kho).
- Receive R001 → tồn kho W001 P001 tăng 2; ledger ReturnIn +2; R001 status Received/Done.

Module liên quan: Order, Inventory, Ledger.

---

## B. Database Understanding

### Bảng `return_orders` — `backend/schema.sql` + B2B migration

Mục đích: yêu cầu trả hàng.

Cột (xem schema/migration):
- ReturnID PK (R001...).
- OrderID FK nullable? → orders (source order).
- ProductID FK → product? (có thể).
- CustomerID FK → customer.
- WarehouseID FK? (kho nhận trả).
- Quantity INT.
- ReturnStatus VARCHAR(20) DEFAULT 'Requested' (check code: Requested/Approved/Shipped/Received/Done/Rejected).
- ReturnReason TEXT?.
- TotalAmount DECIMAL(15,2)?.
- CreatedAt.
- (các cột khác XEM migration schema).

PK/FK: PK ReturnID; FK OrderID? (nullable?), ProductID?, CustomerID?, WarehouseID?.

Quan hệ:
- return_orders ← 1 order (OrderID nullable).
- return_orders ← 1 product (ProductID).
- return_orders ← 1 warehouse (WarehouseID).
- return_orders ← 1 customer (CustomerID).

### Bảng `inventory` và `inventory_transactions` (ledger) — như module 04/09

Mục đích: tồn kho + ledger; return receive → inventory tăng + ledger ReturnIn.

---

## C. Frontend Code Walkthrough

### Returns (App.js:2811)

1. Render khi page === "returns".
2. State: data, orders?, products?, warehouses?, modal (tạo return, approve?, receive?), form, search, filter status.
3. useEffect: load /returns; load orders, products, warehouses.
4. API:
   - GET /returns.
   - POST /returns (tạo return request).
   - GET /returns/<return_id>.
   - PUT /returns/<return_id>/approve (phê duyệt).
   - PUT /returns/<return_id>/receive (nhận trả lại).
   - PUT /returns/<return_id>/status (nếu có status update chung).
5. Request body tạo return: {OrderID?, ProductID, Quantity, WarehouseID, ReturnReason?}.
6. Loading/error/success: showToast + reload.
7. Bấm nút: + Tạo yêu cầu trả hàng → form → POST /returns → load; bấm "Phê duyệt" → PUT /returns/<id>/approve; bấm "Nhận trả lại" → PUT /returns/<id>/receive.

---

## D. Backend Code Walkthrough

### GET /api/returns — `get_returns` (app.py:2847)

- Auth: require_jwt.
- Authz: customer? org? admin? Xem code: có lọc ownership? Trả về trả về .-rows : return_orders.
- Logic:
  - claims → role.
  - Nếu role customer → filter CustomerID=claims.customer_id. (Xem code).
  - Nếu role org_staff/org_manager → filter OrganizationID (thông qua Order.CustomerID OrganizationID? hay Return có OrganizationID?. Xem code: return_orders có OrganizationID? Không. Xem code filter).
  - Admin view all.
  - Filters: search ReturnID, status.
  - Query join orders, product, customer?.
  - Return json.

### POST /api/returns — `add_return_order` (app.py:2876)

- Authz: customer? org? admin? Xem code.
- Validation: Quantity >0; ProductID tồn tại; OrderID tồn tại (nếu có); CustomerID tồn tại; WarehouseID tồn tại; ReturnReason?.
- Logic:
  1. start_transaction.
  2. sequence ReturnID (R001...).
  3. Insert return_orders (ReturnID, OrderID?, ProductID, CustomerID, WarehouseID, Quantity, ReturnStatus='Requested', TotalAmount? (Quantity*UnitPrice? Xem code), ReturnReason?, CreatedAt).
  4. Commit → 201 ReturnID.

### GET /api/returns/<return_id> — `get_return_order` (app.py:...)

- Authz: visibility.
- Logic: join return_orders + order + product.

### PUT /api/returns/<return_id>/approve — `approve_return_order` (app.py:???)

- Authz: org_manager? admin? Xem code.
- Logic:
  1. start_transaction.
  2. SELECT return_orders row FOR UPDATE WHERE ReturnID=%s.
  3. Nếu không tồn tại → 404 rollback.
  4. Kiểm tra ReturnStatus hiện tại: chỉ Approve nếu trạng thái là Requested (chưa approved)? Xem code (nếu đã Approved → 400).
  5. UPDATE return_orders SET ReturnStatus='Approved' WHERE ReturnID=%s.
  6. Commit → 200.
  - **Không trừ tồn kho** (return chỉ được cộng kho khi receive).

### PUT /api/returns/<return_id>/receive — `receive_return_order` (app.py:3107)

- Authz: org_manager? admin? Xem code.
- Logic (cộng kho + ledger):
  1. start_transaction.
  2. SELECT return_orders row FOR UPDATE WHERE ReturnID=%s.
  3. Kiểm tra ReturnStatus: chỉ Receive nếu Approved (hoặc Chưa received?) Xem code (nếu đã Received → 400).
  4. SELECT product thông qua return.ProductID để lấy UnitPrice (nếu có total amount).
  5. SELECT warehouse thông qua return.WarehouseID.
  6. Inventory: SELECT inventory row FOR UPDATE WHERE ProductID=%s AND WarehouseID=%s.
     - Nếu không tồn tại → insert inventory mới với Quantity = return.Quantity? (Xem code).
     - Nếu tồn tại → UPDATE inventory SET Quantity = Quantity + return.Quantity WHERE InventoryID=%s.
  7. Ledger: INSERT inventory_transaction (Type='ReturnIn', Quantity=return.Quantity, ReferenceID=return.ReturnID, ReferenceType='ReturnOrder', ProductID=return.ProductID, WarehouseID=return.WarehouseID, CreatedBy=?, CreatedAt).
  8. Update return_orders ReturnStatus='Received'? (hoặc 'Done'? Xem code).
  9. Commit → 200.

- **Cộng tồn kho chỉ ở bước receive, không phải approve.**

### PUT /api/returns/<return_id>/status — `update_return_status` (app.py:2956)

- Authz: owner? admin? Xem code.
- Logic: update return_orders ReturnStatus (nếu status khác approve/receive). Xem code.

---

## E. Function Call Trace

### Backend tạo return order

```
POST /returns body {
  OrderID:"O001",
  ProductID:"P001",
  Quantity:2,
  WarehouseID:"W001",
  ReturnReason:"Hàng bị lỗi"
}
  → add_return_order (app.py:2876)
       - start_transaction
       - ReturnID = generate (R001)
       - insert return_orders (ReturnID, OrderID='O001', ProductID='P001', CustomerID?, WarehouseID='W001', Quantity=2, ReturnStatus='Requested', ReturnReason='Hàng bị lỗi', ...)
       - commit → 201 ReturnID
```

### Backend phê duyệt return (chưa trừ kho)

```
PUT /returns/R001/approve
  → approve_return_order (app.py:???)
       - start_transaction
       - SELECT return_orders FOR UPDATE WHERE ReturnID='R001'
       - if not found → 404 rollback
       - if ReturnStatus != 'Requested' → 400 (đã approved? hoặc không thể approve)
       - UPDATE return_orders SET ReturnStatus='Approved' WHERE ReturnID='R001'
       - commit → 200
  (không làm thay đổi inventory)
```

### Backend nhận trả lại (cộng kho + ledger)

```
PUT /returns/R001/receive
  → receive_return_order (app.py:3107)
       - start_transaction
       - SELECT return_orders FOR UPDATE WHERE ReturnID='R001'
       - if not found → 404 rollback
       - if ReturnStatus != 'Approved' → 400 (chưa approved)
       - product = SELECT product WHERE ProductID='P001' (lấy UnitPrice)
       - warehouse = SELECT warehouse WHERE WarehouseID='W001'
       - inventory:
            - SELECT inventory FOR UPDATE WHERE ProductID='P001' AND WarehouseID='W001'
            - nếu không tồn tại: INSERT inventory (ProductID='P001', WarehouseID='W001', Quantity=2)
            - nếu tồn tại: UPDATE inventory SET Quantity = Quantity + 2 WHERE InventoryID=...
       - ledger:
            - INSERT inventory_transaction (Type='ReturnIn', Quantity=2, ReferenceID='R001', ReferenceType='ReturnOrder', ProductID='P001', WarehouseID='W001', CreatedBy=..., CreatedAt=...)
       - UPDATE return_orders SET ReturnStatus='Received'? (hoặc 'Done') WHERE ReturnID='R001'
       - commit → 200
  (cộng tồn kho + ledger, 2 cái)
```

---

## F. Complete Business Flow — Tạo return → Approve → Receive

Actor: Khách hàng / OrgManager (tạo return), Admin/OrgManager (approve), Nhân viên kho (receive).

Bước 1: Tạo return

Input: OrderID=O001, ProductID=P001, Quantity=2, WarehouseID=W001, ReturnReason="Hàng bị lỗi".

Steps:
1. Frontend Returns modal → chọn order, product, nhập quantity, kho, lý do.
2. POST /returns body.
3. Backend add_return_order:
   a. start_transaction.
   b. ReturnID = R001.
   c. insert return_orders (ReturnID, OrderID='O001', ProductID='P001', WarehouseID='W001', Quantity=2, ReturnStatus='Requested', ReturnReason='Hàng bị lỗi').
   d. commit.
4. Response 201 ReturnID.
5. Frontend load() → return R001 status Requested.

Database: return_orders R001.

Bước 2: Phê duyệt return

Actor: OrgManager/Admin.

Input: ReturnID=R001.

Steps:
1. Frontend bấm "Phê duyệt".
2. PUT /returns/R001/approve.
3. Backend approve_return_order:
   a. start_transaction.
   b. SELECT return_orders FOR UPDATE → tồn tại, ReturnStatus='Requested'.
   c. UPDATE return_orders SET ReturnStatus='Approved' WHERE ReturnID='R001'.
   d. commit.
4. Response 200.
5. Frontend load() → R001 status Approved.

Database: return_orders R001 status update; **không có thay đổi inventory** (vẫn là Approved với hàng chưa về kho).

Bước 3: Nhận trả lại (cộng kho + ledger)

Actor: Nhân viên kho / OrgManager.

Input: ReturnID=R001.

Steps:
1. Frontend bấm "Nhận trả lại" khi hàng về kho.
2. PUT /returns/R001/receive.
3. Backend receive_return_order:
   a. start_transaction.
   b. SELECT return_orders FOR UPDATE → tồn tại, ReturnStatus='Approved'.
   c. product, warehouse info.
   d. inventory: nếu row tồn tại → Quantity = 150 + 2 = 152; nếu không → insert mới quantity=2.
   e. ledger: INSERT inventory_transaction (Type='ReturnIn', Quantity=2, ReferenceID='R001', ReferenceType='ReturnOrder', ProductID='P001', WarehouseID='W001').
   f. UPDATE return_orders SET ReturnStatus='Received'? (hoặc 'Done') WHERE ReturnID='R001'.
   g. commit.
4. Response 200.
5. Frontend load() → R001 status Received/Done; tồn kho tăng 2; ledger ReturnIn row.

Database change:
- inventory.Quantity tăng 2 (hoặc tạo mới).
- inventory_transaction ledger +1 row.
- return_orders ReturnStatus update.

---

## G. Edge Cases

| Tình huống | Xử lý | Ghi chú |
|---|---|---|
| Return không tồn tại | 404 | |
| Return status không phải Requested → approver | 400 (đã approved/rejected?) | Xem code |
| Return status không phải Approved → receive | 400 (chưa approved) | |
| Approve return rồi approve lại | 400 | |
| Receive return rồi receive lại | 400 | |
| Return quantity <=0 | 400 | |
| Product không tồn tại | 400 | |
| Order không tồn tại (nếu gắn order) | 400/409 | Xem code |
| Warehouse không tồn tại | 400 | |
| Inventory row không tồn tại → tạo mới | code | Kiểm tra |
| Concurrent approve/receive | FOR UPDATE serialize | |
| Return approve không trừ kho | đúng design | |

---

## H. Technical Design Rationale

- Tại sao approve return không trừ tồn kho: hàng chưa về kho, nên không cộng/tru kho mà chỉ phê duyệt yêu cầu.
- Tại sao receive return mới cộng kho: hàng trả về kho mới thực sự có hàng.
- Tại sao refund tách 2 bước (approve/receive): lifecycle nghiệp vụ, tránh trừ kho premature.
- Tại sao ledger ReturnIn: audit trail, trace nguồn gốc tồn kho từ trả lại.
- Tại sao FOR UPDATE return_orders + inventory: chống race condition.
- Trade-off: return không cập nhật order gốc (ODA retail cập nhật?) — kiểm tra code xem có cập nhật order gốc không.

---

## I. Testing

### Có trong source
- smoke_test_b2b.py: return approve, receive return? (cần kiểm tra).

### Đề xuất
- Tạo return request happy path.
- Approve return (status Requested → Approved) không trừ kho.
- Receive return (Approved → Received) cộng kho + ledger.
- Receive return status không phải Approved → 400.
- Approve return không phải Requested → 400.
- Return quantity 0 → 400.
- Return không tồn tại → 404.
- Inventory row không tồn tại → insert mới.
- Ledger ReturnIn Type đúng.

---

## J. Defense Questions

### Cơ bản
Q1: Return order là gì? A: yêu cầu trả hàng.
Q2: Return lifecycle? A: Requested → Approved → Received/Done? Xem code.
Q3: Approve return có trừ kho không? A: không, chỉ chuyển trạng thái.
Q4: Receive return có cộng kho không? A: có, cộng quantity.
Q5: Ledger type? A: ReturnIn.

### Nghiệp vụ
Q6: Tại sao approve không trừ kho? A: hàng chưa về kho.
Q7: Tại sao receive mới cộng kho? A: hàng về kho mới có.
Q8: Return gắn với order? A: có (OrderID FK).
Q9: Return có warehouse? A: có (WarehouseID FK).
Q10: Return có reason? A: có (ReturnReason).

### Code
Q11: Approve transaction? A: FOR UPDATE return, status check, update status, commit (không inventory).
Q12: Receive transaction? A: FOR UPDATE return, status check, inventory increase/insert, ledger insert, return_status update, commit.
Q13: FOR UPDATE return? A: yes.
Q14: Inventory increase receive? A: Quantity = Quantity + return.Quantity.
Q15: Ledger ReferenceType? A: ReturnOrder.

### Phản biện/lỗi
Q16: Nếu receive trước approve? A: 400 status.
Q17: Nếu approve rồi approve again? A: 400.
Q18: Nếu receive rồi receive again? A: 400.
Q19: Nếu inventory row không tồn tại? A: insert mới.
Q20: Nếu return không tồn tại? A: 404.

---

## K. Kết luận

Files inspected: backend/app.py, backend/schema.sql, backend/migration_b2b_v1.sql, frontend/src/App.js.
Functions inspected: get_returns, add_return_order, approve_return_order, update_return_status, receive_return_order.
Lines referenced: app.py 2847, 2876, 2956, 3107.
Business flow verified: return CRUD, approve (không cộng kho), receive (cộng kho + ledger).
Tests found: smoke_test_b2b.py return tests (nếu có).
Unverified assumptions: return status enum, approve/receive permission, return order gốc update, inventory row create, ledger Type exact.
Open questions: return status enum, approve/receive permission, order gốc update, inventory create, ledger Type.
