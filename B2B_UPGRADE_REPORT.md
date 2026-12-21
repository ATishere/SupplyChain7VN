# B2B_UPGRADE_REPORT — SupplyChain7VN

> Ngày: 2026-11-16 · Phạm vi: nâng cấp E-commerce → B2B ERP (Organization, RBAC, CPR→SO, PR→PO→GRN, ledger, return, stocktake)
> Tài liệu liên quan: `B2B_UPGRADE_PLAN.md` · `DATABASE_SCHEMA.md` · `API_DOCUMENTATION.md`

---

## 1. Audit hệ thống trước khi nâng cấp

| Hạng mục | Hiện trạng |
|---|---|
| Backend | Flask monolith `backend/app.py`, blueprint-less, `flask_jwt_extended`, `flask_cors`, `flask_limiter` |
| Frontend | React 19 (CRA), toàn bộ UI trong `frontend/src/App.js`, không router, Recharts + react-csv |
| Database | MySQL 8 / MariaDB 10.4, database `chainsync`, `schema.sql` + `migration_v3.sql` |
| Truy cập DB | `mysql-connector-python` thuần (không ORM), transaction thủ công |
| Auth | JWT HS256, blacklist `jti` trong `token_blacklist`, bcrypt cost 12, rate limit, CORS whitelist |
| Nghiệp vụ có sẵn | supplier, product, warehouse, inventory, customer, orders, purchase_requisitions (single-line), purchase_orders (single-line), return_orders, stocktake, điều chỉnh tồn |
| Export | CSV qua `react-csv` (UTF-8 BOM) ở trang Đơn hàng |
| Hạn chế chính | Không có Organization; JWT chỉ có `role` + `customer_id`; PR/PO/SO một dòng hàng; không có GRN; duyệt PO cộng kho toàn bộ một lần; duyệt Return cộng kho ngay; không có ledger; dashboard chưa có KPI B2B |

Kết luận audit: có thể **nâng cấp tăng dần** (additive migration) mà không cần viết lại hệ thống.

---

## 2. Kiến trúc mục tiêu đã triển khai

```
Supplier ─► PR (nhiều dòng) ─► PO (nhiều dòng) ─► GRN (nhận từng phần) ─► inventory
Organization Customer ─► CPR (nhiều dòng) ─► SO (orders) ─► inventory
SO ─► Return Request ─► (duyệt) ─► (nhận hàng trả) ─► inventory
Stocktake ─► (xác nhận) ─► inventory
mọi biến động inventory ─► inventory_transactions (ledger)
```

Tách biệt rõ: `Organization` (pháp nhân) ≠ `User` (tài khoản) ≠ `Customer` (hồ sơ thương mại) ≠ `Supplier` ≠ `Product` ≠ `Warehouse`; `PR` ≠ `PO` ≠ `GRN` ≠ `CPR` ≠ `SO` ≠ `Return Request`.

---

## 3. File đã tạo / đã sửa

### Tạo mới
| File | Nội dung |
|---|---|
| `B2B_UPGRADE_PLAN.md` | Kiến trúc, migration plan, API/UI plan, rủi ro, rollback, lộ trình |
| `backend/migration_b2b_v1.sql` | Migration additive, idempotent (655 dòng) |
| `backend/migration_b2b_v1_rollback.sql` | Rollback có kiểm soát (294 dòng) |
| `backend/seed_b2b_demo.py` | Seed demo idempotent cho Organization/CPR/PR/PO/GRN/Return/Stocktake/ledger |
| `backend/smoke_test_b2b.py` | Bộ test API end-to-end (55 assert) có cleanup và khôi phục tồn kho |
| `DATABASE_SCHEMA.md`, `API_DOCUMENTATION.md`, `B2B_UPGRADE_REPORT.md` | Tài liệu bàn giao |

### Sửa
| File | Thay đổi chính |
|---|---|
| `backend/app.py` | Thêm 22 endpoint B2B; RBAC `admin_required`/`role_required`; Organization scope lấy từ JWT; CPR→SO; PR/PO multiline; GRN nhận từng phần; `inventory_transactions`; Return 2 bước; stocktake ghi ledger; dashboard ERP; dashboard tổ chức |
| `backend/schema.sql` | Đồng bộ schema mới cho cài đặt từ đầu |
| `frontend/src/App.js` | 3 portal (Admin / B2B / khách lẻ), 8 module mới, header ngữ cảnh doanh nghiệp, chart ERP, status badge dùng chung |

