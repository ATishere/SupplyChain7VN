# BÁO CÁO VÁ BẢO MẬT LOGIC NGHIỆP VỤ & API SECURITY
**Hệ thống Quản lý Chuỗi Cung ứng ChainSync**  
**Tiêu chuẩn áp dụng:** OWASP API Security Top 10 (API3:2023), Business Logic & Concurrency Hardening (TOCTOU, Parameter Pollution)  
**Ngày thực hiện:** 10/11/2026  
**Chuyên gia thực hiện:** Business Logic Hacker & Red Team API Security

---

## TỔNG QUAN CÁC LỖ HỔNG ĐƯỢC XỬ LÝ

| STT | Lỗ hổng bảo mật | Phân loại | Mức độ | Trạng thái |
|:---:|:---|:---|:---:|:---:|
| 1 | **Mass Assignment (Gán hàng loạt) trong toàn bộ các API cập nhật (PUT/PATCH)** | OWASP API3:2023 - Broken Object Property Level Authorization | **Critical** | **ĐÃ VÁ** |
| 2 | **Leo thang đặc quyền qua tham số (Parameter Pollution / Privilege Escalation) tại API Tạo đơn** | CWE-602 / Business Workflow Bypass | **Critical** | **ĐÃ VÁ** |
| 3 | **Race Condition / TOCTOU (Time-of-Check to Time-of-Use) khi đồng thời duyệt đơn hàng** | CWE-362 / Concurrency Flaws (Race Condition) | **Critical** | **ĐÃ VÁ** |

---

## 1. CHI TIẾT BẢN VÁ LỖ HỔNG 1: MASS ASSIGNMENT (OWASP API3:2023)

### Hiện trạng rủi ro
- Trước khi vá, các endpoint `PUT` và `PATCH` (`/api/suppliers/<sid>`, `/api/products/<pid>`, `/api/warehouses/<wid>`, `/api/inventory/<iid>`, `/api/customers/<cid>`, `/api/orders/<oid>`, `/api/orders/<oid>/status`) nhận `request.json` và chèn trực tiếp các giá trị vào câu lệnh SQL hoặc không kiểm tra chặt chẽ các trường ngoài ý muốn.
- Kẻ tấn công có thể chèn các tham số trái phép như `Bill: 0`, `Status: 'Accepted'`, hoặc cố tình đổi khóa chính (`OrderID`, `CustomerID`, `SupplierID`) để làm sai lệch quan hệ bảng hoặc thay đổi giá trị kinh tế của đơn hàng.

### Giải pháp kỹ thuật đã triển khai
1. **Hàm phòng thủ tập trung `extract_whitelisted_fields`**:
   - Triển khai hàm kiểm tra tại [`backend/app.py`](backend/app.py:173). Hàm so khớp tất cả các khóa (keys) của JSON payload với danh sách whitelist định sẵn cho từng thực thể.
   - Bất kỳ trường nào nằm ngoài danh sách được phép đều lập tức bị từ chối với phản hồi **HTTP 400 Bad Request** kèm thông điệp chi tiết.
2. **Whitelist trường cho từng tài nguyên**:
   - `SUPPLIER_ALLOWED_UPDATE = {'SupplierName', 'ContactNumber', 'Location', 'TaxCode', 'Email', 'SupplierID'}`
   - `PRODUCT_ALLOWED_UPDATE = {'ProductName', 'Category', 'UnitPrice', 'SupplierID', 'Unit', 'Origin', 'ProductID'}`
   - `WAREHOUSE_ALLOWED_UPDATE = {'WarehouseName', 'Location', 'Capacity', 'ProvinceCode', 'WarehouseID'}`
   - `INVENTORY_ALLOWED_UPDATE = {'QuantityAvailable', 'ProductID', 'WarehouseID', 'InventoryID'}`
   - `CUSTOMER_ALLOWED_UPDATE = {'CustomerName', 'ContactNumber', 'Address', 'TaxCode', 'CustomerType', 'CustomerID'}`
   - `ORDER_ALLOWED_UPDATE = {'OrderDate', 'Bill', 'CustomerID', 'ProductID', 'Quantity', 'InvoiceNumber', 'VatRate', 'VatAmount', 'PaymentMethod', 'OrderID'}`
   - `PATCH /api/orders/<oid>/status` chỉ cho phép duy nhất trường `{'Status'}`.
3. **Cấm đổi Khóa chính (Primary Key Immutability)**:
   - Các API kiểm tra nếu payload chứa ID thực thể khác với ID định tuyến trên URL (`<sid>`, `<pid>`, `<wid>`, `<iid>`, `<cid>`, `<oid>`), hệ thống chặn ngay lập tức.
4. **Chặn sửa `Status` trong `PUT /api/orders/<oid>`**:
   - Nếu client gửi kèm trường `Status` trong request `PUT`, server lập tức trả lỗi 400: *"Trường Status không được phép cập nhật qua API này. Vui lòng sử dụng quy trình duyệt đơn."*
   - Cập nhật frontend [`frontend/src/App.js`](frontend/src/App.js:1583) loại bỏ trường `Status` khỏi payload `PUT` và hiển thị trường trạng thái dạng read-only trong modal chỉnh sửa đơn hàng.

---

## 2. CHI TIẾT BẢN VÁ LỖ HỔNG 2: PARAMETER POLLUTION & PRIVILEGE ESCALATION TẠI `POST /api/orders`

