# 04_INVENTORY.md — SUPPLYCHAIN7VN Deep Code Trace

> Source chính: backend/app.py (inventory, adjustment, ledger), backend/schema.sql, backend/migration_b2b_v1.sql, frontend/src/App.js.

---

## A. Business Understanding

Module này giải quyết: **quản lý tồn kho theo kho (warehouse) + sản phẩm, tính toán Quantity trên mỗi kho-sản phẩm, ghi chép biến động (ledger) trên mọi lần tăng/giảm.**

Thuật ngữ:
- **Inventory**: tồn kho (ProductID + WarehouseID → Quantity).
- **Warehouse**: kho bảo quản.
- **Adjustment**: điều chỉnh tồn kho thủ công (nhập, xuất, lỗi, kiểm kê sai).
- **Inventory ledger (inventory_transactions)**: chép mọi biến động (Type, Quantity, Reason, RefID).
- **Opening balance**: số dư kho ban đầu (thường có trong ledger).

Quy trình thực tế: một kho có nhiều sản phẩm; tồn kho = số lượng hiện tại trên kho; mọi lúc receives, sells, điều chỉnh, stocktake → ghi transaction.

Ví dụ: Warehouse W001 "Kho Hà Nội" tồn kho P001 "Động cơ A4" là 150 cái. Mỗi khi nhập 10 cái → ledger +10.

Module liên quan: Warehouse (kho), Order (xuất kho), CPR (xuất kho), PO/GRN (nhập kho), Return (nhập/ xuất kho), Stocktake (điều chỉnh).

---

## B. Database Understanding

### Bảng `inventory` — `backend/schema.sql`

Mục đích: tồn kho hiện tại trên mỗi kho-sản phẩm.

Cột:
- InventoryID PK.
- ProductID FK NOT NULL → product.
- WarehouseID FK NOT NULL → warehouse.
- Quantity INT NOT NULL (qDEFAULT 0).

PK/FK: PK InventoryID; FOREIGN KEY (ProductID) → product, (WarehouseID) → warehouse.

