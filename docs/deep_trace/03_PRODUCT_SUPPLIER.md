# 03_PRODUCT_SUPPLIER.md — SUPPLYCHAIN7VN Deep Code Trace

> Source chính: `backend/app.py`, `backend/schema.sql`, `frontend/src/App.js`.

---

## A. Business Understanding

Module này giải quyết vấn đề: **quản lý hàng hóa (product) và nhà cung cấp (supplier), lưu thông tin liên hệ, địa điểm, đánh giá nhà cung cấp, danh mục, đơn giá bán.**

Thuật ngữ:
- **Product**: hàng hóa, có ProductID (mã hàng/SKU), ProductName, Category, UnitPrice, SupplierID, Unit, Origin.
- **Supplier**: nhà cung cấp, SupplierID, SupplierName, ContactNumber, Location, TaxCode, Email, Rating, OnTimeRate.
- **Category**: danh mục hàng hóa (thường string thô: Máy móc, Nguyên liệu, Bao bì, Linh kiện...).
- **UnitPrice**: đơn giá bán (không phải mua).
- **Rating**: đánh giá nhà cung cấp 1-5 sao.
- **OnTimeRate**: tỷ lệ đúng hạn giao hàng 0-100%.

Quy trình thực tế: nhà cung cấp cung cấp nhiều sản phẩm; sản phẩm có đơn giá bán; nhà cung cấp được đánh giá thủ công; sản phẩm thuộc nhiều kho.

Ví dụ: P001 "Động cơ công nghiệp A4" (Máy móc), đơn giá 12,500,000 VNĐ, supplier S002 "Công ty CP Thiết bị Công nghiệp Việt", rating 5, on-time 96%.

Module liên quan: Inventory (sản phẩm có tồn kho), Order (bán hàng), CPR/PO (bán và mua).

---

## B. Database Understanding

### Bảng `product` — `backend/schema.sql`

Mục đích: hàng hóa.

Cột quan trọng:
- ProductID PK (đồng thời là SKU).
- ProductName NOT NULL.
- Category VARCHAR(50).
- UnitPrice DECIMAL(15,2) NOT NULL CHECK >=0.
- SupplierID FK → supplier (nullable).
- Unit VARCHAR(20) DEFAULT 'Cái'.
- Origin VARCHAR(50) DEFAULT 'Việt Nam'.

PK/FK: ProductID PK; SupplierID FK → supplier ON DELETE SET NULL ON UPDATE CASCADE.

Quan hệ:
- 1 supplier ← N product (SupplierID nullable → 1 supplier nhiều sản phẩm, nhưng nếu supplier xóa thì product.SupplierID null).
- product 1 ← N inventory (ProductID FK NOT NULL).
- product 1 ← N orders (ProductID FK nullable? schema gốc orders.ProductID FK → product ON DELETE SET NULL).
- product 1 ← N purchase_order_items (ProductID FK).
- product 1 ← N customer_purchase_request_items (ProductID FK).
- product 1 ← N return_orders (ProductID FK).
- product 1 ← N purchase_requisition_items (ProductID FK).
- product 1 ← N stocktake_items (ProductID FK).

Tại sao thiết kế: ProductID làm SKU, supplier FK cho biết hàng từ đó; Category string để linh hoạt.

Hạn chế: Không có bảng category riêng → không ràng buộc danh mục chuẩn, category string thô; không có bảng giá mua/bán tách; UnitPrice đơn giá bán, không có giá mua.

### Bảng `supplier` — `backend/schema.sql`

Mục đích: nhà cung cấp.

Cột:
- SupplierID PK.
- SupplierName NOT NULL.
- ContactNumber, Location, TaxCode, Email (UNIQUE).
- Rating INT 1-5.
- OnTimeRate DECIMAL(5,2) 0-100.

PK/FK: SupplierID PK.

Quan hệ: supplier 1 ← N product (SupplierID).

Tại sao: lưu thông tin liên hệ, đánh giá thủ công.

Hạn chế: Rating/OnTimeRate thủ công nhập, không tính từ lịch sử giao hàng thực tế.

---

## C. Frontend Code Walkthrough

### Products (App.js:1634)

1. Render khi page === "products".
2. State: data, suppliers, modal, form, search, delTarget.
3. useEffect: load /products + /suppliers.
4. API:
   - GET /products.
   - GET /suppliers.
   - POST /products (tạo).
   - PUT /products/<id> (sửa).
   - DELETE /products/<id> (xóa).
5. Request body tạo: form (ProductID, ProductName, Category, UnitPrice, SupplierID, Unit, Origin).
6. UnitPrice tự động tính? Frontend form form: UnitPrice từ form.
7. Loading/error/success: showToast + load().
8. Unit input: Category ảnh hưởng đơn vị hiển thị (unitVi translation).
9. Bấm nút: + Thêm sản phẩm → modal → Lưu → apiPost → load.

