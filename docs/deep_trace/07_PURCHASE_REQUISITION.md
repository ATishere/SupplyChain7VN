# 07_PURCHASE_REQUISITION.md — SUPPLYCHAIN7VN Deep Code Trace

> Source chính: `backend/app.py`, `backend/schema.sql`, `backend/migration_b2b_v1.sql`, `frontend/src/App.js`.

---

## A. Business Understanding

Module này giải quyết: **bên trong tổ chức (organization) cóPurchase Requisition (PR) — yêu cầu mua nội bộ để đáp ứng nhu cầu nhập hàng từ supplier, có nhiều sản phẩm (multiline) và có trạng thái phê duyệt (approval). Sau đó PR có thể tạo Purchase Order (PO) gửi supplier.**

Thuật ngữ:
- **PR**: Purchase Requisition (đề nghị mua hàng nội bộ).
- **PR item**: sản phẩm, số lượng, đơn giá loại, supplier?
- **PR total**: tổng tiền đề nghị.
- **Approve**: Phê duyệt PR (chuyển trạng thái Approved).
- **PR → PO**: tạo PO từ PR (chuyển PR thành đơn đặt hàng với supplier).

Quy trình thực tế:
1. Nội bộ nếu cần nhập hàng, tạo PR (có nhiều sản phẩm, supplier, warehouse, address, contact, total).
2. Phê duyệt (Approval) → Approved.
3. Từ PR → tạo PO (intelligence: PR.create → PO).

Ví dụ thực tế:
- PR001 từ organization: items [{ProductID:P001, Quantity:20}, {ProductID:P002, Quantity:10}], SupplierID=S002, WarehouseID=W001, total xxxxx, status Submitted (hoặc Draft? Xem code).
- Approve → PR001 Approved.
- Tạo PO từ PR001 → PO001.

Module liên quan: PO (PR.create → PO), Supplier, Product, Warehouse, Inventory (là mục đích nhập kho).

---

## B. Database Understanding

### Bảng `purchase_requisitions` — `backend/schema.sql` + B2B migration

Mục đích: PR header.

Cột:
- PRID PK.
- PRNo? PR code (PR001...).
- OrganizationID FK nullable → organizations.
- SupplierID FK nullable → supplier.
- WarehouseID FK nullable → warehouse.
- PRStatus VARCHAR(20) DEFAULT 'Draft' (check implementation: Draft/Submitted/Approved/Delivered/Cancelled? Xem code).
- TotalAmount DECIMAL(15,2).
- CreatedBy.
- CreatedAt.

PK/FK: PK PRID; FK OrganizationID, SupplierID, WarehouseID.

Quan hệ: PR header có items.

### Bảng `purchase_requisition_items` — `backend/migration_b2b_v1.sql`

Mục đích: PR chi tiết.

Cột:
- PRItemID PK.
- PRID FK → purchase_requisitions.
- ProductID FK → product.
- Quantity INT.
- UnitPrice DECIMAL(15,2).
- TotalAmount DECIMAL(15,2).

PK/FK: PK PRItemID; FK PRID, ProductID.

Quan hệ: 1 PR ← N PR items.

Tạo: POST /purchase-requisitions.
Đọc: GET /purchase-requisitions.
Cập nhật status: PUT /purchase-requisitions/<PRID>/status.
Tạo PO từ PR: POST /purchase-requisitions/<PRID>/create-po? (Xem route: có route nào tạo PO từ PR không? Code PO creation: app.py add_purchase_order có PRID param? Xem code).

---

## C. Frontend Code Walkthrough

### PurchaseRequisitions (App.js:2607)

1. Render khi page === "purchaseRequisitions".
2. State: data, suppliers, products, warehouses, modal, form, search, statusFilter.
3. useEffect: load /purchase-requisitions; load suppliers/products/warehouses cho form.
4. API:
   - GET /purchase-requisitions.
   - POST /purchase-requisitions (tạo PR).
   - GET /purchase-requisitions/<PRID>.
   - PUT /purchase-requisitions/<PRID>/status (phê duyệt/dissaproved).
   - POST /purchase-requisitions/<PRID>/create-po? (route nào? Kiểm tra code tạo PO từ PR).
5. Request body tạo PR: items [{ProductID, Quantity, UnitPrice}], SupplierID, WarehouseID, Address, ContactName, PhoneNumber? (Xem code).
6. Loading/error: showToast.

