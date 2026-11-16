# DATABASE_SCHEMA — SupplyChain7VN B2B ERP

> Engine: MySQL 8 / MariaDB 10.4 · DB name: `chainsync` · Cập nhật: 2026-11-16
> Tài liệu mô tả schema **thực tế đang chạy** (kiểm tra bằng `information_schema`),
> không phải schema mong muốn.

---

## 1. ERD tổng quan

```
                          ┌──────────────────┐
                          │  organizations   │
                          │ OrganizationID PK│
                          └────┬─────────┬───┘
                       1       │         │       1
               ┌───────────────┘         └───────────────┐
               │ 1..n                                     │ 1..1
        ┌──────▼──────┐                            ┌──────▼────────┐
        │    user     │                            │   customer    │
        │  UserID PK  │                            │ CustomerID PK │
        └─────────────┘                            └──────┬────────┘
                                                          │ 1..n
   ┌──────────┐ 1..n ┌─────────┐ 1..n ┌───────────┐        │
   │ supplier │──────│ product │──────│ inventory │        │
   └────┬─────┘      └────┬────┘      └─────┬─────┘        │
        │ 1..n            │                 │ 1..n         │
        │            ┌────▼─────────┐  ┌────▼─────────────▼──┐
        │            │ purchase_    │  │ inventory_           │
        │            │ order_items  │  │ transactions (ledger)│
        │            └──────────────┘  └──────────────────────┘
        │
   ┌────▼──────────────┐ 1..n ┌────────────────────┐
   │ purchase_orders   │──────│ goods_receipt_notes │
   │ POID PK           │      │ GRNID PK            │
   └────┬──────────────┘      └────────┬────────────┘
        │ 0..n                         │ 1..n
        │                    ┌─────────▼──────────┐
        │                    │ goods_receipt_items│
        │                    └────────────────────┘
   ┌────▼──────────────────┐ 1..n ┌───────────────────────────┐
   │ purchase_requisitions │──────│ purchase_requisition_items│
   │ PRID PK               │      │ (PRID, LineNo) PK         │
   └───────────────────────┘      └───────────────────────────┘

   ┌─────────────────────────────┐ 1..n ┌──────────────────────────────────┐
   │ customer_purchase_requests  │──────│ customer_purchase_request_items  │
   │ CPRID PK                    │      │ (CPRID, LineNo) PK               │
   └──────────┬──────────────────┘      └──────────────────────────────────┘
              │ 1..n (SourceCPRID)
        ┌─────▼──────┐ 1..n ┌───────────────┐
        │   orders   │──────│ return_orders │
        │ OrderID PK │      │ ReturnID PK   │
        └────────────┘      └───────────────┘

   stocktake_sessions 1..n stocktake_items
   entity_id_sequence (cấp mã chứng từ) · order_id_sequence (cấp mã OrderID)
   token_blacklist (thu hồi JWT) · inventory_adjustments (lịch sử điều chỉnh)
```

Luồng nghiệp vụ:

```
Supplier → purchase_requisitions → purchase_orders → goods_receipt_notes → inventory
customer_purchase_requests → orders (Sales Order) → inventory (Sales Issue)
orders → return_orders → inventory (Customer Return)
stocktake_sessions → inventory (Stocktake Adjustment)
mọi biến động inventory → inventory_transactions
```

---

## 2. Bảng theo nhóm nghiệp vụ

### 2.1 Tổ chức & người dùng

#### `organizations` — pháp nhân kinh doanh
| Cột | Kiểu | Ghi chú |
|---|---|---|
| OrganizationID | varchar(10) | **PK** |
| OrganizationCode | varchar(20) | **UNIQUE**, NOT NULL |
| OrganizationName | varchar(150) | NOT NULL |
| TaxCode | varchar(20) | **UNIQUE**, nullable |
| OrganizationType | varchar(30) | `OrganizationCustomer` \| `Supplier` \| `Central` |
| Address | varchar(255) | |
| Representative / RepresentativePhone / RepresentativeEmail | varchar | người đại diện pháp lý |
| Status | varchar(20) | `Active` \| `Inactive` |
| CreatedAt / UpdatedAt | timestamp | `UpdatedAt` auto-update |