### Suppliers (App.js:1533)

1. Render khi page === "suppliers".
2. State: data, modal, form, search, delTarget.
3. useEffect: load /suppliers.
4. API: GET /suppliers, POST /suppliers (tạo), PUT /suppliers/<id> (sửa), DELETE /suppliers/<id> (xóa).
5. Request body: SupplierID, SupplierName, ContactNumber, Location, TaxCode, Email, Rating, OnTimeRate.
6. Rating hiển thị StarRating, onTimeRate hiển thị số %.
7. Bấm nút: + Thêm nhà cung cấp → modal → Lưu → load.

---

## D. Backend Code Walkthrough

### GET /api/products — `get_products` (app.py:1251)
- Auth: require_jwt.
- Authz: không require admin.
- Logic: SELECT * FROM product ORDER BY ProductID → trả json.
- SQL: SELECT * FROM product ORDER BY ProductID.
- Transaction: không.
- Response: list product.

### POST /api/products — `add_product` (app.py:1261)
- Authz: `admin_required()`.
- Validation: UnitPrice float >=0.
- Logic: INSERT INTO product (ProductID, ProductName, Category, UnitPrice, SupplierID, Unit, Origin) VALUES (%s,%s,%s,%s,%s,%s,%s) (d['ProductID'], d['ProductName'], d['Category'], unit_price, d['SupplierID'], d.get('Unit','Cái'), d.get('Origin','Việt Nam')).
- Response: 201 {'message':'Product added'}.

### PUT /api/products/<pid> — `update_product` (app.py:1282)
- Authz: admin_required.
- Validation: extract_whitelisted_fields (PRODUCT_ALLOWED_UPDATE); ProductID không đổi; ProductName, Category, UnitPrice, SupplierID bắt buộc; UnitPrice float >=0; product tồn tại.
- Logic: UPDATE product SET ProductName=%s, Category=%s, UnitPrice=%s, SupplierID=%s, Unit=%s, Origin=%s WHERE ProductID=%s.
- Response: 200 message.

### DELETE /api/products/<pid> — `delete_product` (app.py:1316)
- Authz: admin_required.
- Logic: DELETE FROM product WHERE ProductID=%s; nếu rowcount=0 → 404 rollback; commit.
- Response: 200 message.

### GET /api/suppliers — `get_suppliers` (app.py:1157)
- Authz: không admin.
- Logic: SELECT * FROM supplier ORDER BY SupplierID → trả json.
- Transaction: không.

### POST /api/suppliers — `add_supplier` (app.py:1167)
- Authz: admin_required.
- Validation: Rating int 1-5, OnTimeRate float 0-100.
- Logic: INSERT INTO supplier (SupplierID, SupplierName, ContactNumber, Location, TaxCode, Email, Rating, OnTimeRate) VALUES (d['SupplierID'], d['SupplierName'], d['ContactNumber'], d['Location'], d.get('TaxCode'), d.get('Email'), rating, on_time_rate).
- Response: 201 {'message':'Supplier added'}.

### PUT /api/suppliers/<sid> — `update_supplier` (app.py:1191)
- Authz: admin_required.
- Validation: extract_whitelisted_fields SUPPLIER_ALLOWED_UPDATE; SupplierID không đổi; SupplierName, ContactNumber, Location bắt buộc; SupplierID tồn tại; Rating/OnTimeRate int/float 1-5/0-100.
- Logic: UPDATE supplier SET SupplierName=%s, ContactNumber=%s, Location=%s, TaxCode=%s, Email=%s, Rating=%s, OnTimeRate=%s WHERE SupplierID=%s.
- Response: 200 message.

### DELETE /api/suppliers/<sid> — `delete_supplier` (app.py:1232)
- Authz: admin_required.
- Logic: DELETE FROM supplier WHERE SupplierID=%s; nếu rowcount=0 → 404 rollback; commit.
- Response: 200 message.

---

## E. Function Call Trace

### Backend admin thêm product

```
Admin UI → apiPost('/products', {ProductID:'P007', ProductName:'...', Category:'Máy móc', UnitPrice:1000000, SupplierID:'S002'})
  → add_product (app.py:1261)
       - unit_price validation >=0
       - INSERT INTO product (...)
       - commit
  → 201
```

### Backend admin thêm supplier

```
Admin UI → apiPost('/suppliers', {SupplierID:'S007', SupplierName:'...', ContactNumber:'...', Location:'...', TaxCode:'...', Email:'...', Rating:4, OnTimeRate:90})
  → add_supplier (app.py:1167)
       - Rating, OnTimeRate validation
       - INSERT INTO supplier (...)
       - commit
  → 201
```

---

## F. Complete Business Flow — Thêm sản phẩm mới

Actor: Admin.

