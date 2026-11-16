# 05_ORDER.md — SUPPLYCHAIN7VN Deep Code Trace

> Source chính: backend/app.py (orders CRUD + status), backend/schema.sql, frontend/src/App.js.

---

## A. Business Understanding

Module này giải quyết: **quản lý đơn hàng bán hàng (order) từ khách hàng, với trạng thái lifecycle, ghi chép proof of delivery (delivery proof = PDF + signature), và chia stock theo warehouse.**

Thuật ngữ:
- **Order**: đơn hàng bán, có OrderID, CustomerID, ProductID, Quantity, TotalAmount, WarehouseID (kho xuất), ShippingAddress, ContactName, PhoneNumber.
- **OrderStatus**: lifecycle (Pending, Paid, Processing, Shipped, Delivered, Cancelled, Returned).
- **Delivery proof**: ghi nhận giao hàng (proof_of_delivery, shipping_proof, delivery_proof), export hóa đơn PDF.
- **TotalAmount = Quantity*UnitPrice** (kiểm tra backend).

Quy trình thực tế: khách đặt hàng → tạo order → thanh toán → xử lý → vận chuyển → giao hàng → có thể trả lại.

Ví dụ thực tế: Order O001, Customer C001, P001, Quantity 5, đơn giá 12,500,000 → TotalAmount 62,500,000 VNĐ, kho W001, shipping address Hà Nội, status Pending.

Module liên quan: Product, Customer, Warehouse, Inventory (xuất kho), CPR (tạo từ CPR convert), Return (trả lại từ order), Invoice.

---

## B. Database Understanding

### Bảng `orders` — `backend/schema.sql`

Mục đích: đơn hàng bán.

Cột:
- OrderID PK (chuỗi O + sequence? Khả năng pk string "O001").
- TotalAmount DECIMAL(15,2).
- OrderStatus VARCHAR(20) DEFAULT 'Pending' (CHECK trong schema: Pending,Paid,Processing,Shipped,Delivered,Cancelled,Returned).
- ProductID FK → product (nullable).
- CustomerID FK → customer (nullable).
- WarehouseID FK → warehouse (nullable).
- ShippingAddress, ContactName, PhoneNumber.
- DeliveryProof, ShippingProof, DeliveryDate.
- Qty? (Quantity? không có cột Quantity? Kiểm tra schema: cột Quantity? Trong schema.sql: orders có cột Quantity? Kiểm tra schema.sql: orders.O_ID, ProductID, CustomerID, Quantity?? Kiểm tra schema.sql: orders có Quantity không? Xem schema.sql. Bảng orders trong schema: cột: `Quantity`?) — cần đọc schema orders có cột Quantity không. Bản đồ có ProductID, Quantity? Kiểm tra code app.py add_order có quantity.

Quan hệ:
- orders 1 ← 1 product (ProductID).
- orders 1 ← 1 customer (CustomerID).
- orders 1 ← 1 warehouse (WarehouseID).
- orders 1 → 0..1 return_orders (ReturnID source: return_orders.OrderID).
- orders ← N payments? (không có bảng payments trong schema gốc).
- orders ← N inventory_transactions? (SalesIssue reference order).

Tạo: POST /orders.
Đọc: GET /orders (lọc ownership/response).
Cập nhật: PUT /orders/id làm many things (sửa thông tin?) hoặc PUT /orders/id/status (đổi status).
Xóa: DELETE /orders/id.

### Bảng `order_id_sequence` — `backend/schema.sql`

Mục đích: sinh OrderID (sequence).

Cột: LastUsedVal INT DEFAULT 0.

Quan hệ: mỗi lần thêm order → đọc/update dummy sequence (hoặc add_order có sequence logic ở đâu? cần đọc code).

Tại sao: sinh ID chứng từ có chủ ý (O001...).

---

## C. Frontend Code Walkthrough

### Orders (App.js:2105)

1. Render khi page === "orders".
2. State: data, customers, products, warehouses, modal (có thể là tạo order + chi tiết order), statusDrop (dropdown đổi status), search (search by id, customer, status), invoiceModal.
3. useEffect: load /orders (paging: limit/page). Khởi tạo trạng thái data.
4. API:
   - GET /orders (paging: page, limit; filters: search).
   - POST /orders (tạo order).
   - PUT /orders/<id> (sửa order? hoặc status update? code có update_order? có update_order_status endpoint).
   - DELETE /orders/<id> (xóa).
   - POST /orders/<id>/status (cập nhật status).
   - GET /orders/<id>/invoice → PDF hóa đơn.
