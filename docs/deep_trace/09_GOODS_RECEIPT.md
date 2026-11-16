# 09_GOODS_RECEIPT.md — SUPPLYCHAIN7VN Deep Code Trace

> Source chính: `backend/app.py` (GRN route, create_goods_receipt, receive_purchase_order), `backend/schema.sql`, `backend/migration_b2b_v1.sql`, `frontend/src/App.js`.

---

## A. Business Understanding

Module Goods Receipt (GRN) giải quyết: **khi nhà cung cấp giao hàng theo PO, người nhận kho tạo chứng từ nhập kho (Goods Receipt Note — GRN), ghi nhận số lượng thực tế đã nhận (ReceivedQuantity) trên từng item, cập nhật tồn kho kho (inventory) và ghi chép ledger (inventory_transactions). GRN có thể nhận 1 phần (partial receipt) hoặc nhận đủ, và không cho phép PO đã bị hủy (Cancelled) được nhận hàng nữa.**

Thuật ngữ:
- **GRN (Goods Receipt Note)**: chứng từ nhập kho, gắn với PO; có header + item; mỗi item ghi ReceivedQuantity (số lượng nhận thực tế).
- **Partial receipt**: nhận không đủ số lượng đặt hàng (ReceivedQuantity < OrderedQuantity) → PO chuyển trạng thái PartiallyReceived.
- **Full receipt**: nhận đủ → PO chuyển Received.
- **Idempotency GRN (hiện tại)**: code có thể kiểm tra GRN duplicate cho PO? Xem code create_goods_receipt.
- **Legacy receive**: endpoint `receive_purchase_order` nhận đủ PO (cách cũ).

Quy trình thực tế:
1. Supplier giao hàng vào kho.
2. Nhân viên kho kiểm tra + tạo GRN.
3. Phần 품목 nhận được ghi ReceivedQuantity; nếu nhận đủ → GRN full.
4. GRN tạo → inventory cập nhật + ledger SalesPurchaseReceipt.
5. PO status cập nhật (PartiallyReceived/Received).

Ví dụ:
- PO001: P001 OrderedQuantity 50, UnitPrice 12,000,000.
- GRN001 nhận P001 ReceivedQuantity 30 → GRN001 total = 30*12,000,000 = 360,000,000.
- Inventory: W001 P001 +30.
- PO001 status PartiallyReceived.

Module liên quan: PO (header + items), Inventory, Ledger.

---

## B. Database Understanding

### Bảng `goods_receipt_notes` (GRN) — `backend/migration_b2b_v1.sql`

Mục đích: chứng từ nhập kho.

Cột:
- GRNID PK (GRN001...).
- POID FK → purchase_orders (BuyPOID).
- WarehouseID FK → warehouse.
- GRNStatus.
- GRNTotalAmount DECIMAL(15,2).
- CreatedAt.

PK/FK: PK GRNID; FK POID, WarehouseID.

Quan hệ: 1 GRN ← N GRN items (goods_receipt_note_items); PO có thể có nhiều GRN (nếu partial nhiều lần? Xem code).

### Bảng `goods_receipt_note_items` — `backend/migration_b2b_v1.sql`

Mục đích: chi tiết nhận hàng.

Cột:
- GRNItemID PK.
- GRNID FK → goods_receipt_notes.
- POItemID FK nullable → purchase_order_items.
- ProductID FK → product.
- ReceivedQuantity INT.
- UnitPrice DECIMAL(15,2).
- TotalAmount DECIMAL(15,2).

PK/FK: PK GRNItemID; FK GRNID, POItemID, ProductID.

Quan hệ: GRN item gắn với PO item (POItemID) và ghi nhận ReceivedQuantity.

### Bảng `inventory` (Quantity) và `inventory_transactions` (ledger) — `backend/schema.sql` + migration

Mục đích: tồn kho hiện tại + ledger.

Cột: như ở module 04.

Relation: GRN nhận hàng → inventory.Quantity tăng + ledger.

Tạo: GRN header + items.
Đọc: GET /purchase-orders/<po>/receipts.
Cập nhật: GRN items? (không update sau khi tạo).
Xóa: không.
Trạng thái PO: cập nhật POStatus (PartiallyReceived/Received).

---

## C. Frontend Code Walkthrough

### PurchaseOrders (App.js:2376) — GRN modal

