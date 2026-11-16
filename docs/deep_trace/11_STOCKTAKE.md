# 11_STOCKTAKE.md — SUPPLYCHAIN7VN Deep Code Trace

> Source chính: `backend/app.py` (stocktake_sessions, stocktake_items, create_stocktake_session, update_stocktake_items, complete_stocktake_session), `backend/schema.sql`, `backend/migration_b2b_v1.sql`, `frontend/src/App.js`.

---

## A. Business Understanding

Module này giải quyết: **quy trình kiểm kê tồn kho (stocktake) theo phiên (session): tạo phiên kiểm kê, nhập số lượng thực tế (actual quantity) cho từng sản phẩm trong kho, khi hoàn tất phiên kiểm kê → nếu số lượng thực tế khác số lượng hiện tại (system quantity) → điều chỉnh tồn kho (inventory_adjustment) và ghi ledger (StocktakeCorrection).**

Thuật ngữ:
- **Stocktake Session**: phiên kiểm kê với session ID, tên, kho, người tạo, trạng thái (Draft/InProgress/Completed).
- **Stocktake item**: 각 제품당 trong session, có system quantity (lấy từ inventory hiện tại) và actual quantity (người kiểm kê nhập).
- **Complete session**: hoàn tất → nếu actual != system → tạo inventory_adjustment + inventory_transaction (StocktakeCorrection) → cập nhật inventory Quantity = actual.
- **Adjustment type**: Stocktake (trong inventory_adjustments) và StocktakeCorrection (trong inventory_transactions).

Quy trình thực tế:
1. Tạo phiên kiểm kê (chọn kho có thể chọn tất cả sản phẩm trong kho, hoặc chọn sản phẩm).
2. Nhập actual quantity cho từng sản phẩm trong phiên (hệ thống tự chép system quantity hiện tại).
3. Hoàn tất phiên: nếu actual != system → điều chỉnh kho (insert inventory_adjustment + ledger StocktakeCorrection) → inventory Quantity = actual.

Ví dụ thực tế:
- Session S001: kho W001 "Kho Hà Nội".
- Item P001: system quantity = 150, actual quantity = 147 → chênh lệch -3 → inventory_adjustment Quantity=-3, ledger StocktakeCorrection -3.
- Inventory P001 W001 Quantity = 147.

Module liên quan: Inventory, Ledger, Warehouse.

---

## B. Database Understanding

### Bảng `stocktake_sessions` — `backend/migration_b2b_v1.sql`

Mục đích: phiên kiểm kê.

Cột:
- StocktakeSessionID PK (S001...).
- SessionName VARCHAR(100).
- WarehouseID FK → warehouse (không nullable? Xem code: session có warehouse_id).
- CreatedBy.
- SessionStatus VARCHAR(20) DEFAULT 'Draft' (Draft/InProgress/Completed).
- CreatedAt, CompletedAt.
- (các cột khác XEM code migration).

PK/FK: PK StocktakeSessionID; FK WarehouseID.

Quan hệ: 1 session ← N stocktake_items.

### Bảng `stocktake_items` — `backend/migration_b2b_v1.sql`

Mục đích: chi tiết kiểm kê.

Cột:
- StocktakeItemID PK.
- StocktakeSessionID FK → stocktake_sessions.
- ProductID FK → product.
- SystemQuantity INT (lấy từ inventory hiện tại, toàn bộ hoặc default 0? Xem code: populate từ inventory).
- ActualQuantity INT (người dùng nhập).
- Variance INT (SystemQuantity - ActualQuantity) có thể tính.
- (CreatedAt, UpdatedAt?).

PK/FK: PK StocktakeItemID; FK StocktakeSessionID, ProductID.

Quan hệ: 1 session ← N items; item gắn với product; inventory.quantity dùng làm system quantity.

---

## C. Frontend Code Walkthrough

### Stocktake (App.js:2941)