Không có file nghiệp vụ nào bị xóa. Không commit secret (`.env` nằm trong `.gitignore`).

---

## 4. Database & migration

### Đã chạy trên database `chainsync`
```bash
mysql -u root -p chainsync < backend/migration_b2b_v1.sql   # đã áp dụng
python backend/seed_b2b_demo.py                              # đã áp dụng (chạy lại an toàn)
```

### Bảng mới
`organizations`, `customer_purchase_requests`, `customer_purchase_request_items`,
`purchase_requisition_items`, `purchase_order_items`, `goods_receipt_notes`,
`goods_receipt_items`, `inventory_transactions`.

### Cột mới (additive, không drop)
- `user`: `OrganizationID`, `FullName`, `Position`, `Email`, `Status`, `CreatedAt`
- `customer`: `OrganizationID` (UNIQUE), `Email`
- `purchase_requisitions`: `Reason`, `WarehouseID`, `OrganizationID`, `CreatedByUserID`, `ApprovedBy`, `ApprovedAt`; `ProductID`/`Quantity` nới nullable
- `purchase_orders`: `ExpectedDate`, `WarehouseID`, `TaxAmount`, `ShippingFee`, `Notes`, `SentAt`, `CompletedAt`, `CreatedByUserID`
- `orders`: `OrganizationID`, `SourceCPRID`, `WarehouseID`, `CreatedByUserID`
- `return_orders`: `ReviewedBy/At`, `ReceivedBy/At`, `RefundStatus`
- `stocktake_sessions`: `CompletedBy`, `CompletedAt`

### An toàn dữ liệu
- Không `DROP TABLE`, không `TRUNCATE`, không reset database.
- Migration idempotent: kiểm tra `information_schema` trước khi thêm cột/constraint/index; chạy lại không lỗi.
- Dữ liệu cũ được mapping: `orders` của `C001` được gắn `OrganizationID='ORG001'` **chỉ khi** customer đã liên kết tổ chức; khách cá nhân giữ `NULL` và tiếp tục dùng cổng khách lẻ.
- Rollback: `migration_b2b_v1_rollback.sql` chỉ drop các bảng/cột mới và khôi phục check constraint cũ.

Chi tiết bảng/cột/FK: xem `DATABASE_SCHEMA.md`.

---

## 5. API: cũ và mới

### Giữ nguyên (backward compatible)
`/auth/login`, `/auth/logout`, `/suppliers*`, `/products*`, `/warehouses*`, `/inventory*`,
`/customers*`, `/orders*`, `/returns*`, `/stocktake-sessions*`, `/purchase-requisitions*`,
`/purchase-orders*` — cùng path, cùng shape request/response; chỉ bổ sung kiểm tra quyền
và ghi ledger ở thao tác biến động kho.

### Bổ sung
| Nhóm | Endpoint |
|---|---|
| Auth | `GET /auth/me` (role + organization + profile từ DB) |
| Organization | `GET/POST /organizations`, `GET /organizations/me`, `PUT /organizations/<id>`, `GET/POST /organizations/members`, `PUT /organizations/members/<username>` |
| CPR | `GET/POST /customer-purchase-requests`, `GET /customer-purchase-requests/<id>`, `PATCH .../<id>/status`, `POST .../<id>/convert` |
| PR | `POST /purchase-requisitions` nhận `Items[]` (multiline) |
| PO | `POST /purchase-orders` nhận `Items[]`, `PRID`, `ExpectedDate`, `TaxAmount`, `ShippingFee`; `PATCH /purchase-orders/<id>/status` |
| GRN | `GET/POST /purchase-orders/<id>/receipts` |
| Return | `POST /returns/<id>/receive` (nhập kho hàng trả) |
| Ledger | `GET /inventory/transactions` (filter + limit) |
| Dashboard | `GET /dashboard/summary` (ERP), `GET /dashboard/org` (B2B) |

Chi tiết payload/mã lỗi: xem `API_DOCUMENTATION.md`.

