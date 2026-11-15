# 🛡️ BÁO CÁO VÁ LỖ HỔNG BẢO MẬT (SECURITY PATCH REPORT)
## Dự án: ChainSync / SupplyChain7VN
**Ngày thực hiện:** 2026-11-09  
**Người thực hiện:** Chuyên gia Bảo mật  
**Mục tiêu:** Vá toàn bộ 3 lỗi CRITICAL và 4 lỗi HIGH theo yêu cầu, đảm bảo không làm gián đoạn logic nghiệp vụ.

---

## 📊 TỔNG QUAN KẾT QUẢ VÁ LỖ HỔNG

| Mã lỗ hổng | Mức độ | Trạng thái | File đã sửa | Mô tả biện pháp khắc phục |
|------------|--------|------------|-------------|----------------------------|
| **VULN-01** | 🔴 Critical | ✅ ĐÃ VÁ | `backend/app.py` | Tạo hàm kiểm tra `admin_required()`, chặn truy cập write API từ người dùng role `customer` (trả về 403 Forbidden). |
| **VULN-02** | 🔴 Critical | ✅ ĐÃ VÁ | `backend/app.py` | Sửa `GET /api/orders`: nếu role là `customer`, chỉ truy vấn đơn hàng khớp `CustomerID` từ JWT claims. |
| **VULN-09** | 🔴 Critical | ✅ ĐÃ VÁ | `backend/db.py` | Loại bỏ toàn bộ host/port/username MySQL hardcoded mặc định; raise `EnvironmentError` nếu thiếu biến môi trường. |
| **VULN-03** | 🟠 High | ✅ ĐÃ VÁ | `backend/app.py` | Thêm `admin_required()` vào `PATCH /api/orders/<oid>/status` ngăn khách hàng tự duyệt/từ chối đơn. |
| **VULN-04** | 🟠 High | ✅ ĐÃ VÁ | `backend/app.py` | Thêm `admin_required()` vào `PUT /api/orders/<oid>` và `DELETE /api/orders/<oid>` ngăn khách hàng sửa/xóa đơn. |
| **VULN-05** | 🟠 High | ✅ ĐÃ VÁ | `backend/app.py`, `backend/requirements.txt` | Tích hợp `Flask-Limiter` với giới hạn `5 per minute` trên các endpoint đăng nhập `/api/auth/login` và `/api/auth/customer-login`. |
| **VULN-11** | 🟠 High | ✅ ĐÃ VÁ | `backend/app.py` | Thêm validation giá trị âm: `Bill < 0` trong `add_order` và `update_order`; `UnitPrice < 0` trong `add_product` và `update_product`. |
| **VULN-06** | 🟡 Medium | ✅ ĐÃ VÁ | `frontend/src/App.js` | Xóa hiển thị tài khoản demo (`admin / admin123`, `C001 / customer123`) trên Landing Page, Login Page và Customer Portal. |
| **VULN-07** | 🟡 Medium | ✅ ĐÃ VÁ | `backend/app.py` | Thêm `admin_required()` vào `GET /api/customers`, bảo vệ thông tin khách hàng khỏi người dùng không phải admin. |
| **VULN-10** | 🟡 Medium | ✅ ĐÃ VÁ | `backend/app.py` | Loại bỏ fallback JWT secret `"dev-secret-change-me"`; bắt buộc cấu hình `JWT_SECRET_KEY` qua env. |
| **VULN-12** | 🟡 Medium | ✅ ĐÃ VÁ | `frontend/src/App.js` | Viết lại `handlePrint()`: sử dụng DOM cloning an toàn và bóc tách thẻ `<script>` thay vì nối chuỗi `innerHTML`. |

---

## 🔍 CHI TIẾT CÁC THAY ĐỔI THEO TỪNG FILE

### 1. [`backend/app.py`](backend/app.py)

1. **Bảo mật JWT & Khởi tạo Rate Limiter:**
   - Kiểm tra `JWT_SECRET_KEY` bắt buộc từ môi trường (tránh giả lập token với secret mặc định).
   - Khởi tạo `Limiter(get_remote_address, app=app, default_limits=[], storage_uri="memory://")`.
   - Áp dụng decorator `@limiter.limit("5 per minute")` cho `auth_login` và `auth_customer_login`.

2. **Cơ chế Phân quyền RBAC (`admin_required`):**
   - Định nghĩa hàm kiểm tra quyền quản trị viên:
     ```python
     def admin_required():
         claims = get_jwt()
         if claims.get("role") != "admin":
             return jsonify({"error": "Forbidden: admin role required", "code": 403}), 403
         return None
     ```
   - Áp dụng kiểm tra cho toàn bộ write APIs:
     - Suppliers: `POST /api/suppliers`, `PUT /api/suppliers/<sid>`, `DELETE /api/suppliers/<sid>`
     - Products: `POST /api/products`, `PUT /api/products/<pid>`, `DELETE /api/products/<pid>`
     - Warehouses: `POST /api/warehouses`, `PUT /api/warehouses/<wid>`, `DELETE /api/warehouses/<wid>`
     - Inventory: `POST /api/inventory`, `PUT /api/inventory/<iid>`, `DELETE /api/inventory/<iid>`
     - Customers: `GET /api/customers`, `POST /api/customers`, `PUT /api/customers/<cid>`, `DELETE /api/customers/<cid>`
     - Orders: `PUT /api/orders/<oid>`, `DELETE /api/orders/<oid>`, `PATCH /api/orders/<oid>/status`

3. **Chống rò rỉ đơn hàng theo IDOR:**
   - Trong `get_orders()`, kiểm tra claim `role`. Nếu `role != 'admin'`, lọc theo `CustomerID=%s` với `customer_id` trích xuất trực tiếp từ token đã ký.

4. **Kiểm tra dữ liệu số âm (Validation):**
   - `add_order()` & `update_order()`: chặn `Bill < 0`.
   - `add_product()` & `update_product()`: chặn `UnitPrice < 0`.

---

### 2. [`backend/db.py`](backend/db.py)

- Xóa toàn bộ default parameters chứa domain MySQL, username và port production.
- Kiểm tra rõ ràng các biến `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`. Nếu thiếu, ứng dụng sẽ chủ động báo lỗi thay vì kết nối ngầm.

---

### 3. [`backend/requirements.txt`](backend/requirements.txt)

- Bổ sung thư viện `flask-limiter` vào danh sách dependencies.

---

### 4. [`frontend/src/App.js`](frontend/src/App.js)

1. **Chống XSS khi In Hóa Đơn (`handlePrint`):**
   - Không nối trực tiếp `content.innerHTML` vào `doc.write()`.
   - Sử dụng `content.cloneNode(true)`, loại bỏ các thẻ `<script>`, sau đó thêm trực tiếp node an toàn vào document iframe.

2. **Dọn dẹp Thông tin Đăng nhập Demo trên UI:**
   - Xóa dòng hiển thị `admin / admin123` tại Landing Page và Login Page.
   - Xóa dòng hiển thị `C001 / customer123` tại Cổng khách hàng.

---

## 🧪 KẾT QUẢ KIỂM THỬ XÁC MINH

1. **Kiểm tra cú pháp Backend:**
   - Lệnh: `python -m py_compile backend/app.py backend/db.py`
   - Kết quả: **Thành công (Exit code 0)** — Cú pháp Python hoàn toàn hợp lệ.

2. **Kiểm tra biên dịch Frontend:**
   - Lệnh: `npm run build` tại thư mục `frontend`
   - Kết quả: **Compiled successfully** — Tạo production build thành công tại `frontend/build/`.
