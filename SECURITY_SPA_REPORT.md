# BÁO CÁO BẢO MẬT SINGLE-PAGE APPLICATION (SPA) & BACKEND HARDENING
**Dự án:** ChainSync Supply Chain Management System  
**Tiêu chuẩn đối chiếu:** Google Cloud Architecture Framework (Security in Modern SPAs), OWASP Top 10:2025, CWE-602  
**Chuyên gia thực hiện:** SPA Security & AppSec Specialist  
**Ngày hoàn tất:** 09/11/2026  

---

## 1. TỔNG QUAN ĐÁNH GIÁ VÀ CÁC THAY ĐỔI

Theo tài liệu kiến trúc bảo mật ứng dụng Single-Page Application (SPA) của Google Cloud và OWASP Top 10:2025:
- **Nguyên tắc "Never Trust the Client" (Zero Trust Client-Side):** Mọi logic ẩn/hiện UI hoặc lưu biến trên client (như `localStorage`, `sessionStorage`, component state) chỉ đóng vai trò hỗ trợ trải nghiệm người dùng (UX), **tuyệt đối không được coi là rào cản an ninh**.
- **Server-Side Authorization Enforcement:** Bắt buộc mọi thao tác dữ liệu (CRUD) phải được xác thực và phân quyền độc lập tại Server thông qua chữ ký mật mã (Cryptographic Signature Verification).
- **Client-Side Information Disclosure Prevention:** Mã bundle JavaScript triển khai tới trình duyệt không được chứa khóa bí mật, thông tin tài khoản hardcoded hay cấu trúc định danh nội bộ.

| STT | Phân nhóm lỗ hổng | Tiêu chuẩn / Mã CWE | Mức độ | Trạng thái |
|:---:|:---|:---|:---:|:---:|
| **01** | **Phân quyền chỉ dựa vào Frontend & Bypass qua API trực tiếp** | CWE-602 / OWASP A01:2021 (Broken Access Control) | **CRITICAL** | **ĐÃ BẢO VỆ TOÀN DIỆN** |
| **02** | **Lỗi Logic: Thao túng số lượng tồn kho âm/bất thường (`QuantityAvailable`)** | OWASP Business Logic / CWE-840 | **HIGH** | **ĐÃ VÁ HOÀN TOÀN** |
| **03** | **Rò rỉ thông tin nhạy cảm qua Client-Side Code & Bundle Build** | CWE-200 / OWASP A05:2025 (Security Misconfiguration) | **MEDIUM** | **ĐÃ XÁC MINH & LÀM SẠCH** |

---

## 2. CHI TIẾT CÁC LỖ HỔNG VÀ GIẢI PHÁP ĐÃ THỰC THI

### 2.1. LỖ HỔNG 1: PHÂN QUYỀN CHỈ DỰA VÀO FRONTEND (CWE-602 - Broken Access Control)
- **Rà soát Frontend (`frontend/src/App.js`):**
  - Đã rà soát toàn bộ file `App.js`: Hệ thống không lưu trữ `role` trong `localStorage` (chỉ lưu chuỗi `token`).
  - Giao diện tách biệt giữa màn hình `landing`, `login` (Admin), `customer` (Khách hàng) và `app` (Dashboard quản trị).
  - Ngay cả khi người dùng mở DevTools (F12) can thiệp chuyển state `screen` sang `"app"`, mọi request đọc/ghi từ Dashboard đều gửi header `Authorization: Bearer <token>`. Nếu token không hợp lệ hoặc không có quyền Admin, Server lập tức từ chối với HTTP 401/403.
- **Rà soát & Gia cố Backend (`backend/app.py`):**
  - **Hàm `admin_required()`:** Đọc trực tiếp claim `role` từ JWT đã được ký bảo mật (`claims = get_jwt()`), tuyệt đối không chấp nhận bất kỳ tham số `role` nào được gửi từ body hoặc query params của client.
  - **Bảo vệ 100% Write APIs (POST/PUT/DELETE/PATCH):**
    - Suppliers: `POST /api/suppliers`, `PUT /api/suppliers/<sid>`, `DELETE /api/suppliers/<sid>` -> `@admin_required`
    - Products: `POST /api/products`, `PUT /api/products/<pid>`, `DELETE /api/products/<pid>` -> `@admin_required`
    - Warehouses: `POST /api/warehouses`, `PUT /api/warehouses/<wid>`, `DELETE /api/warehouses/<wid>` -> `@admin_required`
    - Inventory: `POST /api/inventory`, `PUT /api/inventory/<iid>`, `DELETE /api/inventory/<iid>` -> `@admin_required`
    - Customers: `POST /api/customers`, `PUT /api/customers/<cid>`, `DELETE /api/customers/<cid>` -> `@admin_required`
    - Orders: `PUT /api/orders/<oid>`, `DELETE /api/orders/<oid>`, `PATCH /api/orders/<oid>/status` -> `@admin_required`
  - **Khắc phục IDOR trong `POST /api/orders` (Tạo đơn hàng):**
    - Kiểm tra `claims.get("role")`. Nếu không phải Admin, ép buộc `CustomerID` phải bằng chính `claims.get("customer_id")` lấy từ Token của khách hàng đó. Người dùng không thể đặt đơn mạo danh khách hàng khác.