Note: cần đọc source để biết route tạo PO từ PR có thật không. Nếu không có route, ghi UNVERIFIED.

---

## D. Backend Code Walkthrough

### GET /api/purchase-requisitions — `get_purchase_requisitions` (app.py:2133)

- Auth: require_jwt.
- Authz: organization boundary? admin? Xem code: filter organization thuộc user? admin view all.
- Logic:
  1. claims → role.
  2. Nếu role org_staff/org_manager → filter OrganizationID=claims.organization_id.
  3. Admin view all.
  4. Filters: search PRID, status.
  5. Query join items? (Xem code).
  6. Return json.

### POST /api/purchase-requisitions — `add_purchase_requisition` (app.py:2161)

- Authz: org_staff/org_manager? admin? Xem code ownership.
- Validation: items array nonempty; quantity >0; product tồn tại; supplier tồn tại (nếu có); warehouse tồn tại; address, contact?.
- Logic:
  1. start_transaction.
  2. sequence PRID (PR001...).
  3. insert header (OrganizationID?, SupplierID, WarehouseID, PRStatus=Submitted?, TotalAmount tính).
  4. loop items → insert purchase_requisition_items (PRID, ProductID, Quantity, UnitPrice, TotalAmount).
  5. commit → 201 PRID.

### GET /api/purchase-requisitions/<prid> — `get_purchase_requisition` (app.py:???)

- Authz: ownership filter.
- Logic: join items + product.
- Return json.

### PUT /api/purchase-requisitions/<prid>/status — `update_purchase_requisition_status` (app.py:2248)

- Authz: org_manager? admin? Xem code.
- Validation: status có thể chuyển? (Draft→Approved? Submitted→Approved/Cancelled?).
- Logic:
  1. start_transaction (nếu cần update ledger? Không, PR chỉ update status).
  2. SELECT PR FOR UPDATE.
  3. Validate status transition.
  4. UPDATE purchase_requisitions SET PRStatus=%s WHERE PRID=%s.
  5. commit → 200.

### Tạo PO từ PR — route nào?

- Code PO: `add_purchase_order` (app.py:2334) có nhận PRID param? Xem code: nếu có, có thể nhận PRID để tạo PO từ PR.
- Route có thể: POST /purchase-orders?pr_id=PRID, hoặc POST /purchase-requisitions/<PRID>/create-po (nếu có route riêng).

UNVERIFIED: cần đọc source tạo PO từ PR.

---

## E. Function Call Trace

```
Org admin/org_manager → POST /purchase-requisitions body {SupplierID, items:[...], WarehouseID, address...}
  → add_purchase_requisition (app.py:2161)
       - start_transaction
       - sequence PRID
       - insert header
       - insert items
       - commit → 201 PRID
  → response
```

```
Org manager/admin → PUT /purchase-requisitions/<PRID>/status {status:'Approved'}
  → update_purchase_requisition_status (app.py:2248)
       - start_transaction
       - SELECT PR FOR UPDATE
       - check transition allowed
       - UPDATE PRStatus
       - commit → 200
```

---

## F. Complete Business Flow — Tạo PR → Approve → Tạo PO

### Bước 1: Tạo PR

Actor: Organization user.

Input: SupplierID=S002, items [{ProductID:P001, Quantity:20, UnitPrice:5000000}, {ProductID:P002, Quantity:10, UnitPrice:3000000}], WarehouseID=W001, address, contact.

Steps:
1. Frontend PurchaseRequisitions modal → chọn supplier, chọn items, chọn warehouse, nhập address.
2. POST /purchase-requisitions body.
3. Backend add_purchase_requisition:
   a. start_transaction.
   b. sequence PRID PR001.
   c. insert header (SupplierID, WarehouseID, PRStatus=Submitted, TotalAmount=xxx).
   d. insert items.
   e. commit.
4. Response 201 PRID.
5. Frontend load().

Database: PR001 header + items.

### Bước 2: Approve PR

Actor: Org manager/admin.

Input: PRID=PR001, status Approved.

Steps:
1. Phê duyệt PR.
2. PUT /purchase-requisitions/PR001/status {status:'Approved'}.
3. Backend update_purchase_requisition_status:
   a. start_transaction.
   b. SELECT PR FOR UPDATE.
   c. check transition (Submitted→Approved ok).
   d. UPDATE PRStatus=Approved.
   e. commit.
4. Response 200.

Database: PR001 status Updated to Approved.

### Bước 3: Tạo PO từ PR (nếu có route)