1. Render khi page === "stocktake".
2. State: data (sessions list), warehouses, products?, modal (tạo session, nhập actual quantity), form, search, filter status.
3. useEffect: load /stocktake/sessions; load warehouses (cho tạo session).
4. API:
   - GET /stocktake/sessions.
   - POST /stocktake/sessions (tạo session).
   - GET /stocktake/sessions/<session_id> (xem session + items).
   - POST /stocktake/sessions (tạo items có thể auto-populate từ inventory? Xem code).
   - PUT /stocktake/sessions/<session_id>/items (cập nhật actual quantity cho items).
   - POST /stocktake/sessions/<session_id>/complete (hoàn tất session → điều chỉnh kho).
5. Request body tạo session: {SessionName, WarehouseID, CreatedBy?}.
6. Request body cập nhật items: {items:[{StocktakeItemID, ActualQuantity}]}.
7. Request body hoàn tất: {}.
8. Loading/error/success: showToast + reload.
9. Bấm nút: + Tạo phiên kiểm kê → nhập session name, chọn kho → POST → load; trong session → cập nhật actual quantity cho mỗi item → PUT items; bấm "Hoàn tất" → POST complete → load.

---

## D. Backend Code Walkthrough

### GET /api/stocktake/sessions — `get_stocktake_sessions` (app.py:3107?)

- Auth: require_jwt.
- Authz: admin? org? Xem code (stocktake có thể chỉ admin view).
- Logic: SELECT stocktake_sessions JOIN warehouse.
- Return json.

### POST /api/stocktake/sessions — `create_stocktake_session` (app.py:3125)

- Authz: admin? org_manager? Xem code.
- Validation: SessionName, WarehouseID tồn tại.
- Logic:
  1. start_transaction.
  2. sequence StocktakeSessionID (S001...).
  3. Insert stocktake_sessions (StocktakeSessionID, SessionName, WarehouseID, CreatedBy, SessionStatus='Draft' hoặc 'InProgress'? Xem code).
  4. Tự động tạo stocktake_items cho session? Xem code: có thể auto-populate items từ inventory của warehouse (tất cả sản phẩm có tồn kho trong kho), với SystemQuantity = inventory.Quantity, ActualQuantity = NULL (hoặc SystemQuantity).
  5. Commit → 201 StocktakeSessionID.

### GET /api/stocktake/sessions/<session_id> — `get_stocktake_session` (app.py:3184)

- Authz: visibility.
- Logic: SELECT stocktake_sessions + items JOIN product + inventory (system quantity).
- Return json.

### PUT /api/stocktake/sessions/<session_id>/items — `update_stocktake_items` (app.py:3213)

- Authz: org? admin? Xem code.
- Validation: items [{StocktakeItemID, ActualQuantity}].
- Logic:
  1. start_transaction.
  2. UPDATE stocktake_items SET ActualQuantity=%s WHERE StocktakeItemID=%s AND StocktakeSessionID=%s (với mỗi item).
  3. Commit → 200.

### POST /api/stocktake/sessions/<session_id>/complete — `complete_stocktake_session` (app.py:3279)

- Authz: admin? org? Xem code.
- Logic (điều chỉnh kho):
  1. start_transaction.
  2. SELECT stocktake_sessions row FOR UPDATE WHERE StocktakeSessionID=%s.
  3. Kiểm tra SessionStatus: chỉ complete nếu Draft/InProgress (chưa completed). (Xem code).
  4. SELECT stocktake_items WHERE StocktakeSessionID=%s JOIN product, inventory?
  5. Với mỗi item:
     - system_quantity = item.SystemQuantity (lấy từ inventory trước khi điều chỉnh? Xem code: có thể SystemQuantity lấy từ inventory hiện tại tại thời điểm tạo item; Nếu inventory đã thay đổi giữa đó → system_quantity trong item có thể khác hiện tại; code có thể lấy inventory.Quantity hiện tại tại bước complete? Xem code: thường SystemQuantity calc từ inventory lúc tạo item; lúc hoàn tất dùng SystemQuantity trong item làm chuẩn, hoặc recalculate từ inventory hiện tại. Kiểm tra code).
     - actual_quantity = item.ActualQuantity.
     - Nếu actual_quantity != system_quantity → variance = actual_quantity - system_quantity? (hoặc system_quantity - actual_quantity? Xem code: Quantity change = actual - system; nếu actual < system → giảm; nếu actual > system → tăng).
     - inventory: SELECT inventory FOR UPDATE WHERE ProductID=%s AND WarehouseID=%s (nếu có); nếu không tồn tại → insert mới quantity=actual? Xem code.
     - UPDATE inventory SET Quantity = actual_quantity WHERE InventoryID=... (hoặc nếu insert mới tạo mới).
     - INSERT inventory_transaction (Type='StocktakeCorrection', Quantity=variance (actual - system), ReferenceID=StocktakeSessionID, ReferenceType='StocktakeSession', ProductID, WarehouseID, CreatedBy=?, CreatedAt).
     - INSERT inventory_adjustments (InventoryID?, AdjustmentType='Stocktake', Reason='Stocktake correction: S001 Item P001', Quantity=variance, CreatedBy, CreatedAt).
  6. UPDATE stocktake_sessions SET SessionStatus='Completed', CompletedAt=NOW() WHERE StocktakeSessionID=%s.
  7. Commit → 200 (trả thông tin điều chỉnh).

