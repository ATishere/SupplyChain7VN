# AUDIT REPORT — SupplyChain7VN (ChainSync)

**Phạm vi:** `backend/` (Flask API: `app.py`, `db.py`, `schema.sql`), `frontend/src/App.js` (React SPA)
**Phương pháp:** đọc tĩnh toàn bộ source (1.756 dòng frontend + 327 dòng backend + 139 dòng schema), rà cross-reference giữa API ↔ UI ↔ DB
**Mức độ:** 🔴 Cao (chặn demo/bảo vệ được) · 🟠 Trung bình · 🟢 Thấp/Ghi chú

**Điểm mạnh cần phát huy khi bảo vệ:** truy vấn đều dùng tham số hóa (`%s`) → không có SQL injection cổ điển; có đầy đủ FK + `ON DELETE/UPDATE`; CORS giới hạn theo path `/api/*`; cấu hình DB đọc từ `.env`; có confirm dialog khi xóa ở Suppliers/Inventory/Customers; skeleton loading + toast + empty state chỉn chu.

---

## 1. LỖI LOGIC

### 1.1 Backend không có validation + không có error handling (🔴)

| # | Vấn đề | Vị trí |
|---|--------|--------|
| L1 | `d['SupplierID']`, `d['SupplierName']`… truy cập key trực tiếp → thiếu field là `KeyError` → HTTP 500 HTML, không phải JSON lỗi. Lặp lại ở **cả 6 resource** | `app.py:31,43,77,89,123,135,169,181,215,227,264,276` |
| L2 | Không kiểm tra độ dài: PK là `VARCHAR(10)` nhưng UI cho nhập tự do → MySQL lỗi 1406 → 500 | `schema.sql:12,24,40,51,65,77` + form ở `App.js:1069,1170,1273,1363,1456,1625` |
| L3 | Không kiểm tra kiểu/số âm: `UnitPrice`, `Capacity`, `QuantityAvailable`, `VatRate` nhận cả số âm / 0 | `app.py:77,123,169,264` |
| L4 | `request.json` không kiểm tra Content-Type / body rỗng → `request.json` raise 400/415; nên dùng `get_json(silent=True)` + validate | mọi hàm POST/PUT |
| L5 | **Không có `try/finally`**: connection mở ở đầu hàm, mọi exception (duplicate PK, FK fail, lỗi mạng) đều làm `conn.close()` bị bỏ qua → **rò rỉ connection** | `app.py:16-21,26-33,38-45…` (mọi handler) |
| L6 | Mỗi request mở 1 connection mới, **không connection pool** → chậm và vỡ khi nhiều client | `db.py:4-13` |
| L7 | DELETE/PUT luôn trả `200/201 "updated"` dù 0 dòng bị ảnh hưởng → không check `rowcount` → UI báo "thành công" với ID không tồn tại | `app.py:44-45,52-53,90-91…` |
| L8 | Không có error handler toàn cục (`@app.errorhandler`) → lỗi trả HTML mặc định của Flask, frontend `r.json()` fail | `app.py` |

### 1.2 Frontend không xử lý lỗi fetch (🔴)

| # | Vấn đề | Vị trí |
|---|--------|--------|
| L9 | `apiFetch/apiPost/apiPut/apiDel` **không check `r.ok`** → lỗi 4xx/5xx vẫn `.json()` rồi được gán vào state → `data.filter is not a function` hoặc dữ liệu sai im lặng | `App.js:121-124` |
| L10 | Gần như mọi `load()` **không có `.catch`** → khi backend chết, UI kẹt vĩnh viễn ở skeleton/Spinner | `App.js:871-875, 1015, 1111, 1208, 1301, 1407, 1508` |
| L11 | `save()` bắt `catch` nhưng Promise từ `fetch` chỉ reject khi lỗi mạng — lỗi 4xx/5xx **không reject** → luôn toast "thành công" dù server trả lỗi | `App.js:1019-1026, 1116-1123, 1213-1220, 1308-1315, 1411-1418, 1516-1523` |

### 1.3 Buggy cụ thể