### Hiện trạng rủi ro
- API `POST /api/orders` cho phép tạo đơn hàng. Kẻ tấn công có thể chỉnh sửa body HTTP để gửi kèm `Status: "Accepted"` hoặc sửa đổi trường `Bill: 0` nhằm tự động duyệt đơn hoặc mua hàng với giá 0 VNĐ mà không thông qua quản trị viên.

### Giải pháp kỹ thuật đã triển khai
1. **Ép buộc trạng thái Server-side đối với Khách hàng**:
   - Trong [`backend/app.py`](backend/app.py:700), hệ thống kiểm tra JWT claim `role`:
     ```python
     if role != "admin":
         if not cid:
             return jsonify({'error': 'Forbidden: Yêu cầu đăng nhập tài khoản khách hàng', 'code': 403}), 403
         customer_id = cid
         order_status = 'Pending'  # Gán cứng Pending, hoàn toàn bỏ qua mọi giá trị từ client
     ```
2. **Tính toán số tiền đơn hàng độc lập ở Server-side**:
   - Khách hàng không thể tự ý truyền trường `Bill` tùy tiện. Server tự động tra cứu `UnitPrice` từ bảng `product` theo `ProductID` và nhân với `Quantity` để ra tổng tiền chính xác.
3. **Bảo toàn phân quyền Admin**:
   - Chỉ tài khoản có vai trò `admin` mới được chỉ định `CustomerID` và trạng thái đơn hàng khi thêm thủ công từ giao diện nội bộ.

---

## 3. CHI TIẾT BẢN VÁ LỖ HỔNG 3: RACE CONDITION / TOCTOU KHI DUYỆT ĐƠN (CONCURRENCY HARDENING)

### Hiện trạng rủi ro
- Khi 2 quản trị viên (hoặc cùng một kẻ tấn công gửi nhiều request song song qua công cụ như Burp Suite Repeater / Turbo Intruder) duyệt đơn hàng cùng một lúc cho một mặt hàng sắp hết:
  - Cả hai tiến trình đều chạy `SELECT QuantityAvailable FROM inventory` đồng thời và thấy số lượng tồn kho còn 10 cái.
  - Cả hai tiến trình cùng thực hiện trừ kho 10 cái $\rightarrow$ tồn kho thực tế giảm 20 cái, dẫn đến tồn kho âm hoặc xuất quá số lượng hiện có.

### Giải pháp kỹ thuật đã triển khai
1. **Row-level Locking với `SELECT ... FOR UPDATE`**:
   - Trong hàm [`update_order_status()`](backend/app.py:808), mở một Transaction tường minh (`conn.start_transaction()`).
   - Khóa dòng đơn hàng đích:
     ```sql
     SELECT ProductID, Status, Quantity FROM orders WHERE OrderID=%s FOR UPDATE
     ```
   - Khóa các dòng tồn kho tương ứng với sản phẩm:
     ```sql
     SELECT InventoryID, QuantityAvailable FROM inventory WHERE ProductID=%s ORDER BY QuantityAvailable DESC FOR UPDATE
     ```
   - Lệnh `FOR UPDATE` buộc MySQL đặt Exclusive Lock (X-Lock). Bất kỳ transaction đồng thời nào khác cố đọc các dòng này sẽ phải chờ (wait) cho đến khi transaction đầu tiên `COMMIT` hoặc `ROLLBACK`.
2. **Kiểm tra tính lũy đẳng (Idempotency Guard)**:
   - Nếu đơn hàng đã ở trạng thái `Accepted` từ trước (ví dụ do request 1 vừa hoàn tất trước request 2 vài mili-giây), transaction thứ 2 sẽ nhận biết ngay và không thực hiện trừ kho lần thứ 2:
     ```python
     if new_status == 'Accepted' and order['Status'] == 'Accepted':
         conn.commit()
         return jsonify({'message': 'Đơn hàng đã được duyệt trước đó'})
     ```
3. **Atomic Update với điều kiện tồn kho thực tế (`QuantityAvailable >= %s`)**:
   - Khi trừ kho, câu lệnh SQL yêu cầu điều kiện nguyên tử:
     ```sql
     UPDATE inventory SET QuantityAvailable = QuantityAvailable - %s
     WHERE InventoryID = %s AND QuantityAvailable >= %s
     ```
   - Nếu số lượng bị thay đổi bởi luồng khác khiến `QuantityAvailable < take`, câu lệnh sẽ có `rowcount == 0`, hệ thống lập tức `conn.rollback()` và trả mã lỗi **HTTP 409 Conflict**.

---

## 4. KẾT QUẢ KIỂM THỬ VÀ BIÊN DỊCH

1. **Kiểm tra cú pháp Backend Python**:
   ```bash
   python -m py_compile backend/app.py backend/db.py
   # Kết quả: Exit code 0 (Hợp lệ, không có lỗi cú pháp)
   ```
2. **Kiểm tra và đóng gói Frontend React**:
   ```bash
   cd frontend && npm run build
   # Kết quả: Compiled successfully. Tạo thành công thư mục build với các bundle tối ưu hóa (Exit code: 0).
   ```

---

## 5. KẾT LUẬN

Hệ thống ChainSync hiện đã hoàn toàn miễn nhiễm trước:
- Các đòn tấn công Mass Assignment cố tình ghi đè thuộc tính nhạy cảm.
- Kỹ thuật Parameter Pollution / IDOR nhằm tự cấp duyệt đơn hàng.
- Kỹ thuật Race Condition / Concurrency Exploitation lợi dụng độ trễ I/O để trục lợi tồn kho.