#### `customer` — hồ sơ khách hàng / quan hệ thương mại
| Cột | Kiểu | Ghi chú |
|---|---|---|
| CustomerID | varchar(10) | **PK** |
| CustomerName | varchar(100) | NOT NULL |
| ContactNumber / Address / TaxCode / Email | varchar | |
| CustomerType | varchar(20) | `Individual` \| `Business` |
| OrganizationID | varchar(10) | **UNIQUE**, nullable · **FK → organizations** |

`UNIQUE(OrganizationID)` bảo đảm một tổ chức chỉ có một hồ sơ khách hàng; khách cá nhân để `NULL`.

#### `user` — tài khoản đăng nhập
| Cột | Kiểu | Ghi chú |
|---|---|---|
| UserID | int | **PK**, auto_increment |
| Username | varchar(50) | **UNIQUE** |
| PasswordHash | varchar(100) | bcrypt cost 12 |
| Role | varchar(20) | `admin` \| `org_manager` \| `org_staff` \| `customer` |
| CustomerID | varchar(10) | nullable, dùng cho portal khách lẻ |
| OrganizationID | varchar(10) | nullable (không FK, kiểm tra ở tầng ứng dụng) |
| FullName / Position / Email | varchar | hồ sơ nhân sự |
| Status | varchar(20) | `Active` \| `Inactive` |
| CreatedAt | timestamp | |

### 2.2 Danh mục & kho

#### `supplier`
`SupplierID` (PK), `SupplierName`, `ContactNumber`, `Location`, `TaxCode`, `Email` (UNIQUE), `Rating` 1–5, `OnTimeRate` 0–100.

#### `product`
`ProductID` (PK, đồng thời là mã hàng/SKU), `ProductName`, `Category`, `UnitPrice`, `SupplierID` (**FK → supplier**), `Unit`, `Origin`.

#### `warehouse`
`WarehouseID` (PK), `WarehouseName`, `Location`, `Capacity`, `ProvinceCode`.

#### `inventory` — tồn kho theo (sản phẩm, kho)
`InventoryID` (PK), `ProductID` (**FK → product**), `WarehouseID` (**FK → warehouse**), `QuantityAvailable`.
Không có cột tồn "giữ chỗ" (reservation) — xem mục 5.

#### `inventory_adjustments` — lịch sử điều chỉnh nhanh
`AdjustmentID` (PK), `InventoryID` (**FK → inventory**), `OldQuantity`, `NewQuantity`, `Reason`, `CreatedAt`.

#### `inventory_transactions` — **sổ cái biến động kho (ledger)**
| Cột | Kiểu | Ghi chú |
|---|---|---|
| TransactionID | varchar(10) | **PK** |
| InventoryID | varchar(10) | **FK → inventory** |
| ProductID | varchar(10) | **FK → product** |
| WarehouseID | varchar(10) | **FK → warehouse** |
| TransactionType | varchar(30) | `GoodsReceipt`, `SalesIssue`, `CustomerReturn`, `ManualAdjustment`, `StocktakeAdjustment`, `OpeningBalance` |
| QuantityChange | int | âm = xuất, dương = nhập |
| QuantityBefore / QuantityAfter | int | ảnh chụp tồn trước/sau |
| ReferenceType / ReferenceID | varchar | nguồn giao dịch (PO, GRN, Order, Return, Stocktake) |
| Notes / PerformedBy / CreatedAt | | audit trail |

### 2.3 Mua hàng (Procurement)

#### `purchase_requisitions` — PR (header, giữ cột legacy)
`PRID` (PK), `ProductID`/`Quantity` (legacy, nullable — dòng hàng thật nằm ở bảng items), `RequestedBy`, `Status` (`Draft`/`Pending_Approval`/`Approved`/`Rejected`/`Converted`/`Cancelled`), `Reason`, `WarehouseID`, `OrganizationID`, `CreatedByUserID`, `ApprovedBy`, `ApprovedAt`, `CreatedAt`.

#### `purchase_requisition_items`
`(PRID, LineNo)` **PK**, `ProductID` (**FK → product**), `Quantity`.