| # | Mức | Mô tả | Vị trí |
|---|-----|-------|--------|
| L12 | 🔴 | **PUT `/orders/:id` không cập nhật `Status`** → admin đổi trạng thái trong modal Sửa thì bị bỏ qua im lặng (UPDATE không có cột Status) | `app.py:274` vs `App.js:1646-1650` |
| L13 | 🔴 | **Tồn kho không bao giờ trừ khi duyệt đơn** — duyệt Accept/Reject chỉ đổi chuỗi Status. Đặt hàng không check tồn, không trừ `QuantityAvailable` → bán vượt tồn kho, cảnh báo low-stock vô nghĩa | `app.py:306-315`, `App.js:670-677` |
| L14 | 🔴 | **Race condition sinh OrderID**: đọc max ID ở client rồi POST → 2 request đồng thời sinh cùng ID → duplicate PK. Ngoài ra `parseInt(OrderID.replace(/\D/g,""))` gộp mọi prefix vào một dãy | `App.js:663-669` |
| L15 | 🟠 | **Dashboard tính "Tổng doanh thu" = tổng Bill của MỌI đơn** kể cả `Pending`/`Rejected` → số liệu sai | `App.js:879` |
| L16 | 🟠 | Threshold cảnh báo không nhất quán: Dashboard low-stock `< 50`, trang Tồn kho tô màu `< 100` | `App.js:880` vs `App.js:1340` |
| L17 | 🟠 | Màu bar tồn kho dùng index mảng `i < lowStock.length && invData[i].qty < 50` → tô màu theo **vị trí**, không theo bản ghi → màu sai khi danh sách không đồng bộ | `App.js:944` |
| L18 | 🟠 | % sử dụng kho: `used/Capacity` — Capacity = 0 (form cho phép) → `NaN%`; cộng `QuantityAvailable` của **nhiều đơn vị khác nhau** (Cái/Bao/Thùng) rồi so với Capacity → vô nghĩa về vật lý | `App.js:1234-1235` |
| L19 | 🟠 | "Đơn hàng gần đây" = `slice().reverse()` trên kết quả **không có `ORDER BY`** → phụ thuộc thứ tự MySQL trả về, có thể sai hoàn toàn | `App.js:988`, `app.py:248` |
| L20 | 🟠 | Badge "pending" ở sidebar chỉ fetch lại khi đổi `screen/page` → sau khi Accept 1 đơn, badge vẫn hiển thị cũ | `App.js:1689-1695` |
| L21 | 🟠 | Frontend Orders `blank` mặc định `Status:"Accepted"` và `save()` ép `Status: form.Status \|\| "Accepted"` → đơn mới luôn được duyệt, mâu thuẫn với quy trình Pending/Approve | `App.js:1514,1518-1519` |
| L22 | 🟢 | `StatusBadge` mặc định `"Accepted"` khi status null → che giấu dữ liệu thiếu | `App.js:247,253` |
| L23 | 🟢 | `InvoiceModal`: `try/catch` quanh `new Date()` không có tác dụng (không throw) → ngày không hợp lệ ra `"NaN-NaN-NaN"` | `App.js:263-269` |
| L24 | 🟢 | Hóa đơn hiển thị `Qty = 1` hard-code & "Tổng cộng = Bill × (1+VAT)" tính lại từ `VatRate`, **bỏ qua cột `VatAmount` đã lưu** → DB và UI lệch nhau | `App.js:384,392,399` vs `schema.sql:85` |
| L25 | 🟢 | Xóa Product **không có confirm** (khác hẳn Suppliers/Inventory/Customers); xóa Order cũng không | `App.js:1159`, `App.js:1610` |
| L26 | 🟢 | Chuỗi tiếng Việt **bị lỗi mã hóa (mojibake) trong source**: `'Tiá»¬n máº·t'` (default PaymentMethod) và `LOáº I KHÃ¡CH HÃ€NG` — đã xác minh ở byte là UTF-8 bị encode lần 2 → dữ liệu ghi vào DB sẽ sai chính tả | `app.py:264,276`, `App.js:1459` |

---

## 2. LỖ HỔNG BẢO MẬT

