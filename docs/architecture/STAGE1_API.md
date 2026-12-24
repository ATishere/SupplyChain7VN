# Giai đoạn 1: thay đổi API và việc giao diện phải làm

Mọi lỗi có dạng `{"error": "<thông báo tiếng Việt>", "code": <HTTP>, "error_code"?: "..."}`.

## 0. Việc giao diện BẮT BUỘC (không làm thì màn hình hỏng)

| Màn hình | Lý do | Cách sửa |
|---|---|---|
| `pages/org/OrgCatalog.js` | `GET /suppliers` nay 403, `Promise.all` hỏng cả trang | Bỏ lời gọi và cột nhà cung cấp |
| `Returns` trong `App.js` (tổ chức cũng dùng, mục `returns` của `NAV_ORG`) | `GET /warehouses` nay 403 | Chỉ gọi `/warehouses` khi là admin |
| Form đơn hàng (`App.js`, `utils/orders.js` `orderCreatePayload`) | Gửi `OrderID` nay 400 | Bỏ ô "Mã đơn hàng" và trường này |
| Form tạo tổ chức (`App.js`) | Gửi `OrganizationID`/`OrganizationCode` khi tạo nay 400 | Bỏ ô "Mã tổ chức" lúc tạo (lúc sửa giữ nguyên) |
| Trả hàng | `RefundStatus` không còn là `Completed` | Hiển thị `Pending` = "Chờ hoàn tiền"; không ghi "đã hoàn tiền" |

## 1. Endpoint mới: tài khoản (chỉ admin) - cần màn hình mới

### GET /api/admin/users?customer_id=&role=
200: `[{UserID, Username, Role, FullName, Position, Email, Status: "Active"|"Inactive", CustomerID, CustomerName, CreatedAt}]`
(`CustomerID` null với admin). Lỗi: 403. Giới hạn 30/phút.

### POST /api/admin/users
Body: `{Username, Password, FullName, Role, CustomerID?, Position?, Email?}`
- `Role`: `admin` | `org_manager` | `org_staff` | `customer`.
- `CustomerID`: cấm với admin, bắt buộc với vai trò khác. `org_*` cần khách `Business`; `customer` cần khách `Individual`, mỗi khách một tài khoản.
- `Username`: 3-50 ký tự `A-Z a-z 0-9 . _ -`. `Password`: tối thiểu 10 ký tự, tối đa **72 byte** (tiếng Việt có dấu tốn 2-3 byte/ký tự), không quá phổ biến.

201: `{message, Username, Role}`. Lỗi: 400 (thiếu/sai dữ liệu), 403, 404 (không có hoặc đã xóa khách), 409 (trùng username, khách ngừng hoạt động, sai loại khách, khách đã có tài khoản). 20/phút.

### PUT /api/admin/users/<username>
Body (gửi trường cần đổi): `{FullName?, Position?, Email?, Status?: "Active"|"Inactive", Password?}`.
200: `{message}`. Đặt lại mật khẩu hoặc khóa làm token cũ của người đó mất hiệu lực.
Lỗi: 400, 404, 403 khi (a) tự đổi `Status`/`Password` của mình (dùng `/api/auth/change-password`), (b) đặt lại mật khẩu **của admin khác** (để không đăng nhập thay được rồi tự duyệt). Khóa admin khác thì được.

UI: màn hình "Tài khoản" cho admin (danh sách, tạo, khóa/mở, đặt lại mật khẩu); nút "Cấp tài khoản" ở khách hàng/tổ chức.

## 2. Người tạo không được tự duyệt (403, `error_code: "SELF_APPROVAL"`)

| Endpoint | Bị chặn khi | "Người tạo" |
|---|---|---|
| PATCH `/api/purchase-requisitions/<id>/status` | `Approved` | người lập PR |
| PATCH `/api/customer-purchase-requests/<id>/status` | `Submitted` (duyệt nội bộ), `Approved` | người lập CPR |
| PATCH `/api/orders/<id>/status` | `Accepted` | người tạo đơn (admin chuyển CPR thành đơn là người tạo) |
| PATCH `/api/returns/<id>/status` | `Approved` | người lập phiếu trả |

Từ chối/hủy chứng từ của mình vẫn được. Danh sách `GET /api/returns` có thêm `CreatedByUserID`. UI: hiện nguyên văn `error`; hệ thống cần ít nhất 2 admin.

## 3. Phân quyền (K13, K14)

| Endpoint | Không phải admin |
|---|---|
| GET `/api/suppliers`, `/api/warehouses` | 403 |
| GET `/api/products` | không có `SupplierID`, `UnitCost` |
| GET `/api/inventory` | `[{ProductID, QuantityAvailable}]`, một dòng mỗi sản phẩm, tổng `max(tồn - giữ, 0)`; không có kho, `InventoryID`, `QuantityReserved` |
| PUT `/api/customers/<id>` | chỉ `org_manager` và `customer` sửa hồ sơ của mình (`ContactNumber`, `Address`); `org_staff` 403. UI: ẩn nút sửa với staff |

## 4. Khách đã xóa hoặc ngừng hoạt động (K09)

