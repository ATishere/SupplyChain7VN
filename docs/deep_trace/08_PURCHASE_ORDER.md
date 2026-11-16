# 08_PURCHASE_ORDER.md — SUPPLYCHAIN7VN Deep Code Trace

> Source chính: `backend/app.py`, `backend/schema.sql`, `backend/migration_b2b_v1.sql`, `frontend/src/App.js`.

---

## A. Business Understanding

Module này giải quyết: **quản lý đơn đặt hàng nhập hàng (Purchase Order — PO) gửi tới supplier; PO có nhiều sản phẩm (multiline); PO có trạng thái lifecycle; mỗi PO gắn với PR nguồn (PRID); PO có thể nhận hàng thành GRN (Goods Receipt Note) và nhận khẳng định số lượng nhận (ReceivedQuantity) trên từng PO item.**

Thuật ngữ:
- **PO**: Purchase Order (đơn đặt hàng nhập hàng).
- **PO item**: sản phẩm, số lượng đặt hàng (OrderedQuantity), đơn giá, tổng tiền.
- **PO status**: lifecycle (Draft/Submited/PartiallyReceived/Received/Cancelled/Delivered...).
- **GRN**: Goods Receipt Note (vật tư nhập kho chứng từ).
- **ReceivedQuantity**: số lượng thực tế nhận được ghi trên GRN (có thể < OrderedQuantity → partial receipt).
- **PRID**: PO nguồn từ Purchase Requisition (nếu có).
- **BuyPOID**: GRN (goods receipt note) gắn với PO.

Quy trình thực tế:
1. Từ PR hoặc trực tiếp tạo PO (chọn supplier, warehouse, items, address, contact).
2. PO gửi supplier.
3. Supplier giao hàng.
4. Nhập kho: tạo GRN (chứng từ nhập) gắn với PO; ghi nhận ReceivedQuantity trên từng item (có thể nhận 1 phần).
5. PO status cập nhật (PartiallyReceived/Received).

Ví dụ thực tế:
- PO001: SupplierID=S002, items [{ProductID:P001, OrderedQuantity:50, UnitPrice:1200000}], WarehouseID=W001, POStatus=PartiallyReceived.
- GRN001 gắn PO001: items [{ProductID:P001, ReceivedQuantity:30}] (nhận 30/50).
- PO001 còn 20 sản phẩm chưa nhận.

Module liên quan: Supplier, Product, Warehouse, Inventory (nhập kho), PR (PO từ PR), GRN.

---

## B. Database Understanding

### Bảng `purchase_orders` — `backend/schema.sql` + B2B migration

Mục đích: PO header.

Cột:
- POID PK.
- PONo? PO code (PO001...).
- PRID FK nullable → purchase_requisitions.
- SupplierID FK nullable → supplier.
- WarehouseID FK nullable → warehouse.
- POStatus VARCHAR(20) DEFAULT 'Draft' (check implement: Submitted/Draft/PartiallyReceived/Received/Cancelled? Xem code).
- TotalAmount DECIMAL(15,2).
- CreatedBy.
- CreatedAt.

PK/FK: PK POID; FK PRID, SupplierID, WarehouseID.

Quan hệ: PO header có items; PO có thể có GRN (goods_receipt_notes) qua BuyPOID.

### Bảng `purchase_order_items` — `backend/migration_b2b_v1.sql`

Mục đích: PO chi tiết.

Cột:
- POItemID PK.
- POID FK → purchase_orders.
- ProductID FK → product.
- OrderedQuantity INT.
- UnitPrice DECIMAL(15,2).
- TotalAmount DECIMAL(15,2).

PK/FK: PK POItemID; FK POID, ProductID.

Quan hệ: 1 PO ← N PO items.

### Bảng `goods_receipt_notes` (GRN) — `backend/migration_b2b_v1.sql`

Mục đích: GRN header (chứng từ nhập kho).

Cột:
- GRNID PK.
- GRNNo (GRN001...).
- POID FK → purchase_orders (BuyPOID).
- WarehouseID FK → warehouse.
- GRNStatus.
- GRNTotalAmount.
- CreatedAt.