| # | Mức | Lỗ hổng | Chi tiết / Vị trí |
|---|-----|---------|-------------------|
| S1 | 🔴 | **API hoàn toàn không có authentication/authorization** | Không có route `/api/login`, không JWT/session, không middleware bảo vệ. Bất kỳ ai curl `DELETE /api/suppliers/S001` hay `POST /api/orders` đều thành công. Toàn bộ lớp bảo mật nằm ở **client**. |
| S2 | 🔴 | **Đăng nhập hard-code phía client** | `if (form.username==="admin" && form.password==="admin123") onLogin()` — Ctrl+U là thấy; mở DevTools sửa 1 dòng là vào. `App.js:572`, hiển thị công khai ở `App.js:549,573,592` |
| S3 | 🔴 | **Cổng khách hàng = Broken Access Control (IDOR)** | "Đăng nhập" chỉ là đoán mã `C001…C005`; `handleLogin` còn **tải toàn bộ bảng customer** về client rồi tìm. Bất kỳ ai gõ `C002` cũng xem được đơn hàng của khách khác | `App.js:623-643, 650-658` |
| S4 | 🔴 | **CORS `origins: "*"`** | Site khác gọi được mọi endpoint (kể cả POST/PUT/DELETE). Kết hợp S1 = trang web độc hại có thể ghi/xxóa dữ liệu DB của anh | `app.py:8` |
| S5 | 🔴 | **Endpoint debug sửa dữ liệu qua GET** | `GET /api/fix-orders` UPDATE cứng 6 đơn hàng — không auth, GET có side-effect (gọi qua `<img src=...>` cũng chạy) | `app.py:288-304` |
| S6 | 🟠 | **`ssl_disabled=True` + DB user = `root`** | Kết nối MySQL không TLS; app chạy bằng tài khoản superuser → nếu lộ credentials thì mất toàn bộ DB | `db.py:12`, `backend/.env` |
| S7 | 🟠 | **`.env` không nằm trong `.gitignore`** | `.gitignore` chỉ có `node_modules/`. Hiện `.env` chưa được track (may), nhưng một lần `git add .` là credentials bay lên remote | `.gitignore`, `git status` |
| S8 | 🟠 | **API URL hard-code `http://127.0.0.1:5000`** | Không dùng `REACT_APP_API_URL` → bản deploy (README khai Vercel/Render) trỏ về localhost của người dùng → **demo online chắc chắn hỏng**; nếu đặt HTTPS sẽ mixed-content | `App.js:4` |
| S9 | 🟠 | Không có: rate limiting, HTTPS redirect, security headers (CSP/X-Frame-Options/HSTS), body size limit, logging nghi ngờ | `app.py` |
| S10 | 🟢 | In invoice dùng `doc.write(... + content.innerHTML ...)` | React đã escape nên rủi ro thấp, nhưng đây là pattern `document.write` cần tránh; nên dùng `DOMParser`/text node | `App.js:279` |
| S11 | 🟢 | XSS: **không có** `dangerouslySetInnerHTML` → điểm cộng; SQL injection: **không có** → điểm cộng. Nên nói rõ điều này khi bảo vệ | toàn code |

> **Ghi chú khi bị hỏi:** *"Vì sao không cần token?"* — câu trả lời đúng là **"vì demo, nhưng đây là lỗ hổng nghiêm trọng nhất của đồ án"**, không phải "vì đã có login ở frontend".

---

## 3. VẤN ĐỀ DATABASE

### 3.1 Ràng buộc còn thiếu (🔴/🟠)

| # | Vấn đề | Sửa gợi ý |
|---|--------|-----------|
| D1 | **Không có CHECK/điều kiện**: `UnitPrice >= 0`, `Capacity > 0`, `QuantityAvailable >= 0`, `VatRate BETWEEN 0 AND 100` → tồn kho âm, giá âm đều ghi được | Thêm `CHECK (...)` (MySQL 8+) |
| D2 | **Thiếu `UNIQUE (ProductID, WarehouseID)`** trong `inventory` → cùng sản phẩm在同一 kho tạo nhiều dòng, tổng tồn kho bị nhân đôi | `schema.sql:50-59` |
| D3 | **Thiếu ràng buộc nghiệp vụ**: không có cột `Quantity` trong `orders` (mua 1 cái duy nhất), không có `CreatedBy/CreatedAt/UpdatedAt`, không cột trạng thái thanh toán/địa điểm giao | mở rộng `orders` |
| D4 | `orders.Status` là `VARCHAR(20)` tự do → nhập "Pendding" cũng được, không đồng bộ với FE (`Accepted/Pending/Rejected`) | Dùng `ENUM(...)` hoặc bảng `status` |
| D5 | Không UNIQUE cho `Email`, `InvoiceNumber`, `TaxCode` → trùng lặp vô kiểm soát | thêm UNIQUE |
| D6 | **Không chỉ định charset/collation** (`utf8mb4_unicode_ci`) → rủi ro lỗi dấu tiếng Việt tùy máy chủ | `CREATE TABLE ... DEFAULT CHARSET=utf8mb4` |
| D7 | `ON DELETE CASCADE` ở `orders.CustomerID` → **xóa 1 khách là mất sạch toàn bộ lịch sử đơn hàng/invoice** của họ (UI chỉ hiện "xóa khách X", không cảnh báo gì) | `schema.sql:87-88`, `app.py:231-237` |
| D8 | `product.SupplierID ON DELETE SET NULL` → xóa NCC làm sản phẩm mồ côi (UI vẫn hiện mã NCC) | `schema.sql:31-33` |

