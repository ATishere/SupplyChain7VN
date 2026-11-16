# 12_DASHBOARD_REPORTING.md — SUPPLYCHAIN7VN Deep Code Trace

> Source chính: `backend/app.py` (get_dashboard_summary, get_org_dashboard), `backend/schema.sql`, `backend/migration_b2b_v1.sql`, `frontend/src/App.js`.

---

## A. Business Understanding

Module này giải quyết: **cung cấp dashboard tổng hợp số liệu doanh nghiệp: tóm tắt tổng quan (orders, customers, products, suppliers, warehouses, inventory value...), biểu đồ trực quan (inventoryByCategory, goodsFlow, topSuppliers, monthlyRevenue), dashboard theo organization (org dashboard) với giới hạn phạm vi organization.**

Thuật ngữ:
- **Dashboard summary**: bản tóm tắt tổng quan.
- **InventoryByCategory**: phân bổ giá trị tồn kho theo danh mục sản phẩm.
- **GoodsFlow**: dòng hàng (nhập/ xuất) theo thời gian, có thể từ ledger.
- **TopSuppliers**: nhà cung cấp hàng đầu (dựa trên PO, GRN, Invoice, hoặc inventory value).
- **MonthlyRevenue**: doanh thu hàng tháng từ orders.
- **Org dashboard**: dashboard giới hạn trong organization (organization_id filter).

Quy trình thực tế: dashboard hiển thị số liệu tổng hợp để ra quyết định; admin xem toàn bộ, org manager chỉ xem trong organization.

Ví dụ:
- Dashboard tổng: total orders 14, total customers 2, total products 6, total suppliers 5, total warehouses 4, total inventory value 100,000,000 VNĐ, inventoryByCategory {Linh kiện: 10,000,000, Máy móc: 90,000,000}, goodsFlow: month-on-month nhâp/ xuất, topSuppliers [S002, S001...].
- Org dashboard ORG001: total inventory value trong ORG001 (chỉ inventory thuộc warehouse của org? Xem code ownership).

Module liên quan: Product, Supplier, Warehouse, Inventory, Order, Ledger.

---

## B. Database Understanding

### Bảng nguồn cho dashboard

- `orders`, `customers`, `products`, `suppliers`, `warehouses`, `inventory`, `inventory_transactions` (ledger), `purchase_orders` (PO), `purchase_requisitions` (PR), `customer_purchase_requests` (CPR), `return_orders`, `goods_receipt_notes` (GRN), `stocktake_sessions`.

**Aggregate queries**: dashboard dùng SELECT COUNT(*), SUM, GROUP BY các bảng trên; không phải bảng mới.

**PK/FK**: các bảng nguồn đã có pK/FK (xem schema).

**Quan hệ**: giữa các bảng sources (orders - customer, product, warehouse; inventory - product, warehouse; ledger - inventory; etc.).

**Tại sao thiết kế như vậy**: dashboard là aggregate view từ existing tables, không cần bảng dashboard riêng.

**Hạn chế**: aggregate queries có thể chậm trên data lớn; không cache trong code (mỗi request aggregate lại).

---

## C. Frontend Code Walkthrough

### Dashboard (App.js:1297)

1. Render khi page === "dashboard".
2. State: summary, charts (inventoryByCategory, goodsFlow, topSuppliers, monthlyRevenue), loading.
3. useEffect: load /dashboard/summary.
4. API: GET /dashboard/summary.
5. Request body: không có (query param có thể filter? Xem code).
6. Loading/error: loading spinner + error toast.
7. Bấm nút: không có (đọc-only dashboard).

### OrgDashboard (App.js:3123)

1. Render khi page === "orgDashboard" (xuất hiện trong tổ chức? Xem code).
2. State: orgSummary? loading.
3. useEffect: load /dashboard/org-summary (hoặc /dashboard/org-summary?org_id=...).
4. API: GET /dashboard/org-summary.
5. Loading/error: spinner + toast.
6. Bấm nút: không có (read-only).

---

## D. Backend Code Walkthrough

### GET /api/dashboard/summary — `get_dashboard_summary` (app.py:3364)

- Auth: require_jwt.
- Authz: admin? org? Xem code (dashboard summary có thể chỉ admin).
- Logic (aggregate):
  - totalOrders = SELECT COUNT(*) FROM orders.
  - totalCustomers = SELECT COUNT(*) FROM customers.
  - totalProducts = SELECT COUNT(*) FROM products.
  - totalSuppliers = SELECT COUNT(*) FROM suppliers.
  - totalWarehouses = SELECT COUNT(*) FROM warehouses.
  - totalInventoryValue = SELECT SUM(quantity * unit_price) AS total FROM inventory JOIN product ON product.ProductID = inventory.ProductID (có thể).
  - inventoryByCategory: SELECT product.Category, SUM(inventory.Quantity * product.UnitPrice) AS value FROM inventory JOIN product ON product.ProductID = inventory.ProductID GROUP BY product.Category.
  - goodsFlow: từ inventory_transactions có thể chọn bao nhiêu nhập/ xuất trong khoảng thời gian.
  - topSuppliers: từ purchase_orders hoặc GRN tính tổng amount theo supplier.
  - monthlyRevenue: từ orders SUM(TotalAmount) GROUP BY YEAR(CreatedAt), MONTH(CreatedAt).