#### `purchase_orders` — PO (đơn đặt hàng nhà cung cấp)
`POID` (PK), `PRID` (nullable, tham chiếu PR nguồn), `SupplierID` (**FK → supplier** trên DB production; kiểm tra ở app nếu index-only), `ProductID`/`Quantity`/`UnitPrice` (legacy nullable), `TotalAmount`, `Status` (`Ordered`/`Sent`/`Partially_Received`/`Received`/`Completed`/`Cancelled`), `OrderDate`, `ExpectedDate`, `WarehouseID`, `TaxAmount`, `ShippingFee`, `Notes`, `SentAt`, `CompletedAt`, `CreatedByUserID`.

#### `purchase_order_items`
`(POID, LineNo)` **PK**, `ProductID`, `Quantity` (đặt), `UnitPrice`, `LineTotal`, `ReceivedQuantity` (lũy kế đã nhận).

#### `goods_receipt_notes` — GRN (phiếu nhận hàng)
`GRNID` (PK), `POID` (**FK → purchase_orders**), `WarehouseID` (**FK → warehouse**), `ReceivedBy`, `ReceivedAt`, `Notes`, `Status` (`Posted`).

#### `goods_receipt_items`
`(GRNID, LineNo)` **PK**, `ProductID` (**FK → product**), `QuantityReceived`.

### 2.4 Bán hàng (Sales)

#### `customer_purchase_requests` — CPR (yêu cầu mua của khách hàng doanh nghiệp)
| Cột | Ghi chú |
|---|---|
| CPRID | **PK** |
| OrganizationID | **FK → organizations**, NOT NULL — luôn lấy từ JWT, không từ body |
| CustomerID | **FK → customer** |
| RequestedByUserID | **FK → user** |
| RequestedByName | snapshot tên người tạo |
| Status | `Draft` → `Submitted` → `Approved` / `Rejected` → `Converted`; `Cancelled` |
| Note / RejectReason | |
| TotalEstimated | tổng giá trị dự kiến (giá bán × số lượng) |
| ApprovedByName / ApprovedAt / ConvertedAt | audit |
| CreatedAt / UpdatedAt | |

#### `customer_purchase_request_items`
`(CPRID, LineNo)` **PK**, `ProductID` (**FK → product**), `Quantity`, `UnitPrice` (giá tại thời điểm gửi).

#### `orders` — Sales Order (một dòng hàng/đơn, tương thích dữ liệu cũ)
`OrderID` (PK), `OrderDate`, `Bill`, `CustomerID` (**FK → customer**), `Status` (`Pending`/`Accepted`/`Processing`/`Completed`/`Rejected`/`Cancelled`), `ProductID` (**FK → product**), `Quantity`, `InvoiceNumber`, `VatRate`, `VatAmount`, `PaymentMethod`, `OrganizationID` (**FK → organizations**), `SourceCPRID` (**FK → customer_purchase_requests**), `WarehouseID`, `CreatedByUserID`.

`SourceCPRID` + kiểm tra trạng thái CPR ngăn tạo SO trùng khi gọi convert lặp.

#### `return_orders` — Return Request
`ReturnID` (PK), `OriginalOrderID` (đơn gốc), `ProductID`, `Quantity`, `Reason`, `Status` (`Pending` → `Approved` → `Received`; `Rejected`), `RefundAmount`, `ReviewedBy/ReviewedAt`, `ReceivedBy/ReceivedAt`, `RefundStatus` (`None`/`Completed`), `CreatedAt`.

### 2.5 Kiểm kê (Stocktaking)

#### `stocktake_sessions`
`SessionID` (PK), `WarehouseID` (**FK → warehouse**), `CreatedBy`, `Status` (`Draft`/`In_Progress`/`Completed`), `CreatedAt`, `CompletedBy`, `CompletedAt`.

#### `stocktake_items`
`(SessionID, ProductID)` **PK**, `SystemQuantity`, `ActualQuantity`, `Difference`.
Phiên `Completed` không sửa được; mỗi lần hoàn tất ghi `stocktake_items` (không ghi đè) + `inventory_transactions` loại `StocktakeAdjustment`.

### 2.6 Hạ tầng