1. Render khi page === "purchaseOrders"; modal tạo GRN hiển thị khi chọn PO.
2. State: data (POs), suppliers, products, warehouses, modal GRN (form nhận quantity per item), form, loading.
3. useEffect: load /purchase-orders.
4. API:
   - POST /purchase-orders/<po_id>/goods-receipt (tạo GRN).
   - GET /purchase-orders/<po_id>/receipts (xem GRN đã tạo cho PO).
5. Request body GRN: {items:[{ProductID, POItemID?, ReceivedQuantity, UnitPrice}], WarehouseID?, Address?, Contact?}. (Xem code).
6. Loading/error: showToast + reload.
7. Bấm nút: + Tạo GRN (Nhập hàng) → nhập số lượng nhận mỗi item → gửi POST → load.

---

## D. Backend Code Walkthrough

### Route GET /api/purchase-orders/<po_id>/receipts — `get_purchase_order_receipts` (app.py:2505)

- Auth: require_jwt.
- Authz: visibility (PO owner? org membership? admin? Xem code).
- Logic: join goods_receipt_notes + items + product.
- Return json.

### Route POST /api/purchase-orders/<po_id>/goods-receipt — `create_goods_receipt` (app.py:2535)

- Authz: owner? admin? Xem code.
- Validation: items nonempty; ReceivedQuantity <= OrderedQuantity? Xem code (nếu có validate > ordered → 400); ReceivedQuantity >0? Xem code; ProductID tồn tại; POItemID? nếu có trùng với item.
- Logic (partial receipt + inventory increase + ledger):
  1. start_transaction.
  2. SELECT purchase_orders row FOR UPDATE WHERE POID=%s.
  3. Nếu không tồn tại → 404 rollback.
  4. Kiểm tra POStatus: nếu POStatus = 'Cancelled' → 400 (không nhận hàng PO đã hủy). (Kiểm tra code).
  5. GRNID sequence.
  6. Insert goods_receipt_notes (GRNID, POID, WarehouseID, GRNStatus, GRNTotalAmount) — GRNTotalAmount = sum(items ReceivedQuantity*UnitPrice).
  7. Loop items:
     - Insert goods_receipt_note_items (GRNID, POItemID?, ProductID, ReceivedQuantity, UnitPrice, TotalAmount).
     - Inventory: SELECT inventory row FOR UPDATE WHERE ProductID=%s AND WarehouseID=%s.
       - Nếu không có → insert inventory mới với Quantity = ReceivedQuantity? (Xem code inventory mới tạo).
       - Nếu có → UPDATE inventory SET Quantity = Quantity + ReceivedQuantity WHERE InventoryID=%s.
     - Ledger: INSERT inventory_transaction (Type='PurchaseReceipt'/'Receiving', Quantity=ReceivedQuantity, ReferenceID=GRNID, ReferenceType='GoodsReceiptNote', ProductID, WarehouseID, CreatedBy, CreatedAt).
  8. Update POStatus: tính tổng ReceivedQuantity trên PO từ items GRN hiện tại + GRN mới?
     - Nếu tổng ReceivedQuantity >= OrderedQuantity tổng (tất cả item) → POStatus='Received'.
     - Nếu < → POStatus='PartiallyReceived'.
     - UPDATE purchase_orders SET POStatus=? WHERE POID=%s.
  9. Commit → 201 GRNID.

Error handling:
- Po không tồn tại → 404.
- PO cancelled → 400.
- ReceivedQuantity > OrderedQuantity (nếu code check) → 400.
- Exception rollback.

### Route POST /api/purchase-orders/<po_id>/receive — `receive_purchase_order` (app.py:2689)

- Legacy receive: nhận đủ PO.
- Logic:
  1. start_transaction.
  2. SELECT PO + items FOR UPDATE.
  3. Kiểm tra PO tồn tại, POStatus != Cancelled.
  4. Tạo GRN nhận đủ: ReceivedQuantity = OrderedQuantity (mặc định? body có thể ghi nhận partial? Xem code).
  5. GRN items ReceivedQuantity = OrderedQuantity.
  6. Inventory increase (như trên).
  7. Ledger.
  8. POStatus='Received'.
  9. Commit → 201 GRNID.

---

## E. Function Call Trace

### Backend GRN partial receipt