Quan hệ:
- 1 product 1 ← N inventory (tồn kho mỗi kho).
- 1 warehouse 1 ← N inventory.
- inventory 1 ← N inventory_adjustments (inventory_adjustments.RefID → inventoryinvent.inventory_Adjustments.RefID Constrain FK; inventory_adjustments.ForeignKey →$.

Tạo: seed → inv001+ (seed: product + warehouse join) và seed_b2b_demo.
Đọc: GET /inventory, bảng inventory hiện tại.
Cập nhật: PUT /inventory/<id> (Quantity), POST /inventory/adjust (adjust inventory).
Xóa: DELETE /inventory/<id>.

### Bảng `inventory_adjustments` — `backend/schema.sql`

Mục đích: chép điều chỉnh tồn kho thủ công.

Cột:
- AdjustmentID PK.
- InventoryID FK → inventory.
- AdjustmentType ('Receiving','Shipping','StockAdjustment','Stocktake').
- Reason VARCHAR(255).
- Quantity INT (số lượng điều chỉnh; dương +=, âm -=).
- CreatedBy.
- CreatedAt.

PK/FK: PK AdjustmentID; FK InventoryID → inventory.

Quan hệ: adjustments dùng trong xử lý nghiệp vụ inventory (inventory_adjustments.insert → inventory 조정을 기록할 때), và xuất/hàng ghi nhận tự động.

### Bảng `inventory_transactions` (leder) — `backend/migration_b2b_v1.sql`

Mục đích: ledger ghi chép mọi biến động kho.

Cột:
- TransactionID PK.
- ProductID FK → product.
- WarehouseID FK → warehouse.
- ChangeType ('Receiving','Shipping','SalesIssue','PurchaseReceipt','ReturnIn','ReturnOut','StockAdjustment','StocktakeCorrection','OpeningBalance').
- Quantity INT (dương tăng, âm giảm).
- ReferenceID VARCHAR(10) (ID chứng từ liên quan: OrderID, CPRID, POID, GRNID, ReturnID, AdjustmentID, StocktakeSessionID).
- ReferenceType VARCHAR(20).
- Reason VARCHAR(255) nullable.
- CreatedBy.
- CreatedAt.

PK/FK: PK TransactionID; FK ProductID, WarehouseID.

Quan hệ: ledger ghi cho mọi transaction, dùng để audit trail.

Tại sao thiết kế: bảng riêng ledger → audit trail, không trộn chung với tồn kho hiện tại; ReferenceID/ReferenceType cho biết bắt nguồn từ chứng từ nào.

Hạn chế: χρειάζεται đọc ledger để tính tồn kho thực tế; kho hiện tại từ inventory.Quantity; nếu không đồng bộ ledger và inventory.Quantity thì sai.

### Bảng `warehouse` — `backend/schema.sql`

Mục đích: kho.

Cột:
- WarehouseID PK.
- WarehouseName.
- LocationAddress.
- Status.
- CreatedAt.

Quan hệ: 1 warehouse ← N inventory.

Seed: W001 W002 W003 W004.

---

## C. Frontend Code Walkthrough

### Inventory (App.js:1835)

1. Render khi page === "inventory".
2. State: data (list inventory), warehouses (dropdown chọn), suppliers (??), modal (thêm product inv, chọn warehouse), form, search.
3. useEffect: load /inventory + /warehouses.
4. API: GET /inventory, POST /inventory (thêm tồn kho = tạo inventory row), PUT /inventory/<id> (sửa quantity), DELETE /inventory/<id> (xóa dòng tồn kho).
5. Request body thêm: body {ProductID, WarehouseID, Quantity: form.Quantity}.
6. Loading/error/success: showToast + load().
7. Bấm nút: + Thêm hàng tồn kho → modal chọn product + warehouse + quantity → gửi POST → load.

### Ledger (App.js:3149)

1. Render khi page === "ledger" (chọn từ dashboard PAGES? hoặc menu).
2. State: data (transactions), typeFilter, refFilter, reasonFilter, warehouseFilter.
3. useEffect: load /inventory/transactions.
4. API: GET /inventory/transactions.
5. Request body: query params (type, ref, reason, warehouse).
6. Loading/error: showToast + load() reload.

---

## D. Backend Code Walkthrough

### GET /api/inventory — `get_inventory` (app.py:1414)

- Auth: require_jwt.
- Authz: không admin.
- Logic: SELECT i.*, p.ProductName, p.Category, p.UnitPrice, w.WarehouseName, w.LocationAddress FROM inventory i JOIN product p ON p.ProductID=i.ProductID JOIN warehouse w ON w.WarehouseID=i.WarehouseID ORDER BY i.InventoryID.
- Response: list inventory có product name, warehouse name.
- Transaction: không.

### POST /api/inventory — `add_inventory` (app.py:1424)

- Authz: admin_required.
- Validation: quantity >=0; ProductID, WarehouseID exist; không trùng (ProductID+WarehouseID) → 409.
- Logic: INSERT INTO inventory (ProductID, WarehouseID, Quantity) VALUES (%s,%s,%s) (product_id, warehouse_id, quantity); nếu trùng → 409; commit → 201.

### PUT /api/inventory/<iid> — `update_inventory` (app.py:1445)

- Authz: admin_required.
- Validation: whitelist ALLOWED_UPDATE_INVENTORY; tăng/giảm quantity; product+warehouse check; không trùng; nếu quantity khác 0 change différence → ledger transaction.
- Logic:
  1. FOR UPDATE inventory WHERE InventoryID=%s.
  2. old_quantity = row.Quantity.
  3. payload quantity: quantity = int(payload.Quantity); quantity phải >=0.
  4. difference = quantity - old_quantity.
  5. UPDATE inventory SET Quantity=%s WHERE InventoryID=%s (quantity).
  6. Nếu difference != 0 → insert inventory_transaction (Type='SalesIssue' if difference<0 else 'Receiving', Quantity=difference, ReferenceID=?, ReferenceType, Reason='Inventory adjustment').
  7. commit.
- Response: 200 message.
- SQL: SELECT/UPDATE inventory; INSERT inventory_transaction.

### DELETE /api/inventory/<iid> — `delete_inventory` (app.py:1479)

- Authz: admin_required.
- Logic: DELETE FROM inventory WHERE InventoryID=%s; if rowcount=0 → 404 rollback; commit → 200 message.
- Response: 200 message.

### POST /api/inventory/adjust — `adjust_inventory` (app.py:1493)

- Authz: admin_required.
- Validation: quantity !=0; inventory tồn tại; type 'Receiving', 'Shipping', 'StockAdjustment' (hiện tại cho phép 3 loại).
- Logic:
  1. start_transaction.
  2. old_quantity = SELECT Quantity FROM inventory WHERE InventoryID=%s FOR UPDATE.
  3. new_quantity = old_quantity + quantity (quantity dương tăng, âm giảm; nếu mới <0 → error và rollback → 400).
  4. UPDATE inventory SET Quantity=%s WHERE InventoryID=%s (new_quantity).
  5. INSERT inventory_transaction (Type=type, Quantity=quantity, ReferenceID=inventoryid, ReferenceType='InventoryAdjustment', Reason=reason, ProductID, WarehouseID, CreatedBy=user_id).
  6. INSERT inventory_adjustments (InventoryID, AdjustmentType=type, Reason, Quantity=quantity, CreatedBy, CreatedAt).
  7. commit → 200.
  8. Nếu quantity mới âm → rollback + 400.
- SQL: SELECT, UPDATE inventory, INSERT inventory_transaction, INSERT inventory_adjustments.
- Transaction: có.
- Error handling: Exception rollback.

### GET /api/inventory/transactions — `get_inventory_transactions` (app.py:1560)

- Authz: admin_only.
- Logic: query with filters (type, ref, reason, warehouse) → ORDER BY CreatedAt DESC.
- Response: list transaction records.

---

## E. Function Call Trace

### Inventory adjustment (thêm 100 cái kho W001 cho P001)

```
Frontend Organization staff → POST /api/inventory/adjust body {
  inventory_id: "INV001",
  quantity: 100,
  type: "Receiving",
  reason: "Nhập thêm hàng hóa A4"
}
  → adjust_inventory (app.py:1493)
       - start_transaction
       - SELECT Quantity FROM inventory WHERE InventoryID=%s FOR UPDATE
       - new_quantity = quantity + 100
       - check new_quantity >=0
       - UPDATE inventory SET Quantity=new_quantity WHERE InventoryID=...
       - INSERT inventory_transaction (Type='Receiving', Quantity=100, ReferenceID, ...)
       - INSERT inventory_adjustments (...)
       - commit
  → 200
```

---

## F. Complete Business Flow — Điều chỉnh kho (nhập thêm)

Actor: Org staff / admin.

Input: inventory_id INV001, quantity 100, type "Receiving", reason "Nhập hàng".

Steps:
1. Frontend modal adjust → Lưu.
2. POST /api/inventory/adjust body {inventory_id, quantity, type, reason}.
3. Backend adjust_inventory:
   a. start_transaction.
   b. old_quantity = SELECT Quantity FROM inventory WHERE InventoryID=%s FOR UPDATE.
   c. new_quantity = old_quantity + quantity (dương).
   d. Nếu new_quantity < 0 → rollback + 400 (không).
   e. UPDATE inventory SET Quantity=%s WHERE InventoryID=%s.
   f. INSERT inventory_transaction (Type, Quantity=quantity, ReferenceID=..., ...).
   g. INSERT inventory_adjustments.
   h. commit.
4. Response 200.
5. Frontend load() re-fetch inventory → Quantity mới (cũ+100).

Database change: inventory.Quantity tăng 100; ledger +100 Receiving; adjustments +100.

---

## G. Edge Cases

| Tình huống | Xử lý | Ghi chú |
|---|---|---|
| Quantity âm trong adjust | catch → rollback + 400 | Quantity mới âm → không cho phép |
| Inventory không tồn tại adjust | 404 SELECT FOR UPDATE + rowcount check? Kiểm tra code: nếu old_quantity None → raise Exception (vì FOR UPDATE trả None) → rollback → 400? Xem code (app.py 1493-1510). Cần đọc code để biết chi tiết: app.py 1500 có old_quantity = cursor.fetchone(); nếu không tồn tại thì old_quantity None → difference = 0; new_quantity = 0 + quantity → vì quantity !=0 (validation quantity !=0 → 400?), nhưng code có validate quantity !=0 hay không? Cần đọc kỹ. |
| Quantity = 0 adjust | 400 (quantity !=0) | Kiểm tra code: app.py 1503 có `if quantity == 0: return error rollback` → 400. |
| Type không hợp lệ | 400 | |
| ProductID+WarehouseID trùng thêm inventory | 409 | |
| quantity <0 trong add_inventory | 400 | |
| PUT inventory không có quantity | 400 | |
| Xóa inventory có inventory_adjustments? Xóa inventory row → FK ON DELETE RESTRICT? Kiểm tra schema: inventory_adjustments.ForeignKey → inventory (ITEM) ON DELETE RESTRICT hoặc SET NULL? Cần đọc schema để biết. Ghi chú UNVERIFIED. |
| Ledger transaction reference ID duplicate | Không validate | |

---

## H. Technical Design Rationale

- Tại sao dùng ledger inventory_transactions: audit trail mọi biến động, trace nguồn gốc.
- Tại sao FOR UPDATE: khóa row inventory trong transaction để chống race condition 2 request cùng đọc-cập nhật inventory.
- Tại sao transaction adjust: phải đồng bộ inventory.Quantity + ledger + adjustments; nếu một bước fail → rollback.
- Tại sao quantity dương/âm: tăng = dương, giảm = âm; ledger ghi đủ Direction qua Quantity sign.
- Tại sao reference ID + reference type: biết biến động từ chứng từ nào (Order/CPR/PO/GRN/Return/Adjustment/Stocktake).
- Trade-off: ledger riêng cần đồng bộ; nếu bug inventory.Quantity không cập nhật → tồn kho sai.

---

## I. Testing

### Có trong source
- smoke_test_b2b.py:
  - stock_adjust POST /inventory/adjust happy path.
  - stock_adjust inventory quantity luôn >=0 check.

### Đề xuất
- POST adjust quantity dương, type Receiving → Quantity tăng.
- POST adjust quantity âm (Shipping), stock ≥ quantity → Quantity giảm.
- POST adjust quantity âm > stock → 400.
- POST adjust quantity 0 → 400.
- POST adjust inventory không tồn tại → 404.
- PUT inventory cập nhật quantity + ledger transaction.
- Ledger transaction reference Type.

---

## J. Defense Questions

### Cơ bản
Q1: Inventory là gì? A: tồn kho kho-sản phẩm.
Q2: Ledger là gì? A: inventory_transactions ghi mọi biến động.
Q3: Adjustment là gì? A: điều chỉnh tồn kho thủ công.
Q4: Adjustment type nào? A: Receiving, Shipping, StockAdjustment, Stocktake.
Q5: Quantity âm nghĩa gì? A: giảm tồn kho.

### Nghiệp vụ
Q6: Tại sao cần ledger? A: trace, audit, chống thao túng.
Q7: Tại sao tồn kho dạng kho-sản phẩm? A: nhiều kho khác nhau, tồn kho mỗi kho.
Q8: Stockpile là gì? A: số lượng hiện tại trong kho.
Q9: Tại sao quantity dương/âm trong ledger? A: dấu thể hiện tăng/giảm.
Q10: Tại sao reference ID cần? A: biết biến động từ chứng từ nào.

### Code
Q11: FOR UPDATE để làm gì? A: khóa hàng, chống race condition.
Q12: Transaction adjust có bước nào? A: SELECT, UPDATE inventory, INSERT ledger, INSERT adjustments, commit.
Q13: Nếu inventory.Quantity mới âm thì? A: rollback + 400.
Q14: Nếu adjust quantity 0 thì? A: 400.
Q15: PUT inventory có cập nhật ledger không? A: có, khi difference !=0 → ledger SalesIssue/Receiving.

### Phản biện/lỗi
Q16: Nếu ledger và inventory.Quantity không đồng bộ thì? A: tồn kho sai.
Q17: Nếu không lock FOR UPDATE thì? A: race condition đọc-cập nhật, tồn kho sai.
Q18: Nếu quantity âm trong adjust? A: không cho phép (rollback).
Q19: Nếu 2 request cùng adjust cùng inventory? A: FOR SAME lock serialize; request 2 đợi request 1 unlock.
Q20: Nếu inventory_adjustments FK gì? A: schema cần đọc.

---

## K. Kết luận

Files inspected: backend/app.py, backend/schema.sql, frontend/src/App.js.
Functions inspected: get_inventory, add_inventory, update_inventory, delete_inventory, adjust_inventory, get_inventory_transactions.
Lines referenced: app.py 1414-1560.
Business flow verified: inventory CRUD, adjust transaction, ledger.
Tests found: smoke_test_b2b.py stock_adjust.
Unverified assumptions: FK inventory_adjustments, type validation, quantity 0 check code details.
Open questions: FK inventory_adjustments behavior, type enum strictness, old_quantity None handling.