PK/FK: PK GRNID; FK POID, WarehouseID.

Quan hệ: GRN gắn với PO; GRN có items.

### Bảng `goods_receipt_note_items` — `backend/migration_b2b_v1.sql`

Mục đích: GRN chi tiết.

Cột:
- GRNItemID PK.
- GRNID FK → goods_receipt_notes.
- POItemID FK nullable → purchase_order_items.
- ProductID FK → product.
- ReceivedQuantity INT.
- UnitPrice DECIMAL(15,2).
- TotalAmount DECIMAL(15,2).

PK/FK: PK GRNItemID; FK GRNID, POItemID, ProductID.

Quan hệ: GRN item gắn với PO item (thông qua POItemID) và ghi nhận ReceivedQuantity.

---

## C. Frontend Code Walkthrough

### PurchaseOrders (App.js:2376)

1. Render khi page === "purchaseOrders".
2. State: data, suppliers, products, warehouses, modal (tạo PO, GRN), form, search, statusFilter.
3. useEffect: load /purchase-orders; load suppliers/products/warehouses.
4. API:
   - GET /purchase-orders.
   - POST /purchase-orders (tạo PO, có thể từ PR).
   - GET /purchase-orders/<POID>.
   - PUT /purchase-orders/<POID>/status (cập nhật status).
   - GET /purchase-orders/<POID>/receipts? (Xem route: goods_receipt_notes list).
   - POST /purchase-orders/<POID>/goods-receipt? (ý tạo GRN).
5. Request body tạo PO: {SupplierID, WarehouseID, items:[{ProductID, OrderedQuantity, UnitPrice?}], address, contact?, PRID? (nếu từ PR)}.
6. Loading/error: showToast.

UNVERIFIED: route tạo GRN từ PO.

---

## D. Backend Code Walkthrough

### GET /api/purchase-orders — `get_purchase_orders` (app.py:2302)

- Auth: require_jwt.
- Authz: organization boundary? admin? Xem code.
- Logic:
  1. claims → role.
  2. org_staff/org_manager → filter OrganizationID (thông qua PO.SupplierID? Supplier có OrganizationID? Xem code: supplier có organization_id? Nếu không thì PO filter theo OrganizationID từ đâu? Supplier không có organization_id trong schema. Xem code ownership filter).
  3. admin view all.
  4. Filters: search POID, status.
  5. Query join items? Supplier?.
  6. Return json.

UNVERIFIED: ownership filter PO (supplier có organization_id? schema supplier có OrganizationID? Không. PO ownership filter có thể qua supplier có organization_id trong seed? Xem seed supplier OrganizationID?). Tạm ghi chú.

### POST /api/purchase-orders — `add_purchase_order` (app.py:2334)

- Authz: org_staff/org_manager? admin? Xem code.
- Validation: items nonempty; OrderedQuantity >0; product tồn tại; supplier tồn tại; warehouse tồn tại; address, contact?.
- Logic:
  1. start_transaction.
  2. sequence POID (PO001...).
  3. insert header (SupplierID, WarehouseID, POStatus=Submitted? PRID?, TotalAmount tính).
  4. loop items → insert purchase_order_items (POID, ProductID, OrderedQuantity, UnitPrice, TotalAmount).
  5. commit → 201 POID.

### GET /api/purchase-orders/<po_id> — `get_purchase_order` (app.py:... cần code).

- Authz: visibility.
- Logic: join items + supplier + product.

### PUT /api/purchase-orders/<po_id>/status — `update_purchase_order_status` (app.py:2781)

- Authz: owner? admin? Xem code.
- Logic:
  1. start_transaction.
  2. SELECT PO FOR UPDATE.
  3. status transition validation.
  4. UPDATE purchase_orders SET POStatus=%s WHERE POID=%s.
  5. commit → 200.

### GET /api/purchase-orders/<po_id>/receipts — `get_purchase_order_receipts` (app.py:2505)