- `POST /api/auth/login`, `/api/auth/customer-login`: 403. Token đang dùng: 403 ở mọi API (trễ tối đa bằng TTL cache phiên).
- `POST /api/orders`, `PUT /api/orders/<id>`: 404 (đã xóa) hoặc 409 (ngừng hoạt động).
- Duyệt đơn (`Accepted`), duyệt/chuyển CPR: 409. Hủy/từ chối vẫn được.
- `PUT /api/organizations/<id>` với tổ chức đã xóa: 404. `POST /api/organizations` liên kết khách đã xóa: 404.

## 5. Mã chứng từ do server sinh

- `POST /api/orders`: `OrderID` không rỗng => 400 `CLIENT_CODE_NOT_ALLOWED`.
- `POST /api/organizations`: `OrganizationID`/`OrganizationCode` không rỗng và khác `CustomerID` liên kết => 400 `CLIENT_CODE_NOT_ALLOWED`. Đọc mã mới từ `OrganizationID` trong phản hồi 201.
- Mã danh mục (khách, NCC, sản phẩm, kho) vẫn do người dùng đặt.

## 6. Khách hàng và tổ chức (K15)

- `PUT /api/customers/<id>` là cập nhật từng phần: chỉ trường được gửi mới đổi (gửi `""` cho `TaxCode` là xóa). Trường bắt buộc nếu gửi thì không được rỗng.
- Đổi `Business` sang `Individual` khi còn tài khoản tổ chức: 409.
- `POST /api/organizations` kèm `CustomerID` có sẵn: trường bỏ trống giữ giá trị cũ.

## 7. CPR và PR không còn kẹt (K17, K18)

- Đơn sinh từ CPR bị xóa/hủy/từ chối và CPR không còn đơn hiệu lực => CPR về `Approved` (chuyển đơn lại được).
- CPR `Approved` được `Rejected` (admin, cần `RejectReason`) hoặc `Cancelled` (admin, org_manager, customer). UI: thêm hai nút này ở trạng thái `Approved`.
- Hủy PO lập từ PR, không còn PO nào khác => PR về `Approved`.

## 8. Giá mua (K11)

- `POST /api/products`, `PUT /api/products/<id>`: thêm `UnitCost` (tùy chọn, >= 0) = giá mua của NCC ưu tiên. Không gửi/`null`/`""` = giữ nguyên. `GET /api/products` (admin) trả `UnitCost` (có thể null). UI: thêm ô "Giá mua".
- `POST /api/purchase-orders`:
  - Từ PR: `{PRID, SupplierID, UnitPrice?}` (PR một dòng) hoặc `Items: [{ProductID, UnitPrice}]`. Số lượng luôn theo PR. Sản phẩm ngoài PR: 400.
  - Giá mặc định: giá nhập > `UnitCost` của đúng NCC đó > giá niêm yết.
  - Phản hồi thêm `Lines: [{ProductID, Quantity, UnitPrice, PriceSource: "Request"|"SupplierCost"|"ListPrice"}]`.
- `GET /api/purchase-requisitions`: `UnitPrice` của dòng là giá vốn ưu tiên (chưa có thì giá niêm yết).
- UI: **không** tự điền giá niêm yết vào ô đơn giá PO; điền `UnitCost` hoặc để trống; cảnh báo khi `PriceSource = "ListPrice"`.

## 9. Số liệu (K10, K11)

- `GET /api/dashboard/summary`: `Revenue`, `TodayRevenue`, `monthlyRevenue` = tiền hàng chưa VAT của đơn `Completed` trừ hàng trả đã nhận. `TotalOrders`, `TodayOrders` vẫn đếm đơn không hủy/từ chối. `InventoryValue` và giá trị theo nhóm tính theo giá vốn.
- `GET /api/dashboard/org`: `TotalSpend` cùng cách tính doanh thu.
- Nhận hàng trả: `RefundStatus` là `Pending` (dữ liệu cũ `Refunded` cũng trả `Pending`) vì chưa có ghi nhận thanh toán.
- UI: đổi phụ đề "đơn hợp lệ" thành "đơn hoàn tất, trừ hàng trả"; "Tổng chi tiêu" tương tự; "Hoàn tiền ghi nhận" thành "Số tiền cần hoàn". Ô tính tổng từ đơn `Accepted` ở `Dashboard` (dự phòng) nên bỏ.

## 10. Kiểm tra dữ liệu (K22, K25)

- Thân JSON phải là object, chỉ `Items` là danh sách; chuỗi quá dài, số quá lớn, ngày không tồn tại, số lẻ cho số lượng: **400** (trước là 500 hoặc bị cắt). UI: ô số lượng dùng `step=1`.
- Mật khẩu mới tối đa 72 byte (mọi nơi đặt mật khẩu). UI: bỏ giới hạn 128 nếu đang ghi.
- Thiếu bảng trong CSDL: 503.

## 11. Triển khai

1. Sao lưu DB, chạy `python db_v2/migrate.py` (trong `backend/`); xem trước bằng `--status`.
2. Seed demo đọc `ADMIN_PASSWORD`, `ADMIN2_PASSWORD`, `DEMO_PASSWORD`; tạo thêm `admin2`. DB đang chạy chỉ có một admin thì tạo admin thứ hai qua `POST /api/admin/users`, nếu không chứng từ admin đó tạo sẽ không ai duyệt được.