### 3.2 Index & truy vấn

- **InnoDB tự tạo index cho cột FOREIGN KEY** → *không* nên nói "thiếu index FK" (thầy sẽ sửa lưng).
- **Thiếu index thật:** `orders(OrderDate)`, `orders(Status)`, `product(ProductName)`, `product(Category)`, `customer(CustomerName)` — các cột này đang bị `WHERE/filter` phía client.
- **Không có phân trang/`LIMIT`/`ORDER BY`**: mọi GET đều `SELECT *` → không xác định thứ tự (gây lỗi L19) và không scale.
- **Join ở client**: Dashboard tải 6 bảng đầy đủ rồi `find()` trong vòng lặp → O(n²); nên làm `JOIN` +聚合 `GROUP BY` ở DB (đồng thời đây là câu hỏi DBMS kinh điển).

### 3.3 Script schema (🟠)

| # | Vấn đề | Vị trí |
|---|--------|--------|
| D9 | Không idempotent: không `DROP TABLE IF EXISTS` / `CREATE TABLE IF NOT EXISTS` → chạy lần 2 lỗi PK | `schema.sql:11-91` |
| D10 | `INSERT INTO supplier VALUES (...)` **không liệt kê tên cột** → thêm 1 cột là toàn bộ script hỏng | `schema.sql:97,104,112,118,126,133` |
| D11 | Sample data nằm chung file schema → không tách seed/migration | `schema.sql:97-139` |
| D12 | Mẫu dữ liệu địa điểm là **địa điểm nước ngoài** trong khi UI là "SupplyChain7VN / Việt Nam" → không nhất quán, dễ bị hỏi | `schema.sql:97-131` |
| D13 | Không có VIEW, TRIGGER, Stored Procedure, không có transaction/`ROLLBACK` cho thao tác nhiều dòng (`fix-orders` commit 6 lệnh không rollback giữa chừng) | — |

---

## 4. CODE SMELL & ANTI-PATTERN

| # | Mức | Vấn đề | Vị trí |
|---|-----|--------|--------|
| C1 | 🔴 | **`App.js` 1.756 dòng / 117 KB trong 1 file** — 6 trang CRUD copy-paste gần như y hệt nhau (suppliers/products/warehouses/inventory/customers/orders) | `App.js` |
| C2 | 🟠 | Style inline `style={{...}}` hàng nghìn chỗ + 1 chuỗi CSS chèn vào `document.head` lúc **module load** → không có scoped style, không tái sử dụng, không hot-reload | `App.js:6-119` |
| C3 | 🟠 | Side-effect trong render: `_toastRef.fn = ...` được gán ngay trong thân component `ToastContainer` → vi phạm quy tắc React (gán ref khi render) | `App.js:146-152` |
| C4 | 🟠 | Không có router (state machine `screen/page`) → không refresh được URL, không deep-link, F5 mất trạng thái đăng nhập | `App.js:1684-1703` |
| C5 | 🟠 | `requirements.txt` **thiếu `python-dotenv`** trong khi `app.py:4` import `dotenv` → `pip install -r requirements.txt && python app.py` sẽ fail. Các thư viện **không pin version** | `backend/requirements.txt` |
| C6 | 🟢 | Test còn nguyên mặc định CRA, sẽ **fail** (`getByText(/learn react/i)`) → `npm test` đỏ ngay | `frontend/src/App.test.js` |
| C7 | 🟢 | `react@19.2.4` + `react-scripts@5.0.1` (CRA 5 thiết kế cho React 18) → warning/không tương thích testing-library | `frontend/package.json` |
| C8 | 🟢 | Script `"build": "CI= react-scripts build"` là cú pháp sh → **fail trên Windows cmd** | `frontend/package.json` |
| C9 | 🟢 | File rác: `fix_all.py` (20 KB), `fix_backend.ps1`, `app.py.backup`, `App.js.backup`, `App.css.backup`, `backend/package.json` + **`backend/node_modules/`** (chỉ chứa recharts), file `proc` | root / `backend/` |
| C10 | 🟢 | Code chết: `blank` của Orders + nhánh `modal==="add"` không còn UI nào kích hoạt; hàm `add_order` chỉ còn portal dùng | `App.js:1514-1523` |
| C11 | 🟢 | Ngôn ngữ trộn lung tung (vi/en) + câu dịch giả (`"Danh mục sản phẩm"` dịch từ *"catalog"*, `"No bản ghi tồn kho yet"`, `"thông minh"`) → UI thiếu chuyên nghiệp | `App.js:176,1331,443,451` |
| C12 | 🟢 | Không có `.env.example`, Dockerfile/docker-compose, CI, linter/format, logging, health-check endpoint | dự án |