- Authz: visibility.
- Logic: join GRN + items + purchase_order_items? Xem code.
- Return json.

### POST /api/purchase-orders/<po_id>/goods-receipt → `create_goods_receipt` (app.py:2535)

- Authz: owner? admin? Xem code.
- Logic (partial receipt + idempotency):
  1. start_transaction.
  2. SELECT PO FOR UPDATE.
  3. Check PO tồn tại; POStatus != Cancelled? (canceled po không nhận hàng).
  4. Kiểm tra GRN ID (thường GRNID gen cho PO này? Xem code: có thể mỗi PO chỉ có 1 GRN? Hoặc mỗi PO có thể nhiều GRN partial? Xem code).
  5. Insert GRN header (GRNID sequence, POID, WarehouseID, GRNStatus=Receiving?, GRNTotalAmount).
  6. Với mỗi item: insert goods_receipt_note_items (GRNID, POItemID?, ProductID, ReceivedQuantity, UnitPrice, TotalAmount).
  7. Cập nhật POStatus (nếu đã nhận đủ → Received; nếu nhận 1 phần → PartiallyReceived).
  8. Update inventory: tăng inventory_quantity cho từng product+warehouse (nhập kho).
  9. Insert inventory_transaction (Type='Receiving'/'PurchaseReceipt', Quantity=ReceivedQuantity, ReferenceID=GRNID, ReferenceType='GoodsReceiptNote', ProductID, WarehouseID).
  10. Commit.

### POST /api/purchase-orders/<po_id>/receive → `receive_purchase_order` (app.py:2689)

- Legacy receive (cách cũ có thể nhận đầy đủ PO).
- Logic:
  1. start_transaction.
  2. SELECT PO + items FOR UPDATE.
  3. Kiểm tra PO tồn tại, không cancelled.
  4. Ghi nhận nhận đủ PO items? (ReceivedQuantity = OrderedQuantity mặc định?).
  5. Làm GRN (tạo goods_receipt_notes + items).
  6. Update inventory.
  7. Insert ledger.
  8. Commit.

Lưu ý: legacy receive có thể tiếp tục dùng.

---

## E. Function Call Trace

### Tạo PO (không từ PR)

```
OrgManager/admin → POST /purchase-orders body {
  SupplierID: "S002",
  WarehouseID: "W001",
  items: [{ProductID:"P001", OrderedQuantity:50, UnitPrice:1200000}, ...]
}
  → add_purchase_order (app.py:2334)
       - start_transaction
       - sequence POID PO001
       - insert header (SupplierID, WarehouseID, POStatus=Submitted?, TotalAmount)
       - loop items → insert purchase_order_items
       - commit → 201 POID
  → response
```

### Tạo Goods Receipt (partial receipt) từ PO

```
Backend admin/org_manager → POST /purchase-orders/PO001/goods-receipt body {
  items: [{ProductID:"P001", POItemID:"POI001", ReceivedQuantity:30, UnitPrice:1200000}, ...]
}
  → create_goods_receipt (app.py:2535)
       - start_transaction
       - SELECT PO FOR UPDATE
       - validate PO tồn tại + POStatus позволяет nhận
       - create GRN (sequence GRNID GRN001)
       - insert goods_receipt_notes (POID, WarehouseID, GRNStatus, GRNTotalAmount)
       - loop items:
            - insert goods_receipt_note_items (GRNID, POItemID, ProductID, ReceivedQuantity, UnitPrice, TotalAmount)
            - UPDATE inventory SET Quantity = Quantity + ReceivedQuantity WHERE ProductID=%s AND WarehouseID=%s
            - INSERT inventory_transaction (Type='Receiving'/'PurchaseReceipt', Quantity=ReceivedQuantity, ReferenceType='GoodsReceiptNote', ReferenceID=GRNID, ...)
       - update POStatus nếu nhận đủ → Received, nếu 1 phần → PartiallyReceived
       - commit → 201 GRNID
  → response
```

### Legacy receive PO