---

## 6. RBAC đã triển khai (backend-enforced)

- `admin_required()` cho toàn bộ API danh mục ghi, kho, mua hàng, ledger, dashboard ERP.
- `role_required(*roles)` cho API tổ chức, CPR, dashboard tổ chức.
- `OrganizationID` **luôn** lấy từ JWT (`claims['organization_id']`), không nhận từ body; `customer_id` tương tự.
- Mọi truy vấn CPR/Return/Order của org/customer đều có điều kiện phạm vi; truy cập chéo trả `404`/`403`.
- Whitelist trường (chống mass assignment) ở mọi endpoint ghi; org_manager chỉ sửa được 4 trường liên hệ của hồ sơ.
- Kiểm thử: xem mục 9 (`55/55 PASS`).

---

## 7. Module nghiệp vụ

### 7.1 Procurement PR → PO → GRN
- PR multiline (`Pending_Approval` → `Approved`/`Rejected`), bắt buộc `Reason`, `WarehouseID`.
- Tạo PO từ PR đã duyệt (hoặc tạo trực tiếp); chặn PR đã có PO (`409`); `TotalAmount` server tính.
- **PO không cộng kho.**
- GRN nhận từng phần: cộng kho theo `QuantityReceived`, tăng `ReceivedQuantity`, `Partially_Received` → `Received`; chặn nhận vượt (`409`) và chặn nhận lặp.
- Mỗi GRN sinh `inventory_transactions` loại `GoodsReceipt`.

### 7.2 Sales CPR → SO
- Org staff/manager tạo CPR nhiều dòng; giá chụp tại thời điểm gửi; `TotalEstimated` server tính.
- Admin duyệt/từ chối (bắt buộc lý do), convert → mỗi dòng thành một `orders` `Pending` gắn `SourceCPRID`.
- Convert lặp → `409`, không tạo SO trùng.
- Duyệt SO (`Accepted`) trừ kho + ledger `SalesIssue`; bán vượt tồn → `409`.
- Khi CPR thiếu hàng: admin tạo PR bổ sung trực tiếp từ màn hình chi tiết CPR.

### 7.3 Inventory ledger
- Mọi thay đổi `inventory.QuantityAvailable` ghi `inventory_transactions` (GoodsReceipt, SalesIssue, CustomerReturn, ManualAdjustment, StocktakeAdjustment, OpeningBalance) kèm tồn trước/sau, người thực hiện, nguồn giao dịch.
- `inventory_adjustments` giữ lại cho tương thích UI cũ và vẫn được ghi song song.

### 7.4 Return
- Customer/org tạo yêu cầu; chặn vượt số lượng đơn gốc và vượt tổng đã yêu cầu.
- Admin duyệt → chỉ ghi nhận `RefundAmount` (chưa cộng kho).
- Admin xác nhận nhận hàng → cộng kho + ledger `CustomerReturn` + `RefundStatus=Completed`; gọi lại idempotent, không cộng/hoàn hai lần.

### 7.5 Stocktake
- Tạo phiên theo kho (tự nạp sản phẩm có tồn), nhập số thực tế, hiển thị chênh lệch.
- Hoàn tất → cập nhật tồn + ledger `StocktakeAdjustment`; phiên `Completed` không sửa được; lịch sử kiểm kê không bị ghi đè.

---

## 8. UI/UX

### 8.1 Portal tách biệt
| Portal | Menu |
|---|---|
| Admin | Tổng quan · Nhà cung cấp · Sản phẩm · Kho hàng · Tồn kho · Nhập hàng · Mua hàng (PR/PO) · **Yêu cầu KH (CPR)** · **Tổ chức** · Khách hàng · Đơn hàng · Trả hàng · Kiểm kê · Sổ kho |
| B2B Organization | Tổng quan · **Hồ sơ doanh nghiệp** · **Danh mục sản phẩm** · **Yêu cầu mua hàng** · Đơn hàng doanh nghiệp · Yêu cầu trả hàng · **Quản lý thành viên** (chỉ org_manager) |
| Khách lẻ | Giữ nguyên cổng cũ |

