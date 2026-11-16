# 13_CSV_EXPORT.md — SUPPLYCHAIN7VN Deep Code Trace

> Source chính: `frontend/src/App.js` (CSV export), `backend/app.py` (không có backend CSV route riêng — toàn bộ export từ frontend), `backend/schema.sql` (không có bảng CSV).

---

## A. Business Understanding

Module này giải quyết: **xuất dữ liệu dưới dạng CSV từ giao diện trước (frontend), cho phép người dùng tải xuống file CSV chứa danh sách đơn hàng (orders) để dùng cho công việc báo cáo, tra cứu offline.**

Thuật ngữ:
- **CSV (Comma Separated Values)**: định dạng file văn bản, mỗi dòng là 1 record, các cột phân tách bằng dấu phẩy (có thể thêm BOM cho Excel tiếng Việt).
- **CSV export**: xuất dữ liệu hiện có trong giao diện (thường từ state) thành file CSV để tải xuống.
- **Frontend export**: export xảy ra ở browser, không đụng database (chỉ lấy dữ liệu đã có từ API response).

Quy trình thực tế:
1. Người dùng xem danh sách orders.
2. Click "Export CSV" / "Tải xuống CSV".
3. Browser sinh file CSV từ danh sách orders hiện tại (dữ liệu đã fetch từ API).
4. Tải xuống file orders.csv.

Ví dụ thực tế: người dùng quản lý orders, export danh sách 14 orders ra file CSV, mở bằng Excel.

Module liên quan: Order (dữ liệu export), Dashboard (không export CSV).

**Lưu ý**: backend không có route CSV; export hoàn toàn từ frontend, dữ liệu từ API responses đã có.

---

## B. Database Understanding

Backend không có bảng CSV. Dữ liệu CSV xuất từ frontend state (đã fetch từ API order).

Không có schema/table CSV.

**Hạn chế**: export CSV frontend chỉ xuất dữ liệu đang load trong giao diện (có thể là paginated, không phải toàn bộ orders nếu chưa load hết). Nếu người dùng cần export tất cả orders, cần backend route CSV.

---

## C. Frontend Code Walkthrough

### CSV export trong Orders (App.js:2105)

1. Render khi page === "orders".
2. State: data (list orders), CSVLink (button/link export).
3. State load orders: GET /orders → data.
4. CSV export: khi click "Export CSV" (hoặc link), hàm `convertToCSV(data, headers)` → mã hóa CSV → tạo Blob → URL.createObjectURL → tải xuống file.

4. Function `convertToCSV(orderList, headers)`:
   - Map each order thành array of values theo headers.
   - Join values bằng comma.
   - Join rows bằng newline.
   - Return CSV string.

5. Tải xuống: `const blob = new Blob([csvString], {type:'text/csv;charset=utf-8;'}); const url = URL.createObjectURL(blob); const a = document.createElement('a'); a.href = url; a.download = 'export.csv'; a.click(); URL.revokeObjectURL(url);`.

6. Loading/error: không; export từ state data đã có.

### Header CSV example (orders)

Headers có thể: `OrderID, ProductID, CustomerID, WarehouseID, Quantity, TotalAmount, OrderStatus, ShippingAddress, ContactName, PhoneNumber, CreatedAt` (tương ứng với order fields).

Xem code Orders component (App.js 2105) để biết exact headers và biến đổi.

---

## D. Backend Code Walkthrough

Backend không có route CSV export dedicated.

Không có endpoint CSV.

**Tại sao không có backend CSV**: đơn giản, export frontend; tiết kiệm backend. nhưng trade-off: chỉ export số lượng orders đang load (pagination).

---

## E. Function Call Trace

```
Orders page → data (orders list) from GET /orders
  → user clicks Export CSV
  → convertToCSV(data, headers)
       - map orders to rows
       - csv string
  → blob = new Blob([csvString], {type})
  → url = URL.createObjectURL(blob)
  → a.download = "orders.csv"
  → a.click() → download
  → URL.revokeObjectURL(url)
```

---

## F. Complete Business Flow — Export CSV orders

Actor: Admin/OrgManager.

Input: orders list (state data).

Steps:
1. Frontend Orders load data từ /orders.
2. User click "Export CSV".
3. Frontend gọi convertToCSV(data, headers) → csv string.
4. Tạo blob → object URL.
5. Tạo element <a> + click download.
6. Browser tải xuống file orders.csv.

Database change: không có.

---

## G. Edge Cases

| Tình huống | Xử lý | Ghi chú |
|---|---|---|
| Dữ liệu orders rỗng | CSV có header (empty rows?) | Xem code |
| Dữ liệu có special characters (tên tiếng Việt) | UTF-8 BOM (EF BB BF) để Excel hiển thị đúng? Xem code | Có thể không có BOM → Excel sai encoding |
| Dữ liệu lớn | Browser xử lý ổn; file lớn → download → success | |
| Pagination: chỉ export page hiện tại | CSV chỉ export page loaded | Trade-off |
| export khi đang loading | data rỗng → CSV header rỗng | |
| error fetch orders | không có data → export rỗng | |

---

## H. Technical Design Rationale

- Tại sao frontend export: đơn giản, không cần backend route; nhưng trade-off: chỉ export data đang load (pagination).

- Tại sao Blob download: browser native tải xuống.

- Tại sao UTF-8 BOM optional: Excel tiếng Việt cần BOM; nếu không có →编码錯誤.

---

## I. Testing

### Có trong source
- Không có backend CSV route.

### Đề xuất
- Export CSV từ orders page → tải xuống file CSV.
- CSV header đúng.
- Dữ liệu orders rỗng → CSV header rỗng (hoặc không download).
- UTF-8 BOM nếu cần Excel.

---

## J. Defense Questions

### Cơ bản
Q1: CSV export là gì? A: xuất dữ liệu dạng file CSV tải xuống.
Q2: Backend CSV route có không? A: không, frontend export.
Q3: Dữ liệu CSV từ đâu? A: state data (đã fetch từ API).
Q4: CSV headers là gì? A: order fields (xem code).
Q5: Tải xuống thế nào? A: Blob + object URL + click download.

### Nghiệp vụ
Q6: Tại sao frontend export? A: đơn giản.
Q7: Tại sao không backend CSV? A: front-end export.
Q8: Export paginated data? A: chỉ export page loaded.
Q9: Export data rỗng? A: header rỗng.
Q10: UTF-8 BOM? A: optional (Excel tiếng Việt cần).

### Code
Q1: convertToCSV làm gì? A: map orders to rows, join comma, join newline.
Q2: Download mechanism? A: Blob + ObjectURL + <a>.click.
Q3: Pagination export? A: chỉ export page loaded.
Q4: Error handling? A: không (frontend export).
Q5: Data source? A: state orders data.

### Phản biện/lỗi
Q1: Nếu data rỗng → CSV? A: header rỗng.
Q2: Nếu không có BOM → Excel sai encoding? A: có thể.
Q3: Nếu paginated → export không đầy đủ? A: chỉ page loaded.
Q4: Nếu loading → export rỗng? A: yes.
Q5: Nếu muốn export tất cả orders? A: cần backend CSV route.

---

## K. Kết luận

Files inspected: frontend/src/App.js (Orders CSV export), backend/app.py (không có route CSV).
Functions inspected: convertToCSV (frontend), download mechanism.
Lines referenced: App.js 2105 (Orders).
Business flow verified: frontend CSV export orders.
Tests found: không có dedicated test.
Unverified assumptions: CSV headers exact, BOM, pagination.
Open questions: exact CSV fields, BOM presence, pagination limit.
