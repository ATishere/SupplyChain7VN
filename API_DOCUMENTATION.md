# API_DOCUMENTATION — SupplyChain7VN B2B ERP

> Base URL: `http://127.0.0.1:5000/api` · Auth: JWT HS256 (`Authorization: Bearer <token>`)
> Nội dung: endpoint thực tế đang chạy, quyền truy cập, payload và mã lỗi.

---

## 1. Xác thực

| Method | Endpoint | Quyền | Mô tả |
|---|---|---|---|
| POST | `/auth/login` | public (5 req/phút) | Đăng nhập admin/tổ chức. Trả token + role + customer + organization |
| GET | `/auth/me` | mọi user có token | Hồ sơ hiện tại đọc từ DB (role, tổ chức, chức vụ) |
| POST | `/auth/customer-login` | public (5 req/phút) | Đăng nhập cổng khách lẻ bằng `customer_id` |
| POST | `/auth/logout` | mọi user | Thu hồi `jti` vào `token_blacklist` |

### POST `/auth/login`

```json
// Request
{ "username": "an.nguyen", "password": "<DEMO_PASSWORD>" }

// 200 Response
{
  "access_token": "<jwt>",
  "role": "org_manager",
  "customer_id": "C001",
  "organization_id": "ORG001",
  "full_name": "Nguyễn Văn An",
  "organization": { "OrganizationID": "ORG001", "OrganizationCode": "ABC", "OrganizationName": "Công ty TNHH ABC" }
}
```

JWT claims: `sub`, `role`, `customer_id`, `organization_id`, `full_name`, `jti`, `exp`.
Sai mật khẩu → `401`; tài khoản `Inactive` → `403`.

### GET `/auth/me`

Trả `UserID, Username, Role, CustomerID, OrganizationID, FullName, Position, Email, Status, CreatedAt, OrganizationCode, OrganizationName, TaxCode, Representative, OrganizationStatus`.

---

## 2. Quy ước chung

- Mọi response là JSON. Lỗi có dạng `{ "error": "<thông điệp>", "code": <http_status> }`.
- Backend **không tin** `OrganizationID`, `CustomerID`, `Role` trong payload: luôn lấy từ JWT/DB.
- Payload có trường ngoài whitelist → `400` (`Phát hiện trường không được phép (Mass Assignment)`).
- Giới hạn tần suất: login 5/phút, ghi chứng từ 10–20/phút, đọc 30–60/phút. Vượt → `429`.
- Rate limit/throttle và CORS whitelist áp dụng cho `/api/*`.

### Bảng mã lỗi

| Code | Ý nghĩa |
|---|---|
| 400 | Dữ liệu không hợp lệ (thiếu trường, sai định dạng, trạng thái không hợp lệ) |
| 401 | Thiếu/sai/hết hạn token, sai mật khẩu |
| 403 | Sai vai trò, sai phạm vi tổ chức, không sở hữu tài nguyên |
| 404 | Không tìm thấy bản ghi (hoặc bản ghi ngoài phạm vi được xem) |
| 409 | Xung đột nghiệp vụ: trạng thái cuối, trùng lặp, vượt số lượng, hết tồn |
| 429 | Vượt giới hạn tần suất |
| 500 | Lỗi hệ thống/DB (không lộ chi tiết DB ra client) |

### Ma trận quyền

| Nhóm endpoint | admin | org_manager | org_staff | customer |
|---|---|---|---|---|
| `/organizations` (CRUD toàn hệ thống) | ✅ | ❌ 403 | ❌ 403 | ❌ 403 |
| `/organizations/me`, `/organizations/members` | ✅ | ✅ (sửa hồ sơ liên hệ, quản lý thành viên) | ✅ chỉ đọc | ❌ |
| `/suppliers`, `/products`, `/warehouses`, `/inventory` (đọc) | ✅ | ✅ | ✅ | ✅ |
| Ghi danh mục, điều chỉnh tồn, kiểm kê | ✅ | ❌ 403 | ❌ 403 | ❌ 403 |
| `/customer-purchase-requests` | xem/duyệt/convert tất cả | xem + hủy CPR tổ chức mình | xem + tạo CPR | xem CPR của chính mình |
| `/orders` | toàn quyền | xem/hủy SO của tổ chức | xem/hủy SO của tổ chức | xem/hủy đơn của mình |
| `/purchase-requisitions`, `/purchase-orders`, `/purchase-orders/*/receipts` | ✅ | ❌ 403 | ❌ 403 | ❌ 403 |
| `/returns` | duyệt + xác nhận nhập kho | tạo/xem | tạo/xem | tạo/xem đơn của mình |
| `/inventory/transactions`, `/dashboard/summary` | ✅ | ❌ | ❌ | ❌ |
| `/dashboard/org` | ❌ 403 | ✅ | ✅ | ❌ |