Input: ProductID='P007', ProductName='Bộ điều khiển PLC M', Category='Linh kiện', UnitPrice=1500000, SupplierID='S004', Unit='Bộ', Origin='Việt Nam'.

Steps:
1. Admin Products modal form → Lưu.
2. apiPost('/products', body).
3. add_product:
   a. unit_price = float(body.UnitPrice); check >=0.
   b. INSERT INTO product (ProductID, ProductName, Category, UnitPrice, SupplierID, Unit, Origin).
   c. commit.
4. Response 201.
5. Frontend load() re-fetch /products → render product mới.

Database change: inserted product P007.

---

## G. Edge Cases

| Tình huống | Xử lý | Ghi chú |
|---|---|---|
| UnitPrice âm | 400 | |
| UnitPrice thiếu | 400 | |
| ProductID trùng | 400 (thường duplicate key xử lý sau) | Kiểm tra DB constraint |
| SupplierID không tồn tại | Không kiểm tra tồn tại supplier khi thêm product (nullable) | Cho phép supplierID null |
| PUT product không có ProductName | 400 | |
| PUT supplier không có SupplierName | 400 | |
| Rating không hợp lệ | 400 | |
| OnTimeRate không hợp lệ | 400 | |
| SupplierID không đổi PUT | 400 (extract_whitelisted_fields) | |
| Xóa supplier có product | ON DELETE SET NULL → sản phẩm supplierID null | |
| Xóa product có inventory | ON DELETE CASCADE → inventory row delete | |

---

## H. Technical Design Rationale

- Tại sao ProductID làm SKU: đơn giản, không bảng SKU riêng.
- Tại sao SupplierID nullable: sản phẩm có thể chưa có supplier, hoặc supplier xóa vẫn giữ sản phẩm (null).
- Tại sao rating thủ công: đơn giản, không cần tính lịch sử giao hàng; nhưng không chính xác nếu không cập nhật.
- Tại sao FK ON DELETE SET NULL supplier→product, CASCADE product→inventory/orders: supplier xóa thì sản phẩm không mất, nhưng inventory/orders liên quan bị ảnh hưởng (lưu ý CASCADE inventory/orders).
- Trade-off: Category string không chuẩn → linh hoạt nhưng khó maintainability.

---

## I. Testing

### Có trong source
- smoke_test_b2b.py không test product/supplier cụ thể.
- (Không có test unit).

### Đề xuất
- POST product happy path.
- POST product UnitPrice âm → 400.
- POST product SupplierID null → ok.
- PUT product update UnitPrice.
- DELETE product → category cascade inventory.
- POST supplier happy path.
- POST supplier Rating >5 → 400.
- POST supplier OnTimeRate >100 → 400.
- DELETE supplier → product SupplierID null.

---

## J. Defense Questions

### Cơ bản
Q1: ProductID là gì? A: mã hàng/SKU.
Q2: Category lưu thế nào? A: string thô, không bảng category.
Q3: Supplier rating tính tự động không? A: không, thủ công.
Q4: Supplier xóa thì sản phẩm? A: SupplierID null (ON DELETE SET NULL).
Q5: Product xóa thì inventory? A: CASCADE delete inventory row.

### Nghiệp vụ
Q6: Tại sao supplier nullable? A: sản phẩm có thể chưa có supplier.
Q7: UnitPrice là gì? A: đơn giá bán.
Q8: Category có ràng buộc chuẩn không? A: không, string thô.
Q9: Rating 1-5 là gì? A: đánh giá nhà cung cấp.
Q10: OnTimeRate là gì? A: % giao hàng đúng hạn.

### Code
Q11: Validation product nào? A: UnitPrice >=0.
Q12: Validation supplier nào? A: Rating 1-5, OnTimeRate 0-100.
Q13: FK product-supplier? A: ON DELETE SET NULL.
Q14: FK supplier delete behavior? A: SET NULL.
Q15: FK product delete behavior inventory? A: CASCADE.

### Phản biện/lỗi
Q16: Nếu supplier xóa, product mất thông tin supplier? A: SupplierID null, mất liên kết.
Q17: Rating thủ công cập nhật? A: PUT supplier cập nhật.
Q18: Category viết sai chính tả? A: vẫn lưu, không validation.
Q19: Giá bán thay đổi? A: PUT product cập nhật UnitPrice.
Q20: Nếu product không có supplier ID? A: null.

---

## K. Kết luận

Files inspected: backend/app.py, backend/schema.sql, frontend/src/App.js.
Functions inspected: get_products, add_product, update_product, delete_product, get_suppliers, add_supplier, update_supplier, delete_supplier.
Lines referenced: app.py 1157-1316, 1251-1316.
Business flow verified: product CRUD, supplier CRUD.
Tests found: không có test cụ thể.
Unverified assumptions: product SupplierID nullable, rating manual.
Open questions: FK cascade product→inventory orders, category standardization.