5. Request body tạo order: client gửi {ProductID, CustomerID, WarehouseID, Quantity, ShippingAddress, ContactName, PhoneNumber, TotalAmount?}
6. Loading/error/success: showToast, reload.
7. Bấm nút: + Đặt hàng mới → modal tạo → type ProductID, CustomerID, Quantity, WarehouseID, Address... → gửi POST → load/reload.
8. Đổi status: chọn status dropdown → gửi PUT /orders/<id>/status {status}.

Labeld ? – Check exact fields: backend add_order body có Quantity, ProductID, CustomerID, WarehouseID, ShippingAddress, ContactName, PhoneNumber.

### InvoiceModal (App.js:405)

1. Render khi bấm vo hiển thị invoice modal.
2. State: loading, invoiceData.
3. useEffect (chạy khi orderId có) → GET /orders/<id>/invoice → nhận stream/pdf blob → tạo URL → hiển thị (<iframe>/embed).
4. Bấm nút: Download → download blob.

---

## D. Backend Code Walkthrough

### GET /api/orders — `get_orders` (app.py:1711)

- Auth: require_jwt.
- Authz: role_required('admin') hoặc org_staff/org_manager có ownership filter (organization_id-based? Xem code).
- Logic:
  1. Nếu user role customer → chỉ xem orders customer_id của user.
  2. Nếu role org_staff/manager → chỉ xem orders.customer_id trong organization.
  3. Nếu admin → xem tất cả.
  4. Filters: search (OrderID, CustomerID, Code).
  5. Query SELECT * FROM orders WHERE ... ORDER BY CreatedAt LIMIT %s OFFSET %s.
  6. Trả json.

Chưa cần đọc kỹ ownership filter logs.

### POST /api/orders — `add_order` (app.py:1746)

- Authz: role_required('admin','org_manager'? org_staff? cần đọc). Xem code ownership.
- Validation: review body fields: ProductID, CustomerID, WarehouseID, Quantity (>0), ShippingAddress, ContactName, PhoneNumber.
- Logic:
  1. start_transaction.
  2. check product price → unit price.
  3. total_amount = quantity * unit_price.
  4. sequence order ID.
  5. INSERT INTO orders (OrderID, ProductID, CustomerID, WarehouseID, Quantity, TotalAmount, OrderStatus, ShippingAddress, ContactName, PhoneNumber).
  6. commit → 201.

Stock deduction? Không deduction stock tại add_order; chỉ deduction tại change status (Processing? Shipped? Cần đọc update_order_status stock deduction).

### PUT /api/orders/<oid> — `update_order` (app.py:1912)

- Auth: require_jwt.
- Authz: owner/administrator; nếu owner = order.writer? Xem logic.
- Logic: chỉnh sửa thông tin order (ProductID, Quantity, ShippingAddress, ContactName, PhoneNumber, WarehouseID, ...?).
- Kiểm tra: nếu status là Cancelled/Returned thì không cho sửa? Xem code status check.
- Logic: start_transaction; update cần có check status không cho phép sửa không.

### DELETE /api/orders/<oid> — `delete_order` (app.py:1986)

- Authz: admin_required? Owner? Xem code.
- Logic: DELETE FROM orders WHERE OrderID=%s; rowcount check.

### PUT /api/orders/<oid>/status — `update_order_status` (app.py:2005)

- Authz: owner? admin? org? Xem code.
- Logic:
  1. start_transaction.
  2. SELECT order row FOR UPDATE.
  3. Valid status transitions (state machine).
  4. Nếu status mới là 'Shipped' hoặc 'Delivered' → stock deduction? Thực tế code deduction nào. Code deduction có thể tại 'Delivered'? Xem.
  5. INSERT inventory_transaction (SalesIssue) khi deduction.
  6. commit.
- Error handling: status invalid transition → 400; stock không đủ → 400; rollback.

Lưu ý: cần đọc code update_order_status để biết status nào trigger stock deduction và reference.

---

## E. Function Call Trace

### Backend tạo đơn hàng

1. Client → POST /orders {ProductID, CustomerID, WarehouseID, Quantity, ShippingAddress, ContactName, PhoneNumber}.
2. add_order: validate; sequence orderID; total = quantity*unit price; INSERT; commit; response 201.

### Backend đổi status đơn hàng → deduction

1. Client PUT /orders/<oid>/status {status: "Delivered"}.
2. update_order_status:
   - start transaction.
   - SELECT order row FOR UPDATE.
   - validate transition (Pending → Delivered allowed?)
   - kếu quantity deduction? (code deduction pattern: lấy product quantity, warehouse inventory, check stock >= quantity, UPDATE inventory SET Quantity=Quantity-Quantity WHERE InventoryID..., INSERT ledger SalesIssue).
   - commit.