---

## 3. Organizations & members (B2B)

| Method | Endpoint | Quyền | Ghi chú |
|---|---|---|---|
| GET | `/organizations` | admin | Kèm `CustomerID`, `MemberCount`, `CPRCount` |
| POST | `/organizations` | admin | Tạo pháp nhân; có thể liên kết `CustomerID` |
| GET | `/organizations/me` | org_manager, org_staff | Hồ sơ tổ chức từ JWT |
| PUT | `/organizations/<oid>` | admin (mọi trường) / org_manager (chỉ `Address`, `Representative`, `RepresentativePhone`, `RepresentativeEmail`) | |
| GET | `/organizations/members` | org_manager, org_staff | Danh sách thành viên tổ chức mình |
| POST | `/organizations/members` | org_manager | Tạo tài khoản `org_staff` |
| PUT | `/organizations/members/<username>` | org_manager | Sửa hồ sơ, đổi mật khẩu, khóa tài khoản |

### POST `/organizations`

```json
{
  "OrganizationCode": "XYZ",
  "OrganizationName": "Công ty CP XYZ",
  "TaxCode": "0312345678",
  "OrganizationType": "OrganizationCustomer",
  "Address": "45 Nguyễn Huệ, Quận 1",
  "Representative": "Lê Minh",
  "RepresentativePhone": "0901234567",
  "RepresentativeEmail": "minh@xyz.vn",
  "CustomerID": "C006"
}
```

`201 { "message": "Đã tạo tổ chức", "OrganizationID": "ORG002" }` · trùng mã/MST/customer → `409`.

### POST `/organizations/members`

```json
{ "Username": "chi.le", "Password": "matkhau123", "FullName": "Lê Thị Chi", "Position": "Nhân viên mua hàng", "Email": "chi@abc.vn" }
```

`201` · username trùng → `409` · mật khẩu < 8 ký tự → `400` · org `Inactive` → `409`.

---

## 4. Customer Purchase Request (CPR) → Sales Order

| Method | Endpoint | Quyền |
|---|---|---|
| GET | `/customer-purchase-requests` | admin (tất cả), org_* (theo `organization_id` trong JWT), customer (theo `customer_id`) |
| POST | `/customer-purchase-requests` | org_manager, org_staff, customer |
| GET | `/customer-purchase-requests/<cprid>` | như trên, có kiểm tra phạm vi |
| PATCH | `/customer-purchase-requests/<cprid>/status` | admin duyệt/từ chối; org_manager/customer hủy |
| POST | `/customer-purchase-requests/<cprid>/convert` | admin |

### POST `/customer-purchase-requests`

```json
{
  "Items": [ { "ProductID": "P001", "Quantity": 2 }, { "ProductID": "P004", "Quantity": 5 } ],
  "Note": "Giao trong tháng 11"
}
```

- 1–50 dòng, `Quantity` nguyên > 0, không lặp `ProductID`.
- `OrganizationID`/`CustomerID` **không nhận từ payload** — suy ra từ JWT.
- `UnitPrice` chụp theo giá bán hiện tại; `TotalEstimated` do server tính.
- `201 { "CPRID": "CPR004", "TotalEstimated": 32500000.0, "ItemCount": 2 }`.

### PATCH `/customer-purchase-requests/<cprid>/status`

`{ "Status": "Approved" }` hoặc `{ "Status": "Rejected", "RejectReason": "..." }` hoặc `{ "Status": "Cancelled" }`.