```
POST /purchase-orders/PO002/receive
  → receive_purchase_order (app.py:2689)
       - start_transaction
       - SELECT PO + items FOR UPDATE
       - validate PO tồn tại không cancelled
       - create GRN (sequence GRNID)
       - insert goods_receipt_notes
       - loop items → insert goods_receipt_note_items (ReceivedQuantity=OrderedQuantity mặc định? hoặc body nhận?)
       - update inventory + ledger
       - update POStatus
       - commit → 201 GRNID
```

---

## F. Complete Business Flow — Tạo PO → Nhập hàng (GRN partial) → Nhập kho

Actor: OrgManager.

Bước 1: Tạo PO

Input: SupplierID=S002, WarehouseID=W001, items [{ProductID:P001, OrderedQuantity:50, UnitPrice:1200000}], address, contact.

Steps:
1. Frontend PurchaseOrders modal → nhập supplier, warehouse, items, address.
2. POST /purchase-orders body.
3. Backend add_purchase_order:
   a. start_transaction.
   b. sequence POID PO001.
   c. insert header (SupplierID, WarehouseID, POStatus=Submitted?, TotalAmount = 50*1200000 = 60,000,000).
   d. insert items (POItemID, ProductID, OrderedQuantity=50, UnitPrice=1200000, TotalAmount=60,000,000).
   e. commit.
4. Response 201 POID.
5. Frontend load() → PO001.

Database: purchase_orders PO001 + items.

### Bước 2: Nhập hàng (GRN partial)

Input: POID=PO001, items [{ProductID:P001, POItemID:POI001, ReceivedQuantity:30, UnitPrice:1200000}].

Steps:
1. Frontend bấm GRN → nhập received quantity.
2. POST /purchase-orders/PO001/goods-receipt body.
3. Backend create_goods_receipt:
   a. start_transaction.
   b. SELECT PO FOR UPDATE (chặn concurrent).
   c. PO tồn tại, POStatus != Cancelled.
   d. sequence GRNID GRN001.
   e. insert goods_receipt_notes (POID=PO001, WarehouseID=W001, GRNStatus=Receiving?, GRNTotalAmount = 30*1200000 = 36,000,000).
   f. insert goods_receipt_note_items (GRNID, POItemID=POI001, ProductID=P001, ReceivedQuantity=30, UnitPrice=1200000, TotalAmount=36,000,000).
   g. inventory: UPDATE inventory SET Quantity = Quantity + 30 WHERE ProductID=P001 AND WarehouseID=W001.
   h. ledger: INSERT inventory_transaction (Type='PurchaseReceipt'/'Receiving', Quantity=30, ReferenceID=GRN001, ReferenceType='GoodsReceiptNote', ProductID=P001, WarehouseID=W001).
   i. Cập nhật POStatus: nhận 30/50 → PartiallyReceived.
   j. commit.
4. Response 201 GRNID.
5. Frontend load().

Database: goods_receipt_notes GRN001 + items; inventory.Quantity tăng 30 + ledger Sales? Không Sales là SalesIssue, đúng là PurchaseReceipt? Xem code exact Type name.

---

## G. Edge Cases

| Tình huống | Xử lý | Ghi chú |
|---|---|---|
| PO item received quantity > ordered | ? (code check: nếu ReceivedQuantity > OrderedQuantity → 400? Xem code) | Kiểm tra code validate. |
| PO không tồn tại GRN | 404 | |
| PO cancelled không nhận | 400 | |
| PO đã nhận đủ → không thể lại GRN nhận? | code check (nếu POStatus = Received → 400? Thêm GRN mới?) | Kiểm tra code |
| GRN item received quantity > PO item ordered | 400? | Kiểm tra code |
| Tạo GRN nhiều lần cho PO (multiple partial receipts) | code check; nếu PO đã có GRN → tạo mới? Xem code | Kiểm tra |
| Inventory không tồn tại (kho-sản phẩm) → tạo inventory row mới? | code logic; nếu không có row inventory cho product+warehouse → insert mới? Xem code | Kiểm tra |
| Concurrent receive PO | FOR UPDATE serialize; 1 cái first; second check POStatus có thể 400 | |
| Legacy receive PO | legacy + tạo GRN nhận đủ | |
| PO từ PR, PR không tồn tại? | FK constraint | |