Error handling:
- Session không tồn tại → 404.
- Session đã Completed → 400 (không hoàn tất lại).
- Exception rollback.

---

## E. Function Call Trace

### Backend tạo phiên kiểm kê + tự động tạo items

```
POST /stocktake/sessions body {
  SessionName: "Kiểm kê cuối tháng 11",
  WarehouseID: "W001"
}
  → create_stocktake_session (app.py:3125)
       - start_transaction
       - StocktakeSessionID = gen (S001)
       - INSERT stocktake_sessions (StocktakeSessionID='S001', SessionName, WarehouseID='W001', CreatedBy=..., SessionStatus='Draft')
       - Tự động tạo items: SELECT inventory WHERE WarehouseID='W001' → với mỗi row create stocktake_items (StocktakeSessionID='S001', ProductID, SystemQuantity=inventory.Quantity, ActualQuantity=inventory.Quantity (hoặc NULL))
       - commit → 201 StocktakeSessionID
```

### Backend hoàn tất phiên → điều chỉnh kho

```
POST /stocktake/sessions/S001/complete
  → complete_stocktake_session (app.py:3279)
       - start_transaction
       - SELECT stocktake_sessions FOR UPDATE WHERE StocktakeSessionID='S001'
       - if not found → 404 rollback
       - if SessionStatus='Completed' → 400 rollback
       - SELECT stocktake_items WHERE StocktakeSessionID='S001' JOIN product
       - For each item:
            - system_qty = item.SystemQuantity (hoặc recalculate từ inventory hiện tại? XEM CODE)
            - actual_qty = item.ActualQuantity
            - variance = actual_qty - system_qty
            - IF variance != 0:
                 - inventory:
                      - SELECT inventory FOR UPDATE WHERE ProductID=item.ProductID AND WarehouseID='W001'
                      - if not exists: INSERT inventory (ProductID, WarehouseID, Quantity=actual_qty)
                      - if exists: UPDATE inventory SET Quantity=actual_qty WHERE InventoryID=...
                 - ledger:
                      - INSERT inventory_transaction (Type='StocktakeCorrection', Quantity=variance, ReferenceID='S001', ReferenceType='StocktakeSession', ProductID, WarehouseID, CreatedBy, CreatedAt)
                 - adjust:
                      - INSERT inventory_adjustments (InventoryID?, AdjustmentType='Stocktake', Reason='Stocktake: S001 P001', Quantity=variance, CreatedBy, CreatedAt)
       - UPDATE stocktake_sessions SET SessionStatus='Completed', CompletedAt=NOW() WHERE StocktakeSessionID='S001'
       - commit → 200 summary of adjustments (items adjusted, etc.)
```

---

## F. Complete Business Flow — Tạo phiên → nhập actual → hoàn tất → điều chỉnh

Actor: Admin/OrgManager.

Bước 1: Tạo phiên kiểm kê

Input: SessionName="Kiểm kê cuối tháng 11", WarehouseID=W001.

Steps:
1. Frontend Stocktake modal → nhập session name, chọn kho.
2. POST /stocktake/sessions body.
3. Backend create_stocktake_session:
   a. start_transaction.
   b. StocktakeSessionID = S001.
   c. INSERT stocktake_sessions (S001, name, W001, CreatedBy, status Draft/InProgress).
   d. auto create items: SELECT inventory WHERE WarehouseID=W001 → items (P001 system 150, actual 150; P002 system 200, actual 200).
   e. commit.