Quy tắc: chỉ duyệt được `Submitted`; từ chối bắt buộc có lý do; hủy chỉ với `Draft`/`Submitted`;
trạng thái cuối (`Converted`,`Rejected`,`Cancelled`) → `409`. Gọi lại cùng trạng thái → `200` (idempotent).

### POST `/customer-purchase-requests/<cprid>/convert`

- Chỉ CPR `Approved`; mỗi dòng hàng sinh một `orders` (`Status=Pending`, `SourceCPRID=cprid`, `OrganizationID` của CPR).
- CPR chuyển `Converted`, ghi `ConvertedAt`.
- `201 { "OrderIDs": ["ORD021","ORD022"] }` · gọi lặp → `409` (không tạo SO trùng).

---

## 5. Procurement: PR → PO → GRN

| Method | Endpoint | Quyền |
|---|---|---|
| GET | `/purchase-requisitions` | admin |
| POST | `/purchase-requisitions` | admin |
| PATCH | `/purchase-requisitions/<prid>/status` | admin |
| GET | `/purchase-orders` | admin |
| POST | `/purchase-orders` | admin |
| PATCH | `/purchase-orders/<poid>/status` | admin (`Sent`, `Completed`, `Cancelled`) |
| GET | `/purchase-orders/<poid>/receipts` | admin |
| POST | `/purchase-orders/<poid>/receipts` | admin (tạo GRN, **cộng kho**) |
| PATCH | `/purchase-orders/<poid>/receive` | admin (legacy: nhận nốt phần còn lại) |

### POST `/purchase-requisitions`

```json
{ "Items": [ { "ProductID": "P002", "Quantity": 100 } ], "Reason": "Bổ sung tồn kho", "WarehouseID": "W001" }
```

`201 { "PRID": "PR004", "ItemCount": 1 }` · trạng thái khởi tạo `Pending_Approval`.

### POST `/purchase-orders`

```json
{
  "PRID": "PR004",
  "SupplierID": "S002",
  "WarehouseID": "W001",
  "OrderDate": "2026-11-16",
  "ExpectedDate": "2026-11-23",
  "TaxAmount": 0,
  "ShippingFee": 500000,
  "Notes": "Giao giờ hành chính",
  "Items": [ { "ProductID": "P002", "Quantity": 100, "UnitPrice": 250000 } ]
}
```

- Có `PRID`: lấy dòng hàng từ PR đã `Approved`, PR chuyển `Converted`; PR đã có PO → `409`.
- Không có `PRID`: bắt buộc `Items`.
- `TotalAmount` do server tính (`Σ Quantity × UnitPrice`), không tin client.
- **Không cộng kho.** `201 { "POID": "PO004", "TotalAmount": ..., "GrandTotal": ... }`.

### POST `/purchase-orders/<poid>/receipts` (GRN)

```json
{
  "WarehouseID": "W001",
  "Notes": "Nhận đợt 1",
  "Items": [ { "ProductID": "P002", "QuantityReceived": 40 } ]
}
```

- Không truyền `Items` → nhận toàn bộ phần còn lại.
- Cộng kho **theo số thực nhận**, cập nhật `ReceivedQuantity`, ghi `inventory_transactions` (`GoodsReceipt`) và `inventory_adjustments`.
- PO `Ordered/Sent/Partially_Received` → `Partially_Received` hoặc `Received` (khi đủ) + `CompletedAt`.
- Nhận vượt `Quantity - ReceivedQuantity` → `409`; PO đã nhận đủ → `409`; PO `Cancelled`/`Draft` → `409`.
- `201 { "GRNID": "GRN003", "Status": "Partially_Received", "Items": [...] }`.

---

## 6. Sales Orders (`/orders`)

| Method | Endpoint | Quyền |
|---|---|---|
| GET | `/orders` | admin (tất cả), org_* (đơn của tổ chức), customer (đơn của mình) |
| POST | `/orders` | admin |
| PUT | `/orders/<oid>` | admin |
| DELETE | `/orders/<oid>` | admin |
| PATCH | `/orders/<oid>/status` | admin (mọi trạng thái); org_*/customer chỉ `Cancelled` trên đơn của mình |