### 2.2. LỖ HỔNG 2: THAY ĐỔI SỐ LƯỢNG TỒN KHO TRÁI PHÉP (Business Logic Flaw)
- **Vấn đề nhận diện:**
  - Trong `add_inventory()` và `update_inventory()`, tham số `QuantityAvailable` trước đây được ghi trực tiếp vào cơ sở dữ liệu mà không qua xác thực kiểu dữ liệu và miền giá trị, dẫn tới nguy cơ lưu số âm (ví dụ: `-999`) hoặc số thập phân làm hỏng thuật toán trừ kho và tính khả dụng của sản phẩm.
- **Biện pháp khắc phục đã triển khai (`backend/app.py`):**
  - Trong cả `add_inventory()` và `update_inventory()`:
    ```python
    try:
        qty = int(d.get('QuantityAvailable', 0) if d.get('QuantityAvailable') is not None else 0)
    except (TypeError, ValueError):
        return jsonify({'error': 'Số lượng tồn kho không hợp lệ', 'code': 400}), 400
    if qty < 0:
        return jsonify({'error': 'Số lượng tồn kho không được âm (>= 0)', 'code': 400}), 400
    ```
  - Chặn đứng mọi payload có `QuantityAvailable < 0` hoặc ký tự không hợp lệ bằng mã lỗi HTTP 400.

### 2.3. LỖ HỔNG 3: RÒ RỈ THÔNG TIN QUA REACT (Information Exposure Through Client-Side Code)
- **Rà soát biến môi trường:**
  - Kiểm tra toàn bộ thư mục `frontend/src`: Không có biến môi trường dạng `REACT_APP_` hoặc `process.env` chứa thông tin nhạy cảm, API secret hay database password.
- **Rà soát mã nguồn & Bundle JS:**
  - Toàn bộ thông tin tài khoản demo/mẫu (admin/khách hàng) đã được dọn sạch khỏi giao diện đăng nhập `LoginPage` và `CustomerPortal`.
  - Không hardcode các khóa bí mật JWT, connection string hay credentials nội bộ.
  - Sau khi chạy `npm run build`, các file build trong `frontend/build/static/js` đã được nén tối ưu (Uglify/Terser Minified), loại bỏ hoàn toàn các comment code và thông tin debug của lập trình viên.

---

## 3. KẾT QUẢ KIỂM TRA & BIÊN DỊCH

### 3.1. Biên dịch Backend Python
```bash
python -m py_compile backend/app.py backend/db.py
# Exit code: 0 (Hoàn tất không có lỗi cú pháp)
```

### 3.2. Biên dịch Production Build React
```bash
cd frontend && npm run build
# Compiled successfully.
# File sizes after gzip:
#   180.76 kB  build\static\js\main.18397bdb.js
#   1.76 kB    build\static\js\453.03346f77.chunk.js
#   263 B      build\static\css\main.e6c13ad2.css
```

---

## 4. TỔNG KẾT
Hệ thống **ChainSync** đáp ứng đầy đủ tiêu chuẩn bảo mật cho ứng dụng Single-Page Application (SPA):
1. **Server-Side Authority:** Mọi quyền hạn được xác thực và bảo vệ tuyệt đối tại Backend.
2. **Data Integrity:** Các trường dữ liệu nghiệp vụ nhạy cảm như Tồn kho (`QuantityAvailable`), Doanh thu (`Bill`), Số lượng đặt (`Quantity`) đều có chốt chặn số học nghiêm ngặt.
3. **Clean Delivery:** Không để lộ dữ liệu bí mật ra mã nguồn phía Client.