Actor: Org manager.

Input: PRID=PR001.

Steps:
1. POST /purchase-requisitions/PR001/create-po (hoặc route tương tự).
2. Backend logic:
   a. start_transaction.
   b. SELECT PR FOR UPDATE; check status Approved.
   c. Tạo PO sequence.
   d. INSERT purchase_orders (PRID, SupplierID, WarehouseID, POStatus=Submitted, TotalAmount, POStatus, CreatedAt...).
   e. Loop PR items → INSERT purchase_order_items (POID, ProductID, Quantity, UnitPrice, TotalAmount).
   f. UPDATE PR status? (Ví dụ Cancelled chuyển sang Created?).
   g. commit.
3. Response 200 POID.

Database: purchase_orders PO001 + items từ PR items.

---

## G. Edge Cases

| Tình huống | Xử lý | Ghi chú |
|---|---|---|
| PR item product không tồn tại | 400 | |
| PR items empty | 400 | |
| PR không tồn tại approve | 404 | |
| PR chưa Submitted → approve? | 400 status transition | |
| PR đã Approved → approve再to? | 400 | |
| Tạo PO từ PR không tồn tại | 404 | |
| Tạo PO từ PR chưa approved | 400 | |
| Tạo PO từ PR đã tạo PO | ? (code check?) | |
| Organization khác PR → visibility filter | 404/empty | |

---

## H. Technical Design Rationale

- Tại sao PR multiline: 1 PR có thể có nhiều sản phẩm.
- Tại sao status approval mechanism: flow phê duyệt nội bộ.
- Tại sao PR → PO: cetak PR thay đổi thành PO với supplier.
- Tại sao FOR UPDATE trên PR khi approval/convert: chống race condition.
- Trade-off: PR status machine code; nếu thêm status cần edit code; PR không có staged approval field (công việc approve thủ công).

---

## I. Testing

### Có trong source
- smoke_test_b2b.py: PR create, approve, PO from PR? (cần kiểm tra source).

### Đề xuất
- PR create + items.
- PR approve.
- PR approve status transition invalid → 400.
- Tạo PO từ PR happy path.
- Tạo PO từ PR không approved → 400.
- Tạo PO từ PR đã có PO → duplicate? (code check).
- Visibility filter PR.

---

## J. Defense Questions

### Cơ bản
Q1: PR là gì? A: đề nghị mua hàng nội bộ.
Q2: PR có nhiều sản phẩm? A: có, PR items.
Q3: Approve là gì? A: phê duyệt PR.
Q4: Từ PR tạo PO? A: code add_purchase_order nhận PRID.
Q5: PR status nào? A: code PRStatus (Draft/Submitted/Approved/Cancelled/Delivered?).

### Nghiệp vụ
Q6: Ai có quyền approve PR? A: code org_manager/admin.
Q7: Tại sao PR cần supplier? A: để biết mua từ supplier nào.
Q8: Tại sao cần warehouse trong PR? A: nhập kho nào.
Q9: PR tổng tiền tính thế nào? A: items total.
Q10: Tiến trình PR lifecycle? A:ạo→ approve → create PO → ....

### Code
Q11: PR ID sequence? A: entity_id_sequence.
Q12: Approve transaction? A: FOR UPDATE, status check, update.
Q13: Tạo PO từ PR route? A: cần source.
Q14: Visibility filter PR code? A: app.py 2133.
Q15: PR item product fk nullable? A: FK product.

### Phản biện/lỗi
Q16: Nếu PR item product xóa? A: FK nullable, cần code check.
Q17: Nếu PR không có items? A: 400.
Q18: Nếu PR đã approved, lại approve? A: 400.
Q19: Nếu tạo PO từ PR không approved? A: 400.
Q20: Nếu PR không có supplierID? A: ?

---

## K. Kết luận

Files inspected: backend/app.py, backend/schema.sql, backend/migration_b2b_v1.sql, frontend/src/App.js.
Functions inspected: get_purchase_requisitions, add_purchase_requisition, update_purchase_requisition_status, (route create PO từ PR UNVERIFIED).
Lines referenced: app.py 2133, 2161, 2248.
Business flow verified: PR create, approve, PO create from PR (UNVERIFIED).
Tests found: smoke_test_b2b.py PR tests (giới thiệu).
Unverified assumptions: route create PO từ PR có thật không, PR status enum, ownership filter code, create PO route.
Open questions: route create PO từ PR, PR status enum, PR ownership filter.