`PATCH` body: `{ "Status": "Accepted" }`; hợp lệ: `Pending`, `Accepted`, `Processing`, `Completed`, `Rejected`, `Cancelled`.

- Chuyển sang `Accepted` → trừ kho + ghi ledger `SalesIssue`; vượt `QuantityAvailable` → `409`.
- Gọi lại đúng trạng thái hiện tại → `200` idempotent, không trừ kho lần hai.
- SO `Completed` chỉ đặt được khi đơn đã `Accepted`.

---

## 7. Returns

| Method | Endpoint | Quyền |
|---|---|---|
| GET | `/returns` | admin (tất cả), org_* (tổ chức), customer (của mình) |
| POST | `/returns` | admin, org_*, customer (đơn của mình) |
| PATCH | `/returns/<rid>/status` | admin (`Approved`/`Rejected`) |
| POST | `/returns/<rid>/receive` | admin — **cộng kho tại đây** |

```json
// POST /returns
{ "OriginalOrderID": "ORD003", "Quantity": 2, "Reason": "Hàng lỗi" }
```

- Chặn `Quantity` vượt số lượng đơn gốc và vượt tổng đã yêu cầu/đã duyệt → `400`/`409`.
- `RefundAmount = (Bill đơn gốc / Quantity đơn gốc) × Quantity trả`.
- Duyệt (`Approved`) **chỉ ghi nhận hoàn tiền**, chưa cộng kho.
- `POST .../receive` body `{ "WarehouseID": "W001" }` (bỏ trống → suy ra kho của lần xuất bán gần nhất):
  cộng kho + ledger `CustomerReturn`, `Status=Received`, `RefundStatus=Completed`.
- Gọi lại `receive` khi đã `Received` → `200` với thông báo "đã nhập kho trước đó", **không cộng kho lần hai**.

---

## 8. Inventory

| Method | Endpoint | Quyền |
|---|---|---|
| GET | `/inventory` | đăng nhập |
| POST / PUT / DELETE | `/inventory`, `/inventory/<iid>` | admin |
| POST | `/inventory/adjust` | admin |
| GET | `/inventory/transactions` | admin |

### POST `/inventory/adjust`

```json
{ "InventoryID": "I001", "NewQuantity": 120, "Reason": "Kiểm kê" }
```

`Reason ∈ {Kiểm kê, Hàng hỏng, Nhập thêm, Xuất kho}`. Khóa dòng tồn kho `FOR UPDATE`, ghi `inventory_adjustments` **và** `inventory_transactions` (`ManualAdjustment`).

### GET `/inventory/transactions`

Query: `product_id`, `warehouse_id`, `transaction_type`, `reference_id`, `limit` (1–500, mặc định 100).
Trả `TransactionID, ProductID, ProductName, WarehouseID, WarehouseName, TransactionType, QuantityChange, QuantityBefore, QuantityAfter, ReferenceType, ReferenceID, Notes, PerformedBy, CreatedAt`.

---

## 9. Stocktaking

| Method | Endpoint | Quyền |
|---|---|---|
| GET | `/stocktake-sessions` | admin |
| POST | `/stocktake-sessions` | admin — body `{ "WarehouseID": "W001" }`, tự nạp toàn bộ sản phẩm có tồn tại kho |
| GET | `/stocktake-sessions/<sid>` | admin — kèm `Items` |
| PATCH | `/stocktake-sessions/<sid>/items` | admin — `{ "Items": [{ "ProductID": "P001", "ActualQuantity": 48 }] }` (chấp nhận cả object đơn) |
| PATCH | `/stocktake-sessions/<sid>/complete` | admin |

- `Difference = ActualQuantity - SystemQuantity`; chưa nhập thực tế ⇒ coi như không đổi.
- `complete` cập nhật tồn kho, ghi ledger `StocktakeAdjustment`, chuyển `Completed`.
- Phiên `Completed` không sửa được (`409`); lịch sử kiểm kê cũ không bị ghi đè.

---

## 10. Dashboard

### GET `/dashboard/summary` (admin)

Query: `low_stock` (ngưỡng, mặc định 50).