### 8.2 Header ngữ cảnh doanh nghiệp (B2B)
Tên doanh nghiệp · MST · Mã khách hàng doanh nghiệp · Người dùng · Vai trò. Dữ liệu lấy từ `/organizations/me` và `/auth/login`, không suy đoán từ UI.

### 8.3 Module B2B mới
- **Danh mục sản phẩm**: mã hàng, tên, danh mục, ĐVT, nhà cung cấp, giá B2B, tồn khả dụng; nhập số lượng → danh sách yêu cầu, tổng giá trị dự kiến, ghi chú, gửi CPR. Không có nút "Mua ngay".
- **Yêu cầu mua hàng**: danh sách + chi tiết dòng hàng, trạng thái màu; org_manager hủy yêu cầu chờ duyệt.
- **Hồ sơ doanh nghiệp**: thông tin pháp lý + danh sách thành viên; org_manager sửa 4 trường liên hệ.
- **Quản lý thành viên**: thêm nhân viên, sửa hồ sơ, khóa tài khoản, đổi mật khẩu (chỉ org_manager).
- **Tổ chức (admin)** + **Yêu cầu KH (admin)**: danh sách pháp nhân, tạo/sửa, duyệt/từ chối CPR, convert sang SO, tạo PR bổ sung.

### 8.4 Dashboard ERP
KPI thật từ API: doanh thu, giá trị tồn kho, PO đang mở, PR chờ duyệt, CPR chờ xử lý, số tổ chức, số nhà cung cấp, tồn thấp.
Biểu đồ: giá trị tồn kho **theo danh mục** (tổng hợp, không lặp tên sản phẩm), nhập/xuất kho theo tháng, doanh thu theo tháng, mức tồn kho, sử dụng kho, top nhà cung cấp theo giá trị mua.

### 8.5 Design system
Giữ Be Vietnam Pro + đỏ `#DA251D` / vàng `#FFCD00`. `StatusBadge` dùng chung một token màu: Pending (vàng), Processing (xanh dương), Completed (xanh lá), Rejected (đỏ), Cancelled (xám). Bảng dữ liệu có `white-space: nowrap` ở cột mã/giá, scroll ngang, skeleton loading, empty state, modal xác nhận thao tác quan trọng.

---

## 9. Kiểm thử đã chạy

| Kiểm thử | Lệnh | Kết quả |
|---|---|---|
| Cú pháp backend | `python -m py_compile app.py db.py seed_b2b_demo.py` | ✅ PASS |
| Build frontend | `npm run build` | ✅ PASS (`main.js` 203.3 kB gzip, exit 0) |
| API end-to-end | `python smoke_test_b2b.py` | ✅ **55/55 PASS** |
| Seed idempotent | `python seed_b2b_demo.py` (chạy lặp) | ✅ không nhân đôi dữ liệu |

### Phạm vi `smoke_test_b2b.py` (DB thật, tự cleanup + khôi phục tồn kho)
1. **Auth**: login org_manager/org_staff trả role + organization + customer; sai mật khẩu 401.
2. **RBAC & cách ly**: org_staff gọi API admin → 403; customer gọi dashboard admin → 403; org_staff sửa hồ sơ pháp lý → 403; org_manager không sửa được tên pháp lý (400) nhưng sửa được địa chỉ (200); org khác không thấy/không mở được CPR của ORG001; customer chỉ thấy CPR của chính mình.
3. **CPR → SO**: org_staff tạo CPR; admin không tạo CPR thay khách (403); chưa duyệt thì không convert (409); duyệt → convert tạo SO; convert lặp → 409; duyệt SO trừ kho đúng 2; bán vượt tồn bị chặn và tồn không đổi; ledger có `SalesIssue`.
4. **PR → PO → GRN**: tạo + duyệt PR; tạo PO từ PR (201) và **không cộng kho**; nhận một phần 2 (tồn +2, PO `Partially_Received`); nhận phần còn lại 3 (tồn +5, PO `Received`); nhận lặp không cộng kho; nhận vượt bị chặn; ledger có `GoodsReceipt`.
5. **Return**: trả vượt số lượng bị chặn; duyệt chưa cộng kho; nhận hàng trả cộng kho đúng 2; nhận lặp idempotent; tồn cuối khớp.
6. **Stocktake**: tạo phiên, lưu số thực tế, hoàn tất phiên.
7. **Dashboard**: summary + dashboard tổ chức có KPI và dữ liệu tổng hợp mới (`inventoryByCategory`, `goodsFlow`, `topSuppliers`).