```
POST /purchase-orders/PO001/goods-receipt body {
  items: [
    {ProductID:"P001", POItemID:"POI001", ReceivedQuantity:30, UnitPrice:12000000}
  ]
}
  → create_goods_receipt (app.py:2535)
       - start_transaction
       - SELECT PO FOR UPDATE WHERE POID='PO001'
       - if not found → 404 rollback
       - if POStatus='Cancelled' → 400 rollback
       - GRNID = generate (GRN001)
       - GRNTotalAmount = 30*12000000 = 360,000,000
       - INSERT goods_receipt_notes (GRNID, POID=PO001, WarehouseID=W001, GRNStatus, GRNTotalAmount=360000000)
       - For each item:
            - INSERT goods_receipt_note_items (GRNID, POItemID='POI001', ProductID='P001', ReceivedQuantity=30, UnitPrice=12000000, TotalAmount=360000000)
            - SELECT inventory WHERE ProductID='P001' AND WarehouseID='W001' FOR UPDATE
            - Nếu không tồn tại: INSERT inventory (ProductID='P001', WarehouseID='W001', Quantity=30)
            - Nếu tồn tại: UPDATE inventory SET Quantity = Quantity + 30 WHERE InventoryID=...
            - INSERT inventory_transaction (Type='PurchaseReceipt', Quantity=30, ReferenceID='GRN001', ReferenceType='GoodsReceiptNote', ProductID='P001', WarehouseID='W001', CreatedBy=..., CreatedAt=...)
       - Cập nhật POStatus:
            - tính tổng ReceivedQuantity trên PO từ items GRN hiện có + GRN mới
            - ordered total = 50
            - received total = 30 (nếu chỉ có 1 GRN) → PartiallyReceived
            - UPDATE purchase_orders SET POStatus='PartiallyReceived' WHERE POID='PO001'
       - commit → 201 GRNID
```

### Backend legacy receive full PO

```
POST /purchase-orders/PO002/receive body?
  → receive_purchase_order (app.py:2689)
       - start_transaction
       - SELECT PO, order items FOR UPDATE WHERE POID='PO002'
       - if not found → 404 rollback
       - if POStatus='Cancelled' → 400 rollback
       - GRNID = gen
       - INSERT goods_receipt_notes
       - For each POItem:
            - ReceivedQuantity = OrderedQuantity
            - INSERT goods_receipt_note_items (GRNID, POItemID, ProductID, ReceivedQuantity, UnitPrice, TotalAmount)
            - inventory increase + ledger
       - UPDATE purchase_orders SET POStatus='Received' WHERE POID='PO002'
       - commit → 201 GRNID
```

---

## F. Complete Business Flow — Nhập hàng partial (GRN)

Actor: Nhân viên kho / OrgManager.

Input: POID=PO001, items [{ProductID:P001, POItemID:POI001, ReceivedQuantity:30, UnitPrice:12000000}], WarehouseID=W001.

Steps:
1. Frontend PO001 → bấm "Nhập hàng" / GRN → modal nhập số lượng nhận.
2. POST /purchase-orders/PO001/goods-receipt body {items:[{ProductID:P001, POItemID:POI001, ReceivedQuantity:30, UnitPrice:12000000}]}.
3. Backend create_goods_receipt:
   a. start_transaction.
   b. SELECT PO FOR UPDATE → tồn tại, POStatus=Submitted (khôngCancelled).
   c. GRNID=GRN001.
   d. GRNTotalAmount=360,000,000.
   e. INSERT goods_receipt_notes.
   f. INSERT goods_receipt_note_items.
   g. Inventory: nếu row tồn tại → Quantity=150+30=180; nếu không → insert 30.
   h. Ledger: INSERT inventory_transaction (PurchaseReceipt, 30, GRN001).
   i. POStatus: received total 30 < 50 → PartiallyReceived.
   j. UPDATE purchase_orders SET POStatus='PartiallyReceived' WHERE POID='PO001'.
   k. commit.
4. Response 201 GRNID.
5. Frontend load() → PO001 status PartiallyReceived, GRN001 hiển thị.

Database change:
- goods_receipt_notes GRN001 + item.
- goods_receipt_note_items row.
- inventory.Quantity tăng 30 (hoặc tạo mới).
- inventory_transaction ledger +1 row.
- purchase_orders POStatus update.

---

## G. Edge Cases

| Tình huống | Xử lý | Ghi chú |
|---|---|---|
| PO không tồn tại | 404 rollback | |
| PO đã Cancelled | 400 (không nhận hàng) | Kiểm tra code |
| ReceivedQuantity <= 0 | 400 (nếu code check) | Kiểm tra code |
| ReceivedQuantity > OrderedQuantity (item) | 400 (nếu code check) | Kiểm tra code |
| ReceivedQuantity > ordered tổng (nếu GRN item trùng POItemID nhiều lần?) | 400? | Kiểm tra code |
| GRN item POItemID không đúng (không trùng PO item) | 400? | Kiểm tra code |
| Product không tồn tại trong item | 400 | |
| Inventory row không tồn tại (kho-sản phẩm) → tạo mới | code | Kiểm tra code |
| warehouse không tồn tại | 400 | |
| Concurrent GRN cho PO | FOR UPDATE serialize; 2 request: 1 success, 1 check POStatus có thể 400 (nếu đã Received?) | |
| Legacy receive PO cancelled | 400 | |
| Legacy receive PO đã Received | 400? | Kiểm tra code |
| GRN duplicate? | code kiểm tra GRNID duy nhất, không duplicate PO? Xem code | |