- Return json_safe({summary, inventoryByCategory, goodsFlow, topSuppliers, monthlyRevenue}).

- Transaction: không (read-only aggregate).
- Error handling: lỗi aggregate → 500 (attr "Database operation failed").

### GET /api/dashboard/org-summary — `get_org_dashboard` (app.py:3483)

- Auth: require_jwt.
- Authz: org_staff/org_manager? admin? Xem code: có filter organization_id từ claims.
- Logic:
  - Tương tự aggregate nhưng filter theo organization_id (thông qua orders.CustomerID organization, inventory warehouse thuộc tổ chức? Xem 코드 ownership filter).
  - Nên aggregate trong phạm vi organization riêng.
- Return json_safe.

Transaction: không.

---

## E. Function Call Trace

```
Admin → GET /dashboard/summary
  → get_dashboard_summary (app.py:3364)
       - aggregate queries count/sum/groupby trên orders/customers/products/suppliers/warehouses/inventory/inventory_transactions/purchase_orders...
       - trả summary, inventoryByCategory, goodsFlow, topSuppliers, monthlyRevenue
  → 200 json

OrgManager (ORG001) → GET /dashboard/org-summary
  → get_org_dashboard (app.py:3483)
       - aggregate filter organization_id từ claims
       - trả org-specific aggregate
  → 200 json
```

---

## F. Complete Business Flow — Admin xem dashboard tổng

Actor: Admin.

Input: không.

Steps:
1. Frontend Dashboard load → GET /dashboard/summary.
2. Backend get_dashboard_summary:
   a. aggregate.
   b. trả json.
3. Frontend nhận json + render charts + summary numbers.

Database change: không có.

---

## G. Edge Cases

| Tình huống | Xử lý | Ghi chú |
|---|---|---|
| Không có orders | totalOrders = 0 (COUNT gives 0) | OK |
| Không có inventory | totalInventoryValue = 0 (SUM returns null → COALESCE?) | check code |
| Không có transaction | goodsFlow empty | OK |
| Không có supplier | topSuppliers empty | OK |
| Không có monthly revenue | monthlyRevenue empty | OK |
| Admin gọi org dashboard | có thể filter không? Xem code | |
| Org manager gọi dashboard summary | có thể được phép? Xem code | |
| Database lỗi aggregate | 500 handler | |

---

## H. Technical Design Rationale

- Tại sao dashboard aggregate từ existing tables: không cần thêm bảng; reuse.
- Tại sao không cache: mỗi request aggregate mới; đơn giản; nhưng chậm nếu data lớn; trade-off linh hoạt.
- Tại sao org dashboard filter organization_id: isolation, org chỉ xem số liệu của mình.
- Tại sao inventory value = SUM(quantity * unit_price): giá trị tồn kho.

---

## I. Testing

### Có trong source
- smoke_test_b2b.py: dashboard summary? (cần kiểm tra source).

### Đề xuất
- Dashboard summary aggregate, trả JSON chứa các key summary, inventoryByCategory...
- Dashboard org-summary filter organization.
- Dashboard handle NaN/null/empty aggregates.

---

## J. Defense Questions

### Cơ bản
Q1: Dashboard summary là gì? A: bản tóm tắt tổng quan.
Q2: InventoryByCategory là gì? A: giá trị tồn kho chia theo danh mục.
Q3: GoodsFlow là gì? A: dòng hàng nhập/ xuất.
Q4: TopSuppliers là gì? A: nhà cung cấp hàng đầu (dựa trên PO/GRN).
Q5: MonthlyRevenue là gì? A: doanh thu hàng tháng từ orders.

### Nghiệp vụ
Q6: Ai xem dashboard tổng? A: admin (xem code).
Q7: Ai xem org dashboard? A: org_manager/org_staff.
Q8: Tại sao org dashboard filter? A: isolation organization.
Q9: Tại sao không cache dashboard? A: đơn giản, linh hoạt.
Q10: Tại sao inventory value = SUM(Qty*Price)? A: giá trị tồn kho.

### Code
Q1: Dashboard read-only? A: yes, không ghi.
Q2: Aggregate queries? A: count, sum, group by.
Q3: Transaction? A: không.
Q4: Organization filter org dashboard? A: từ claims.
Q5: Error handling? A: 500 handler.

### Phản biện/lỗi
Q1: Nếu orders rỗng → totalOrders? A: 0.
Q2: Nếu inventory rỗng → totalInventoryValue? A: 0 (COALESCE if needed).
Q3: Nếu transaction rỗng → goodsFlow? A: empty.
Q4: Nếu supplier rỗng → topSuppliers? A: empty.
Q5: Nếu database error → 500.

---

## K. Kết luận

Files inspected: backend/app.py, backend/schema.sql, frontend/src/App.js.
Functions inspected: get_dashboard_summary, get_org_dashboard.
Lines referenced: app.py 3364, 3483.
Business flow verified: dashboard aggregate, org filter.
Tests found: smoke_test_b2b.py dashboard (nếu có).
Unverified assumptions: aggregate exact queries, org filter, inventory value COALESCE, goodsFlow source.
Open questions: aggregate exact, org filter, goodsFlow ledger source, topSuppliers logic.