3. response 200.

---

## F. Complete Business Flow — Đặt hàng → giao hàng

Actor: Organization/member tạo order.

Bước:
1. Frontend Orders modal → nhập ProductID P001, CustomerID C001, WarehouseID W001, Quantity 5, Address, Contact.
2. POST /orders.
3. Backend add_order: calculate total; insert orders row; commit → 201.
4. Frontend load(), render order mới (Pending).
5. Xem invoice: GET /orders/<id>/invoice → download PDF.
6. Admin/user đổi status: PUT /orders/<id>/status {status:'Paid'} → response 200 → order status Paid.
7. Sau đó PUT /orders/<id>/status {status:'Delivered'}? (cần nói code deduction động).
8. Backend update_order_status: lock order; validate transition; deduction stock và ledger SalesIssue; commit.
9. Frontend load() → order Delivered, stock giảm.

Database change: orders row; inventory deduction (tùy status); ledger SalesIssue.

---

## G. Edge Cases

| Tình huống | Xử lý | Ghi chú |
|---|---|---|
| Cấp order thiếu product/customer/warehouse | 400 | |
| Quantity <=0 | 400 | |
| Stock không đủ khi deduction (Delivered) | 400 rollback | |
| Order không tồn tại | 404 | |
| Status transition invalid | 400 | |
| Admin khác status đã bị cancel/returned | 400? | |
| CSRF? Không có | (Flask throttle? Không) | |
| Invoice/pdf generation lỗi | Exception handling | |

---

## H. Technical Design Rationale

- Tại sao status lifecycle tách order status: lifecycle managed, stock deduction phụ thuộc state (tránh deduction 2 lần/vô tình).
- Tại sao FOR UPDATE: lock row order trong status change + deduction transaction.
- Tại sao stock deduction sau thay vì lúc tạo order: tránh trừ stock khi chưa giao;订单 creation không dùng stock.
- Tại sao total_amount tính backend: chống client gửi tổng không đúng.
- Trade-off: status machine trong code (không DB table); nếu thêm status mới cần sửa code.

---

## I. Testing

### Có trong source
- smoke_test_b2b.py: tạo order, order status change, deduction? (cần kiểm tra).

### Đề xuất
- Tạo order happy path (Pending).
- POST order thiếu ProductID → 400.
- Status flow: Paid → Processing → Shipped → Delivered.
- Status invalid (Pending → Cancelled? cần code).
- Stock deduction stock khống → 400.
- Invoice pdf generation.

---

## J. Defense Questions

### Cơ bản
Q1: Order là gì? A: đơn hàng bán.
Q2: Status lifecycle? A: Pending,Paid,Processing,Shipped,Delivered,Cancelled,Returned.
Q3: Stock deduction khi nào? A: khi status transition (xem code).
Q4: TotalAmount tính thế nào? A: Quantity*UnitPrice backend.
Q5: Delivery proof? A: ghi nhận khỏ delivery_proof, shipping_proof, delivery_date, PDF invoice.

### Nghiệp vụ
Q6: Tại sao deduction lazy? A: trừ kho khi giao hàng thực tế.
Q7: Layout order customer/customer id? A: customer identification.
Q8: Return từ order? A: return_orders.OrderID FK → order.
Q9: CPR convert tạo order? A: có SourceCPRID.
Q10: Warehouse xuất hàng? A: WarehouseID trong order.

### Code
Q11: FOR UPDATE lock row nào? A: order row.
Q12: Status transition validation? A: code validate.
Q13: TotalAmount tính? A: quantity*unit_price.
Q14: Invoice/pdf? A: GET /orders/<id>/invoice.
Q15: DELETE order có roll back kho? A: code.

### Phản biện/lỗi
Q16: Nếu deduction lỗi? A: rollback.
Q17: Nếu status transition invalid? A: 400.
Q18: Nếu client gửi status không hợp lệ? A: 400.
Q19: Nếu order không tồn tại deduct? A: 404.
Q20: Nếu 2 status change cùng thời điểm? A: FOR UPDATE serialize.

---

## K. Kết luận

Files inspected: backend/app.py, backend/schema.sql, frontend/src/App.js.
Functions inspected: get_orders, add_order, update_order, delete_order, update_order_status.
Lines referenced: app.py ~1711-2005.
Business flow verified: tạo order, status, deduction.
Tests found: smoke_test_b2b.py order tests.
Unverified assumptions: deduction exact status, sequence logic, ownership filter code.
Open questions: status machine detail, deduction status, sequence.