Sau khi chạy, script xóa toàn bộ chứng từ kiểm thử, ledger/adjustment phát sinh và **khôi phục đúng tồn kho ban đầu**; địa chỉ ORG001 được khôi phục về giá trị seed.

### Chưa kiểm thử
- Không mở trình duyệt/click thử UI trong lượt này; UI mới được kiểm chứng ở mức biên dịch (`npm run build` pass) và qua API thật. Cần một lượt kiểm thử thủ công/QA cho các màn hình mới.
- Chưa chạy test tải/đồng thời nhiều request (race condition được xử lý bằng `FOR UPDATE` + sequence row-lock nhưng chưa benchmark).

---

## 10. Dữ liệu demo hiện có (idempotent, chạy lại an toàn)

| Thực thể | Số lượng | Chi tiết |
|---|---|---|
| Organization | 1 | `ORG001` — Công ty TNHH ABC, MST `0301234567`, liên kết customer `C001` |
| User tổ chức | 2 | `an.nguyen` (Org_Manager), `binh.tran` (Org_Staff) — mật khẩu `<DEMO_PASSWORD>` |
| Supplier | 5 | S001–S005, có Rating/OnTimeRate |
| Product | 6 | Nhiều Category/Unit, gắn Supplier |
| Warehouse | 4 | W001–W004 |
| CPR | 3 | `Submitted`, `Approved`, `Converted` |
| Sales Order | 14 | 2 SO sinh từ `CPR003` (gắn `SourceCPRID`) |
| PR | 3 | `Approved`, `Pending_Approval`, `Converted` |
| PO | 3 | `PO001` `Partially_Received`, `PO002` `Received`, `PO003` `Sent` |
| GRN | 2 | Gắn PO001/PO002 |
| Return | 2 | `Pending`, `Received` |
| Stocktake | 1 | `ST001` `Completed` |
| Ledger | 13+ | GoodsReceipt, StocktakeAdjustment, OpeningBalance cho toàn bộ tồn kho |

Dữ liệu lịch sử của `C001` được gắn `ORG001` chỉ khi customer đã liên kết tổ chức; không gán bừa đơn của khách khác.

---

## 11. Vấn đề còn tồn tại

1. **`orders` vẫn một dòng hàng/đơn** (giữ tương thích dữ liệu cũ). CPR nhiều dòng sinh nhiều SO — nếu cần một SO nhiều dòng cần bảng `sales_order_items` ở giai đoạn sau.
2. **Không có reservation (giữ chỗ)**: chỉ theo dõi `QuantityAvailable`; tồn khả dụng = tồn thực tế.
3. **Chưa có FK constraint vật lý** cho `purchase_orders`, `purchase_requisition_items`, `purchase_order_items`, `return_orders`, `stocktake_*`, `user.OrganizationID` — hiện dùng index + kiểm tra tồn tại trong transaction (đã xác minh 0 bản ghi mồ côi). Có thể bổ sung migration FK khi có cửa sổ bảo trì.
4. **Chưa có unique index `(ProductID, WarehouseID)`** trên `inventory`; chống trùng bằng khóa dòng khi tạo.
5. **`product` chưa có SKU/MOQ/quy cách đóng gói riêng** — `ProductID` đóng vai trò mã hàng.
6. **Hoàn tiền chỉ ghi nhận số tiền**, chưa tích hợp cổng thanh toán/công nợ; `RefundStatus` chỉ có `None`/`Completed`.
7. **Export Excel hiện là CSV** (UTF-8 BOM) như trước, chưa phải `.xlsx` nhiều sheet.
8. **Suppliers không có portal riêng**: nhà cung cấp là dữ liệu danh mục do Central Enterprise quản lý (đúng phạm vi yêu cầu hiện tại).
9. **Frontend là một file lớn** (`App.js` ~4.270 dòng) — nên tách module/route khi tiếp tục mở rộng.
10. **UI mới chưa được QA thủ công trên trình duyệt** trong lượt này (xem mục 9).