---

## 5. TÍNH NĂNG CÒN THIẾU

**Bắt buộc có (P0 — để demo đúng nghĩa "chuỗi cung ứng"):**
1. **Xác thực thật**: bảng `user`, bcrypt + JWT/session, middleware bảo vệ mọi `/api/*`, phân quyền `admin` / `customer`, logout phía server.
2. **Xác thực cho Customer Portal**: mã khách + mật khẩu/token, endpoint `/api/auth/customer` — thay vì tải toàn bộ bảng khách về client.
3. **Validation server-side** + định dạng lỗi chuẩn `{error, code}` + HTTP status đúng (400/404/409/500).
4. **Trừ tồn kho khi duyệt đơn** + kiểm tra tồn trước khi đặt (transaction: `SELECT ... FOR UPDATE` → trừ → commit).
5. **Cột `Quantity` cho `orders`** + bảng `order_item` nếu muốn multi-line order.

**Nên có (P1):**
6. Phân trang + tìm kiếm/lọc **ở server** (`?page=&q=&status=`), `ORDER BY` tường minh.
7. Giao diện xóa kho (backend đã có DELETE), confirm khi xóa sản phẩm/đơn.
8. Làm mới badge pending tự động (polling/WebSocket) hoặc tính lại sau mỗi thao tác.
9. Log hoạt động (audit log: ai sửa gì, khi nào) — rất được thầy thích.
10. Import/Export CSV, in hóa đơn PDF thật (thay `document.write`).

**Điểm cộng nâng cao (P2):** Swagger/OpenAPI, Docker Compose, test (pytest + React Testing Library), chỉ mục + `EXPLAIN`, connection pool, rate limit, backup/restore DB.

---

## 6. ĐIỂM YẾU KHI BẢO VỆ ĐỒ ÁN (thầy có thể hỏi)