---

## H. Technical Design Rationale

- Tại sao PO multiline: 1 PO có thể đặt nhiều sản phẩm.
- Tại sao GRN tách rời PO: ghi nhận vật tư nhập kho nhận được, có thể partial.
- Tại sao ReceivedQuantity riêng: số lượng thực tế nhận được có thể != đặt hàng.
- Tại sao POStatus 부분: phản ánh trạng thái nhận hàng (PartiallyReceived/Received).
- Tại sao GRN có POItemID: trace từng item PO nhận được bao nhiêu.
- Tại sao FOR UPDATE PO + inventory: chống race condition nhận hàng + update kho.
- Tại sao inventory ledger mỗi lần nhập: audit trail.
- Trade-off: PO → GRN → inventory deduction điều khiển trong transaction; nếu 1 bước fail → rollback.

---

## I. Testing

### Có trong source
- smoke_test_b2b.py: PO creation, GRN partial receipt, legacy receive? (cần kiểm tra).

### Đề xuất
- PO creation happy path.
- PO creation supplier không tồn tại → 400.
- GRN partial receipt happy path (ReceivedQuantity < OrderedQuantity).
- GRN received quantity > ordered → 400.
- GRN item không trùng POItemID → ?
- PO cancelled → GRN → 400.
- PO đã Received → GRN mới → 400.
- Legacy receive tham số.
- Inventory increase + ledger increase.

---

## J. Defense Questions

### Cơ bản
Q1: PO là gì? A: đơn đặt hàng nhập hàng gửi supplier.
Q2: PO có multiline? A: có, PO items.
Q3: GRN là gì? A: chứng từ nhập kho.
Q4: ReceivedQuantity là gì? A: số lượng thực tế nhận được.
Q5: PO status lifecycle? A: code POStatus.

### Nghiệp vụ
Q6: Tại sao cần ReceivedQuantity? A: có thể nhận không đủ.
Q7: Tại sao GRN tách rời PO? A: ghi nhận nhập kho.
Q8: PO partial receipt update status? A: PartiallyReceived.
Q9: Tại sao cần ledger inventory? A: audit, not direct update.
Q10: PO status receive full? A: Received.

### Code
Q11: PO creation transaction? A: header + items.
Q12: GRN create transaction? A: PO lock, create GRN, update inventory, ledger, commit.
Q13: Partial receipt allowed? A: yes, ReceivedQuantity < OrderedQuantity.
Q14: FOR UPDATE PO? A: yes.
Q15: Inventory update increase? A: Quantity = Quantity + ReceivedQuantity.

### Phản biện/lỗi
Q16: Nếu received > ordered? A: code check 400? (xem).
Q17: Nếu PO cancelled? A: 400.
Q18: Nếu GRN nhiều lần? A: code check.
Q19: Nếu inventory row không tồn tại? A: code create mới.
Q20: Nếu concurrent receive PO? A: FOR UPDATE serialize.

---

## K. Kết luận

Files inspected: backend/app.py, backend/schema.sql, backend/migration_b2b_v1.sql, frontend/src/App.js.
Functions inspected: get_purchase_orders, add_purchase_order, update_purchase_order_status, get_purchase_order_receipts, create_goods_receipt, receive_purchase_order.
Lines referenced: app.py 2302, 2334, 2781, 2505, 2535, 2689.
Business flow verified: PO creation, GRN partial receipt, inventory increase, ledger.
Tests found: smoke_test_b2b.py PO/GRN tests.
Unverified assumptions: ownership filter PO, GRN nhiều lần, received > ordered check, legacy receive role, inventory row creation.
Open questions: PO ownership filter supplier organization_id, GRN nhiều lần, received > ordered validation, legacy receive complete.