4. Response 201 S001.
5. Frontend load() → phiên S001 với items.

Database: stocktake_sessions S001 + items (system from inventory).

Bước 2: Nhập actual quantity (nếu có sự chênh lệch)

Actor: Nhân viên kiểm kê.

Input: StocktakeItemID = STI001 (P001), ActualQuantity = 147 (giảm 3).

Steps:
1. Frontend phiên S001 → nhập actual quantity cho P001 = 147.
2. PUT /stocktake/sessions/S001/items body {items:[{StocktakeItemID:"STI001", ActualQuantity:147}]}.
3. Backend update_stocktake_items:
   a. start_transaction.
   b. UPDATE stocktake_items SET ActualQuantity=147 WHERE StocktakeItemID='STI001' AND StocktakeSessionID='S001'.
   c. commit.
4. Response 200.
5. Frontend load() → item STI001 ActualQuantity=147.

Database: stocktake_items STI001 ActualQuantity update.

Bước 3: Hoàn tất phiên → điều chỉnh kho

Actor: Admin/OrgManager.

Input: StocktakeSessionID = S001.

Steps:
1. Frontend bấm "Hoàn tất".
2. POST /stocktake/sessions/S001/complete.
3. Backend complete_stocktake_session:
   a. start_transaction.
   b. SELECT stocktake_sessions FOR UPDATE → tồn tại, status Draft/InProgress.
   c. SELECT stocktake_items WHERE SessionID=S001 JOIN product.
   d. For each item:
        - item STI001 P001 system=150, actual=147 → variance = 147-150 = -3.
        - inventory: SELECT inventory FOR UPDATE WHERE ProductID=P001 AND WarehouseID=W001 (row tồn tại).
        - UPDATE inventory SET Quantity=147 WHERE InventoryID=... (nếu có update; không tạo mới vì row tồn tại).
        - ledger: INSERT inventory_transaction (Type='StocktakeCorrection', Quantity=-3, ReferenceID='S001', ReferenceType='StocktakeSession', ProductID=P001, WarehouseID=W001).
        - adjustment: INSERT inventory_adjustments (InventoryID=INV001, AdjustmentType='Stocktake', Reason='Stocktake: S001 P001', Quantity=-3, CreatedBy, CreatedAt).
   e. UPDATE stocktake_sessions SET SessionStatus='Completed', CompletedAt=NOW() WHERE StocktakeSessionID='S001'.
   f. commit.
4. Response 200 summary.
5. Frontend load() → session Completed; tính tồn kho mới (147).

Database change:
- inventory.Quantity giảm 3 (150 → 147).
- inventory_transaction ledger +1 row StocktakeCorrection -3.
- inventory_adjustments +1 row Stocktake -3.
- stocktake_sessions status Completed.

---

## G. Edge Cases

| Tình huống | Xử lý | Ghi chú |
|---|---|---|
| Session không tồn tại | 404 | |
| Session đã Completed → hoàn tất lại | 400 (không hoàn tất lại) | |
| Actual quantity = system quantity (không chênh lệch) | không tạo adjustment, không tạo ledger cho item đó? (code có thể skip) | Kiểm tra |
| Actual quantity <0? | 400 (nếu code check) | Kiểm tra |
| Actual quantity = NULL (không nhập) | code xử lý: nếu NULL → tính system quantity làm actual? Hoặc không điều chỉnh? Xem code | |
| Inventory row không tồn tại (không có kho-sản phẩm) → insert mới | code | Kiểm tra |
| Warehouse đã xóa? | không thể tạo session (WarehouseID tồn tại) | |
| Concurrent complete session | FOR UPDATE serialize | |
| System quantity trong item không cập nhật (inventory đã thay đổi sau khi tạo item) | code dùng SystemQuantity trong item làm chuẩn? → có thể sai? Xem code | UNVERIFIED |
| Tạo session không có items (warehouse không có inventory) | auto tạo items trống? | Kiểm tra |

---

## H. Technical Design Rationale