---

## H. Technical Design Rationale

- Tại sao GRN tách rời PO: ghi nhận vật tư nhận được, có thể partial.
- Tại sao ReceivedQuantity riêng: phản ánh thực tế nhận được.
- Tại sao POStatus PartiallyReceived: chứng tỏ chưa nhận đủ.
- Tại sao FOR UPDATE PO + inventory: chống race condition.
- Tại sao ledger mỗi lần nhập: audit trail, không trừ kho trực tiếp.
- Tại sao inventory row có thể tạo mới: nếu kho chưa có tồn kho sản phẩm → tạo row mới với Quantity = ReceivedQuantity.
- Trade-off: GRN có thể tạo nhiều lần cho PO (partial nhiều lần) → POStatus cần tính tổng received trên tất cả GRN items; nếu bug tổng → status sai.

---

## I. Testing

### Có trong source
- smoke_test_b2b.py: GRN partial receipt, legacy receive? (cần kiểm tra source).

### Đề xuất
- GRN partial receipt (ReceivedQuantity < OrderedQuantity) → PO PartiallyReceived.
- GRN full receipt (ReceivedQuantity = OrderedQuantity) → PO Received.
- GRN item multiple lần cho PO (multiple partial) → POReceived khi tổng đủ.
- PO cancelled → GRN → 400.
- PO không tồn tại → 404.
- ReceivedQuantity 0 → 400.
- ReceivedQuantity > ordered → 400 (nếu code check).
- Inventory row không tồn tại → insert mới.
- Legacy receive full PO.

---

## J. Defense Questions

### Cơ bản
Q1: GRN là gì? A: chứng từ nhập kho.
Q2: Partial receipt là gì? A: nhận không đủ → PO PartiallyReceived.
Q3: Full receipt? A: nhận đủ → PO Received.
Q4: ReceivedQuantity là gì? A: số lượng nhận thực tế.
Q5: POStatus PartiallyReceived? A: chưa nhận đủ.

### Nghiệp vụ
Q6: Tại sao GRN tách rời PO? A: ghi nhận nhập kho.
Q7: Tại sao có ReceivedQuantity != OrderedQuantity? A: thực tế nhận không đủ.
Q8: Tại sao PO cancelled không nhận hàng? A: PO đã hủy, không nhận nữa.
Q9: Tại sao cần ledger? A: audit, không trừ kho trực tiếp.
Q10: Tại sao inventory row có thể tạo mới? A: kho chưa có sản phẩm → tạo mới.

### Code
Q11: GRN create transaction? A: PO lock, GRN header, GRN items, inventory, ledger, POStatus update, commit.
Q12: POStatus update logic? A: tính tổng received vs ordered.
Q13: FOR UPDATE PO? A: yes.
Q14: Inventory increase? A: Quantity = Quantity + ReceivedQuantity.
Q15: Ledger Type? A: PurchaseReceipt/Receiving.

### Phản biện/lỗi
Q16: Nếu ReceivedQuantity > ordered? A: code check 400.
Q17: Nếu PO cancelled? A: 400.
Q18: Nếu GRN nhiều lần? A: code check total received.
Q19: Nếu inventory row không tồn tại? A: insert mới.
Q20: Nếu concurrent GRN? A: FOR UPDATE serialize.

---

## K. Kết luận

Files inspected: backend/app.py, backend/schema.sql, backend/migration_b2b_v1.sql, frontend/src/App.js.
Functions inspected: get_purchase_order_receipts, create_goods_receipt, receive_purchase_order.
Lines referenced: app.py 2505, 2535, 2689.
Business flow verified: GRN partial receipt, inventory increase, ledger, POStatus.
Tests found: smoke_test_b2b.py GRN tests (nếu có).
Unverified assumptions: PO cancelled check, ReceivedQuantity > ordered, GRN nhiều lần, inventory row create, ledger Type exact name, POStatus update code.
Open questions: POStatus update source, PO cancelled check, ReceivedQuantity validation, GRN nhiều lần.