| # | Câu hỏi dễ gặp | Hướng trả lời / việc cần chuẩn bị |
|---|----------------|-----------------------------------|
| Q1 | *"Đăng nhập kiểm tra ở đâu? Sao curl vẫn gọi được API?"* | **Thừa nhận thẳng**: hiện chỉ hard-code ở client (App.js:572), API không auth. Kế hoạch fix: JWT + middleware. Đừng biện minh. |
| Q2 | *"Vì sao CORS là `*`?"* | Nên list origin cụ thể (`https://your-app.vercel.app`) + credentials. |
| Q3 | *"SQL injection thì sao?"* | Trả lời chắc: mọi truy vấn dùng placeholder `%s` (parameterized), không có string concat. Chỉ ra `app.py:28-31` làm ví dụ. |
| Q4 | *"Em chuẩn hóa dữ liệu đến mức nào? 3NF?"* | Chuẩn bị sơ đồ ER: PK/FK, giải thích `Bill`/`VatAmount` là **denormalize có chủ đích** để tránh join khi in hóa đơn. |
| Q5 | *"Có index không? Vì sao?"* | InnoDB tự index FK; các index cần thêm: `orders(OrderDate)`, `orders(Status)`, `product(ProductName)`. Show được `EXPLAIN` là điểm cộng. |
| Q6 | *"Xóa khách hàng thì các đơn của họ đi đâu?"* | Biết rõ `ON DELETE CASCADE` (schema.sql:87) → hiện đang mất dữ liệu. Giải pháp: soft delete hoặc `ON DELETE RESTRICT`. |
| Q7 | *"Hai người đặt đơn cùng lúc thì sao?"* | Nêu race condition ở `App.js:663-669` → sửa bằng `AUTO_INCREMENT` / UUID / sequence ở server. |
| Q8 | *"ACID thế nào? Transaction ở đâu?"* | **Chưa có** → cam kết thêm transaction cho luồng duyệt đơn (trừ tồn kho + cập nhật đơn trong 1 transaction). |
| Q9 | *"Vì sao dùng `root` kết nối DB, lại còn `ssl_disabled=True`?"* | Tạo user riêng với quyền tối thiểu (SELECT/INSERT/UPDATE/DELETE trên đúng schema) + bật SSL. |
| Q10 | *"Dashboard nhanh không? 100.000 đơn thì sao?"* | Hiện `SELECT *` 6 bảng + join ở client → trả lời: chuyển sang JOIN/GROUP BY ở DB, phân trang, thêm index, cache. |
| Q11 | *"Đơn hàng không có số lượng? Tồn kho có trừ không?"* | Đây là lỗ hổng nghiệp vụ lớn nhất (L13) — nếu chưa sửa thì **chủ động nêu trước** cùng plan sửa, sẽ được tôn trọng hơn là bị phát hiện. |
| Q12 | *"Tại sao giá trị VAT lưu ở DB nhưng hóa đơn tính lại?"* | Nêu lệch `VatAmount` vs tính toán ở `App.js:392` → chuẩn hóa: server tính VAT khi tạo đơn. |
| Q13 | *"README nói deploy Vercel/Render, sao API trỏ 127.0.0.1?"* | `App.js:4` hard-code → phải dùng `process.env.REACT_APP_API_URL`, nếu không demo online sẽ hỏng ngay khi thầy bấm. |
| Q14 | *"Đội ngũ dự án là ai?"* | README ghi **Nhóm SupplyChain7VN — AIT**. |
| Q15 | *"Coding style 1 file 1756 dòng?"* | Kế hoạch refactor: tách `components/`, `pages/`, `hooks/useCrud`, React Router. |
| Q16 | *"Có test không?"* | Hiện `App.test.js` mặc định (fail) và backend 0 test → nói rõ kế hoạch: pytest cho API + RTL cho UI. |
| Q17 | *"Dữ liệu mẫu sao lại ở nước ngoài?"* | `schema.sql:97-131` — đổi dữ liệu seed sang Việt Nam cho khớp branding. |
| Q18 | *"Tại sao có endpoint `fix-orders`?"* | Endpoint debug còn sót (app.py:288) → xóa trước bảo vệ. |

---

## 7. LỘ TRÌNH SỬA ƯU TIÊN

**P0 — làm ngay trước buổi bảo vệ (≈1 ngày):**
1. Xóa `/api/fix-orders`; sửa mojibake `Tiền mặt` (`app.py:264,276`) và `LOẠI KHÁCH HÀNG` (`App.js:1459`).
2. Sửa README: tên trường/thành viên thật, hướng dẫn chạy đúng, `REACT_APP_API_URL`.
3. Thêm `python-dotenv` vào `requirements.txt`; thêm `.env`, `*.backup`, `__pycache__/`, `.env.local` vào `.gitignore`.
4. Bọc mọi handler bằng `try/except + finally: close()`; trả JSON lỗi thống nhất; check `r.ok` + `.catch` ở frontend (sửa L9/L10/L11).
5. Thêm xác thực tối thiểu: JWT cho admin + token cho customer portal; bỏ login hard-code; giới hạn CORS theo origin.
6. Thêm `CHECK`/`UNIQUE` + `ORDER BY` tường minh + `COUNT(*)` rowcount khi UPDATE/DELETE.

**P1 — hoàn chỉnh đồ án (2–3 ngày):**
7. Transaction duyệt đơn → trừ tồn kho; thêm cột `Quantity`; sửa L12 (Status khi PUT), L15 (doanh thu), L18 (Capacity>0).
8. Phân trang + tìm kiếm server-side; cấu trúc lại code (tách file, generic CRUD hook).
9. Test: pytest (API) + RTL (UI); Docker Compose để dựng 1 lệnh.

**P2 — nâng cao:** audit log, Swagger, index + `EXPLAIN`, connection pool, CI.

---

*Report được sinh tự động từ việc đọc tĩnh source. Mọi tham chiếu dạng `file:dòng` có thể lệch vài dòng nếu code thay đổi.*