- `entity_id_sequence(entity PK, next_value)` — cấp mã PR/PO/GRN/CPR/INV/TXN/ADJ/ST bằng `UPDATE ... LAST_INSERT_ID()` (row-lock, an toàn đồng thời).
- `order_id_sequence(id PK, next_value)` — cấp `ORDxxx` cho Sales Order.
- `token_blacklist(jti PK, RevokedAt)` — thu hồi JWT khi logout.

---

## 3. Khóa ngoại đang được DB thực thi

```
customer.OrganizationID                    → organizations.OrganizationID
customer_purchase_requests.OrganizationID  → organizations.OrganizationID
customer_purchase_requests.CustomerID      → customer.CustomerID
customer_purchase_requests.RequestedByUserID → user.UserID
customer_purchase_request_items.CPRID      → customer_purchase_requests.CPRID
customer_purchase_request_items.ProductID  → product.ProductID
product.SupplierID                         → supplier.SupplierID
inventory.ProductID                        → product.ProductID
inventory.WarehouseID                      → warehouse.WarehouseID
inventory_adjustments.InventoryID          → inventory.InventoryID
inventory_transactions.InventoryID         → inventory.InventoryID
inventory_transactions.ProductID           → product.ProductID
inventory_transactions.WarehouseID         → warehouse.WarehouseID
orders.CustomerID                          → customer.CustomerID
orders.ProductID                           → product.ProductID
orders.OrganizationID                      → organizations.OrganizationID
orders.SourceCPRID                         → customer_purchase_requests.CPRID
goods_receipt_notes.POID                   → purchase_orders.POID
goods_receipt_notes.WarehouseID            → warehouse.WarehouseID
goods_receipt_items.GRNID                  → goods_receipt_notes.GRNID
goods_receipt_items.ProductID              → product.ProductID
```

Các quan hệ còn lại (`purchase_orders.PRID/SupplierID`, `purchase_requisition_items.*`,
`purchase_order_items.*`, `return_orders.OriginalOrderID/ProductID`, `stocktake_*`,
`user.OrganizationID`) được bảo đảm bằng **index + kiểm tra tồn tại trong transaction**
ở backend. Kiểm tra dữ liệu ngày 2026-11-16: **0 bản ghi mồ côi** trên toàn bộ các quan hệ này.

---

## 4. Quy tắc bất biến của dữ liệu

1. **PO không cộng kho.** Chỉ `goods_receipt_notes` (GRN) mới ghi nhập kho, theo `QuantityReceived` thực nhận.
2. `purchase_order_items.ReceivedQuantity` là lũy kế; nhận vượt `Quantity - ReceivedQuantity` bị từ chối (409).
3. Gọi lại API nhận hàng khi PO đã `Received` trả về lỗi nghiệp vụ, không cộng kho lần hai.
4. Sales Order chỉ trừ kho khi chuyển sang `Accepted`; bán vượt `QuantityAvailable` bị từ chối.
5. Return chỉ cộng kho ở bước `Received` (admin xác nhận hàng về), không cộng khi duyệt.
6. Mọi thay đổi `inventory.QuantityAvailable` đều phát sinh một dòng `inventory_transactions`.
7. Chứng từ ở trạng thái cuối (`Converted`, `Received`, `Completed`, `Cancelled`) không sửa/xóa qua API.
8. `OrganizationID` của mọi bản ghi do người dùng tổ chức tạo luôn lấy từ JWT (`organization_id`), không nhận từ payload.

---

## 5. Giới hạn đã biết của schema

- `orders` vẫn là mô hình **một dòng hàng/đơn** (giữ tương thích dữ liệu cũ); CPR → SO sinh nhiều `orders` cho nhiều dòng hàng.
- Chưa có cột `ReservedQuantity` (giữ chỗ) — `QuantityAvailable` là tồn khả dụng duy nhất.
- `product` chưa có cột SKU/MOQ/quy cách đóng gói riêng; `ProductID` đóng vai trò mã hàng.
- `inventory` chưa có unique index `(ProductID, WarehouseID)` ở mức DB; backend khóa bằng `SELECT ... FOR UPDATE` + `lock_or_create_inventory`.
- Các bảng chứng từ mua hàng chưa có FK constraint vật lý (xem mục 3).