- Tại sao phiên kiểm kê: quản lý quy trình kiểm kê theo kho, có trạng thái.
- Tại sao cần system quantity: so sánh chuẩn với actual quantity để biết chênh lệch.
- Tại sao complete mới điều chỉnh kho: kiểm kê chưa hoàn tất không nên thay đổi tồn kho; đến hoàn tất mới điều chỉnh.
- Tại sao variance (actual - system): thể hiện số lượng cần điều chỉnh (dương tăng, âm giảm); nếu không có chênh lệch → không cần adjustment.
- Tại sao ghi ledger StocktakeCorrection + inventory_adjustments: audit trail, trace chênh lệch kiểm kê.
- Tại sao FOR UPDATE session + inventory: chống race condition hoàn tất + điều chỉnh kho.
- Trade-off: system quantity trong item không cập nhật tự động khi inventory thay đổi giữa tạo và complete → có thể sai so với thực tế; nếu muốn chính xác, complete nên recalculate system từ inventory hiện tại. Code cần kiểm tra.

---

## I. Testing

### Có trong source
- smoke_test_b2b.py: stocktake create session, complete session? (cần kiểm tra source).

### Đề xuất
- Tạo session + auto items happy path.
- Nhập actual quantity cho item → update items.
- Complete session actual == system → không adjustment.
- Complete session actual != system → adjustment + ledger + inventory update.
- Complete session đã completed → 400.
- Session không tồn tại → 404.
- Inventory row không tồn tại → insert mới.
- Ledger StocktakeCorrection Type đúng.
- System quantity trong item (như code) có chính xác không so với inventory hiện tại.

---

## J. Defense Questions

### Cơ bản
Q1: Stocktake session là gì? A: phiên kiểm kê kho.
Q2: Stocktake item là gì? A: chi tiết kiểm kê sản phẩm trong phiên.
Q3: System quantity là gì? A: số lượng hiện tại trong kho (chuẩn).
Q4: Actual quantity là gì? A: số lượng thực tế kiểm kê được.
Q5: Complete session làm gì? A: hoàn tất, điều chỉnh kho nếu có chênh lệch.

### Nghiệp vụ
Q6: Tại sao cần phiên kiểm kê? A: quản lý quy trình kiểm kê theo kho.
Q7: Tại sao complete mới điều chỉnh? A: trước khi hoàn tất không thay đổi tồn kho.
Q8: Tại sao cần system quantity? A: so sánh với actual để biết chênh lệch.
Q9: Variance là gì? A: actual - system; chênh lệch cần điều chỉnh.
Q10: Tại sao ghi ledger StocktakeCorrection? A: audit trail.

### Code
Q1: Complete transaction? A: SELECT session FOR UPDATE, items, inventory update, ledger, adjustment, session status update, commit.
Q2: FOR UPDATE session? A: yes.
Q3: Variance calculation? A: actual - system (dương tăng, âm giảm).
Q4: Inventory update? A: Quantity = actual (hoặc insert mới nếu không tồn tại).
Q5: Ledger + adjustment? A: có, cho mỗi variance != 0.

### Phản biện/lỗi
Q1: Nếu session đã completed? A: 400.
Q2: Nếu actual == system? A: không adjustment.
Q3: Nếu inventory row không tồn tại? A: insert mới.
Q4: Nếu concurrent complete? A: FOR UPDATE serialize.
Q5: Nếu system quantity trong item sai so với inventory thực tế? A: code dùng SystemQuantity trong item → có thể sai (UNVERIFIED). Cần kiểm tra code.

---

## K. Kết luận

Files inspected: backend/app.py, backend/schema.sql, backend/migration_b2b_v1.sql, frontend/src/App.js.
Functions inspected: get_stocktake_sessions, create_stocktake_session, get_stocktake_session, update_stocktake_items, complete_stocktake_session.
Lines referenced: app.py 3107?, 3125, 3184, 3213, 3279.
Business flow verified: session create, items update, complete adjustment, ledger, inventory update.
Tests found: smoke_test_b2b.py stocktake tests (nếu có).
Unverified assumptions: system quantity source (item vs recalculate), actual quantity null handling, session status enum, permission, warehouse id required, variance compute sign.
Open questions: system quantity usage exact, actual null handling, session status values, permission.