```json
{
  "totals": {
    "ProductCount": 6, "SupplierCount": 5, "WarehouseCount": 4, "CustomerCount": 6,
    "OrganizationCount": 1, "OrgUserCount": 2, "InventoryUnits": 812,
    "LowStockCount": 1, "InventoryValue": 1234567890.0,
    "Revenue": 987654321.0, "TotalOrders": 12, "TodayRevenue": 0, "TodayOrders": 0,
    "PendingPR": 1, "PendingCPR": 1, "PendingReturns": 1, "OpenPOs": 2
  },
  "ordersByStatus": { "Pending": 3, "Accepted": 9 },
  "purchaseOrdersByStatus": { "Ordered": 1, "Partially_Received": 1, "Received": 1 },
  "purchaseRequisitionsByStatus": { "Approved": 1, "Pending_Approval": 1, "Converted": 1 },
  "customerRequestsByStatus": { "Submitted": 1, "Approved": 1, "Converted": 1 },
  "returnsByStatus": { "Pending": 1, "Received": 1 },
  "monthlyRevenue": [ { "Month": "2026-07", "Revenue": 0 } ],
  "inventoryByCategory": [ { "Category": "Nguyên liệu", "Units": 300, "Value": 75000000 } ],
  "goodsFlow": [ { "Month": "2026-11", "Inbound": 120, "Outbound": 40 } ],
  "topSuppliers": [ { "SupplierID": "S002", "SupplierName": "...", "PurchaseValue": 59000000, "OrderCount": 1 } ],
  "lowStockItems": [],
  "recentTransactions": [],
  "lowStockThreshold": 50
}
```

Mọi số liệu tính trực tiếp từ DB (không hardcode); `inventoryByCategory` tổng hợp theo Category, không lặp tên sản phẩm.

### GET `/dashboard/org` (org_manager, org_staff)

```json
{
  "organization": { "OrganizationID": "ORG001", "OrganizationName": "Công ty TNHH ABC", "TaxCode": "0301234567", "CustomerID": "C001" },
  "totals": { "MemberCount": 2, "PendingRequests": 1, "ApprovedRequests": 1, "TotalOrders": 5, "TotalSpend": 16100000.0, "ActiveOrders": 3, "PendingReturns": 1 },
  "requestsByStatus": {}, "ordersByStatus": {}, "returnsByStatus": {},
  "recentRequests": [], "recentOrders": [], "recentReturns": []
}
```

Chỉ dữ liệu của tổ chức trong JWT.

---

## 11. Legacy (giữ nguyên, không phá vỡ)

| Nhóm | Endpoints |
|---|---|
| Suppliers | `GET/POST /suppliers`, `PUT/DELETE /suppliers/<sid>` (kèm `Rating`, `OnTimeRate`) |
| Products | `GET/POST /products`, `PUT/DELETE /products/<pid>` |
| Warehouses | `GET/POST /warehouses`, `PUT/DELETE /warehouses/<wid>` |
| Customers | `GET/POST /customers`, `PUT/DELETE /customers/<cid>` |
| Inventory | `GET/POST /inventory`, `PUT/DELETE /inventory/<iid>` |
| Purchase orders (legacy receive) | `PATCH /purchase-orders/<poid>/receive` |

Các endpoint này giữ nguyên shape request/response cũ; chỉ bổ sung kiểm tra quyền và ghi ledger ở các thao tác biến động kho.

---

## 12. Ví dụ gọi API

```bash
# Đăng nhập
curl -X POST http://127.0.0.1:5000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"an.nguyen","password":"<DEMO_PASSWORD>"}'

# Tạo CPR
curl -X POST http://127.0.0.1:5000/api/customer-purchase-requests \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"Items":[{"ProductID":"P001","Quantity":2}],"Note":"Bổ sung"}'

# Tạo GRN nhận một phần
curl -X POST http://127.0.0.1:5000/api/purchase-orders/PO004/receipts \
  -H "Authorization: Bearer $ADMIN_TOKEN" -H "Content-Type: application/json" \
  -d '{"WarehouseID":"W001","Items":[{"ProductID":"P002","QuantityReceived":40}]}'
```
