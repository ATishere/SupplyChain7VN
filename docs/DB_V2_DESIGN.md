# Thiết kế cơ sở dữ liệu v2 — SupplyChain7VN

Trạng thái: **lược đồ + migration + bộ test đã chạy thật trên MariaDB 10.11**.
**Chưa** chạy trên MySQL 8 (engine của Aiven) và **backend chưa chuyển sang v2** — xem mục 8.

| File | Việc của nó |
|---|---|
| `backend/db_v2/schema_v2.sql` | Lược đồ mới: 35 bảng, 12 view, dữ liệu tham chiếu |
| `backend/db_v2/migrate_v1_to_v2.sql` | Di trú v1 (`chainsync`) → v2 (`supplychain7vn`), một giao dịch, có nhật ký `migration_issue` |
| `backend/db_v2/tests/v1_fixture.sql` | Dữ liệu v1 cố ý "bẩn" để thử migration |
| `backend/db_v2/tests/test_db_v2.py` | 39 test: bất biến sau di trú, ràng buộc phải từ chối dữ liệu sai |
| `backend/db_v2/tests/run_check.sh` | Dựng container, nạp v1 → v2 → migration → pytest, một lệnh |

## 1. Vì sao phải làm lại — lỗi thiết kế của v1 (đã đọc từ code/schema thật)

| # | Lỗi v1 | Hậu quả | v2 xử lý |
|---|---|---|---|
| 1 | `inventory` không có `UNIQUE(sản phẩm, kho)` | Có thể có 2 dòng tồn cho cùng cặp; code chọn tùy ý (`lock_inventory_for_product`). Fixture tái hiện: 120 + 5 | `stock_balance` có `UNIQUE(warehouse_id, product_id)`; migration cộng gộp và ghi issue |
| 2 | `inventory_adjustments` và `inventory_transactions` ghi **trùng** (mọi lần điều chỉnh đều ghi cả hai) | Hai nguồn sự thật, dễ lệch | Một sổ kho `stock_movement`; lý do điều chỉnh nằm ở `note` |
| 3 | Số dư tồn và sổ kho không có đối soát | Tồn có thể lệch sổ mà không ai biết | `v_stock_reconciliation` (drift phải = 0); migration tự sinh `OpeningBalance` để khớp |
| 4 | Đơn bán chỉ 1 sản phẩm/đơn, `Bill`/`VatAmount` lưu cứng; phải đặt `UNIQUE(SourceCPRID, ProductID)` để chữa cháy | Không có đơn nhiều dòng; tổng tiền có thể lệch dòng | `sales_order` + `sales_order_item`; tiền do **cột tính toán của DB** sinh ra, tổng ở view |
| 5 | `customer` ↔ `organizations` ép 1-1 bằng UNIQUE | Hai thực thể cho một khái niệm | Gộp thành `customer` (Business có người dùng `org_*`) |
| 6 | `ON DELETE CASCADE` từ `customer → orders → return_orders`, `product → inventory`; `orders.ProductID` `SET NULL` | Xóa 1 khách hàng/sản phẩm **xóa dây chuyền chứng từ**, hoặc làm mất sản phẩm của đơn | Mọi FK `RESTRICT`; chỉ dòng hàng CASCADE theo header; dữ liệu gốc xóa mềm (`deleted_at`). Test: `DELETE product` bị từ chối |
| 7 | PO có cột sản phẩm/số lượng/giá ở header **và** bảng dòng; `ReceivedQuantity` lưu cứng; dòng GRN chỉ lưu `ProductID` | Lệch số lượng nhận; không biết nhận cho dòng PO nào | Header PO sạch; SL nhận suy ra từ `v_po_item_received`; `goods_receipt_item` FK kép tới đúng dòng PO |
| 8 | Trạng thái trùng nghĩa: PO `Ordered`/`Sent`, `Received`/`Completed` | Bộ lọc/báo cáo phải gộp tay | PO: `Draft, Ordered, Partially_Received, Received, Cancelled` (`Sent→Ordered`, `Completed→Received`) |
| 9 | Người tạo/duyệt là chuỗi tự do (`RequestedBy`, `ReceivedBy`) | Đổi tên/xóa user là mất dấu vết | FK tới `app_user` (không bao giờ xóa vật lý user) |
| 10 | `user.Role` và `CustomerID` không ràng buộc với nhau | Có thể tạo `org_staff` không thuộc tổ chức nào (fixture có `ghost`) | `account_type` + FK kép `(role_code, account_type)` + CHECK `internal ⇔ customer_id IS NULL` |
| 11 | `stocktake_items.Difference` lưu riêng; phiên `Completed` có thể thiếu `CompletedAt` | Lệch / thiếu dữ liệu | `difference` là cột tính toán; CHECK `Completed ⇔ completed_at` |
| 12 | Mã `ORD%03d`: sang 1000 thành `ORD1000` → sắp xếp chữ sai; 2 bảng sequence khác nhau | Sắp xếp lỗi | Khóa số `id`, mã hiển thị ở `code` theo năm (`SO-2026-000123`), 1 bảng `doc_sequence` |
| 13 | 1 sản phẩm chỉ 1 nhà cung cấp; `OnTimeRate` gõ tay | Không phản ánh mua nhiều NCC; số liệu giả | `supplier_product` (nhiều-nhiều, tối đa 1 NCC ưu tiên); `v_supplier_performance` tính từ PO/GRN |
| 14 | VAT 10% hardcode trong code | Đổi luật thuế phải sửa code | `tax_rate` + `product.tax_rate_id`; dòng đơn chụp lại `vat_rate` |

## 2. Nguyên tắc thiết kế

1. **Ràng buộc ở DB, không chỉ ở app.** App sai hoặc ai đó sửa tay bằng SQL vẫn không phá được dữ liệu.
2. **Mỗi sự thật một nơi.** Tổng tiền, SL đã nhận/xuất/trả, `difference`, `available` đều **dẫn xuất** (cột tính toán hoặc view). Ngoại lệ có chủ đích duy nhất: `sales_invoice` lưu tổng tại thời điểm phát hành vì hóa đơn phải bất biến.
3. **FK kép để chặn "chéo tenant/chéo chứng từ".** Ví dụ `sales_order(source_cpr_id, customer_id) → customer_purchase_request(id, customer_id)`: không thể gắn đơn của khách A vào CPR của khách B; dòng xuất/trả/nhận luôn thuộc đúng chứng từ cha.
4. **Không xóa dây chuyền.** `RESTRICT` ở mọi nơi trừ dòng hàng → header.
5. **Sổ kho chỉ ghi thêm.** `stock_movement` lưu delta có dấu đúng loại nghiệp vụ (CHECK `SalesIssue < 0`…) và `quantity_after` cộng dồn.
6. **Không dùng trigger/thủ tục** để chạy được trên DB cloud với quyền hạn chế và hành vi như nhau ở MySQL 8 và MariaDB.

## 3. Sơ đồ quan hệ (rút gọn)

```mermaid
erDiagram
  customer ||--o{ app_user : "nhân viên"
  role ||--o{ app_user : "role+account_type"
  customer ||--o{ customer_purchase_request : ""
  customer_purchase_request ||--|{ customer_purchase_request_item : ""
  customer ||--o{ sales_order : ""
  customer_purchase_request |o--o{ sales_order : "cùng khách (FK kép)"
  sales_order ||--|{ sales_order_item : ""
  sales_order ||--o{ sales_shipment : ""
  sales_shipment ||--|{ sales_shipment_item : ""
  sales_order_item ||--o{ sales_shipment_item : "cùng đơn (FK kép)"
  sales_order ||--o| sales_invoice : ""
  sales_invoice ||--o{ payment : ""
  sales_order ||--o{ sales_return : ""
  sales_return ||--|{ sales_return_item : ""
  sales_order_item ||--o{ sales_return_item : "cùng đơn (FK kép)"
  product_category ||--o{ product : ""
  unit_of_measure ||--o{ product : ""
  tax_rate ||--o{ product : ""
  product ||--o{ sales_order_item : ""
  product ||--o{ purchase_order_item : ""
  product ||--o{ stock_balance : ""
  warehouse ||--o{ stock_balance : ""
  stock_balance ||--o{ stock_movement : "đối soát bằng view"
  supplier ||--o{ supplier_product : ""
  product ||--o{ supplier_product : ""
  supplier ||--o{ purchase_order : ""
  purchase_requisition ||--o{ purchase_order : ""
  purchase_order ||--|{ purchase_order_item : ""
  purchase_order ||--o{ goods_receipt : ""
  goods_receipt ||--|{ goods_receipt_item : ""
  purchase_order_item ||--o{ goods_receipt_item : "cùng PO (FK kép)"
  warehouse ||--o{ stocktake_session : ""
  stocktake_session ||--|{ stocktake_item : ""
```

Luồng nghiệp vụ: **bán** `CPR → sales_order → sales_shipment (trừ kho) → sales_invoice → payment`, nhánh `sales_return`; **mua** `purchase_requisition → purchase_order → goods_receipt (nhập kho)`; **kho** `stock_balance` ⇄ `stock_movement`, kiểm kê `stocktake_*`.

## 4. Danh mục ràng buộc đáng chú ý (đều có test từ chối)

| Ràng buộc | Chặn điều gì |
|---|---|
| `UNIQUE(warehouse_id, product_id)` ở `stock_balance` | Dòng tồn trùng |
| `CHECK reserved <= on_hand`, `on_hand >= 0` | Tồn âm, giữ chỗ vượt tồn |
| FK kép đơn↔CPR, dòng xuất/trả/nhận ↔ chứng từ cha | Liên kết chéo khách/chéo chứng từ |
| FK kép `(role_code, account_type)` + `CHECK (internal)=(customer_id IS NULL)` | Tài khoản sai vai trò hoặc không thuộc tổ chức |
| `UNIQUE(preferred_product_id)` (cột sinh) | Hai NCC "ưu tiên" cho một sản phẩm |
| `move_sign_chk`, `move_ref_pair_chk` | Xuất kho có delta dương; tham chiếu sổ kho nửa vời |
| `invoice_amount_chk` | Hóa đơn tổng tiền không khớp |
| `Completed ⇔ completed_at`, `Converted ⇔ converted_at`, `Received ⇔ received_at`, `refund Refunded ⇒ Received` | Trạng thái và mốc thời gian mâu thuẫn |
| `expected_date >= order_date` | Ngày dự kiến trước ngày đặt |
| FK `RESTRICT` | Xóa vật lý dữ liệu đã được tham chiếu |

**Việc DB không (và không nên) tự làm** — còn ở tầng ứng dụng, kèm view "thanh tra" phải rỗng:
- Tổng SL trả/xuất/nhận không vượt SL đơn: `v_over_returned`, `v_over_shipped`, `v_over_received`.
- Tách nhiệm vụ (người duyệt ≠ người yêu cầu): `v_sod_violations`. Không để thành CHECK vì dữ liệu v1 đã có vi phạm (fixture PR001) và migration không được sửa lịch sử âm thầm.
- Chống vòng lặp cha-con của `product_category`, kiểm sức chứa kho (`capacity_units`).
- Bảo vệ `stock_movement`/`audit_log` chỉ-ghi-thêm: **thu hồi quyền `UPDATE`/`DELETE` của user ứng dụng** trên 2 bảng này (không làm được bằng trigger khi chạy cloud).

## 5. Quy ước tiền

`DECIMAL(18,2)`; `line_net = ROUND(quantity × unit_price, 2)`; `vat_amount = ROUND(line_net × vat_rate / 100, 2)`; `line_total = line_net + vat_amount`. Khớp công thức backend hiện tại (ROUND_HALF_UP). Tổng đơn là `SUM` các dòng trong `v_sales_order_total`.

## 6. Di trú v1 → v2

Chạy trong **một giao dịch**, không sửa v1; lỗi giữa chừng thì ROLLBACK. Mọi dòng bị sửa/bỏ nằm ở `migration_issue` (`FIXED` / `SKIPPED` / `INFO`).

| v1 | v2 | Xử lý đặc biệt |
|---|---|---|
| `customer` + `organizations` | `customer` | Gộp; trùng mã số thuế → giữ bản ghi ưu tiên cao nhất, xóa MST ở bản trùng (FIXED) |
| `user` | `app_user` | Tài khoản `org_*` không gắn tổ chức bị bỏ (SKIPPED) vì v2 không cho phép |
| `inventory` | `stock_balance` | Cộng gộp dòng trùng |
| `inventory_transactions` + `inventory_adjustments` | `stock_movement` | `CustomerReturn→SalesReturn`, `OrderCancel→IssueReversal`; tự thêm `OpeningBalance` để sổ khớp tồn; `quantity_after` tính lại cộng dồn |
| `orders` | `sales_order` + 1 `sales_order_item` | `unit_price = Bill / Quantity`; đơn mất sản phẩm gán `LEGACY-UNKNOWN` (không mất tiền); `SourceCPRID` khác khách bị gỡ |
| sổ kho `SalesIssue` | `sales_shipment` (+item) | Dựng lại: mỗi (đơn × kho) một phiếu, SL ròng sau hoàn hủy |
| `purchase_orders` | `purchase_order` (+item) | Thuế header → `vat_rate` theo dòng (`Tax/ΣLineTotal`); `Sent→Ordered`, `Completed→Received`; ngày dự kiến sai bị bỏ |
| `goods_receipt_items` | `goods_receipt_item` | Nối về dòng PO cùng sản phẩm; dòng không thuộc PO bị bỏ (SKIPPED) |
| `return_orders` | `sales_return` + item | `RefundStatus Completed→Refunded`; điền mốc thời gian còn thiếu |
| `OnTimeRate` | (bỏ) | Thay bằng view tính từ PO/GRN |
| `entity_id_sequence`, `order_id_sequence` | `doc_sequence` | Mã cũ giữ nguyên ở `code`; mã mới theo năm |

Migration sao chép bảng nguồn sang `_s_*` đã đổi collation trước khi JOIN, vì v1 trên MySQL 8 thường là `utf8mb4_0900_ai_ci` còn v2 là `utf8mb4_unicode_ci` (JOIN trực tiếp sẽ lỗi "Illegal mix of collations").

## 7. Cách chạy

Thử cục bộ (cần Docker):

```bash
bash backend/db_v2/tests/run_check.sh                 # MariaDB 10.11
bash backend/db_v2/tests/run_check.sh mysql:8.0 33909 # đúng engine Aiven (cần tải image mysql:8.0)
```

Lên DB thật (Aiven) — **chưa làm, cần bạn duyệt từng bước**:
1. Sao lưu DB v1 (dump) trước.
2. Tạo DB `supplychain7vn` trên cùng dịch vụ MySQL, chạy `schema_v2.sql`.
3. Chạy `migrate_v1_to_v2.sql`, đọc `SELECT * FROM migration_issue`, xử lý các dòng `SKIPPED`.
4. Chạy `pytest` (mục 7 đầu) trỏ vào DB thật hoặc ít nhất các query đối soát (`v_stock_reconciliation`, các view `v_over_*`).
5. Deploy backend đã chuyển sang v2 (mục 8) cùng lúc với đổi `DB_NAME` sang `supplychain7vn`; giữ DB v1 nguyên trạng để quay lại được.

Kiểm thử backend trên DB v2 thật (cần Docker; dựng DB sạch, chạy test API, rồi chạy seed demo và đối soát):

```bash
bash backend/db_v2/tests/run_api_check.sh                 # MariaDB 10.11, port 33911
```

Bộ test FakeDB cũ (`pytest backend/tests`) khớp chuỗi SQL v2 và chạy không cần DB; luồng nghiệp vụ đầy đủ nằm ở `db_v2/tests/test_api_v2.py`.

## 8. Chưa làm / hạn chế (nói thẳng)

- **Backend đã chuyển sang v2, hợp đồng JSON giữ nguyên** (mã `ORD…`/`C…`/`P…` là cột `code`/`sku`, id số chỉ dùng nội bộ) nên frontend không phải sửa. Khác biệt hành vi có chủ đích:
  - Một CPR chuyển thành **một** đơn nhiều dòng (v1 tách mỗi dòng một đơn); `PUT /orders` chỉ sửa được đơn Pending một dòng; danh sách đơn trả thêm `ItemCount`.
  - Duyệt đơn phân bổ kho theo từng kho, lập phiếu xuất và **hóa đơn do hệ thống cấp số** (`InvoiceNumber` từ client bị bỏ qua); hủy đơn đã duyệt ghi `IssueReversal` và hủy hóa đơn.
  - DELETE danh mục (NCC, sản phẩm, kho, khách) là **xóa mềm**; xóa kho/tồn bị chặn khi còn hàng.
  - `OnTimeRate` của NCC tính từ `v_supplier_performance`; `TaxAmount` của PO do client gửi bị bỏ qua (VAT theo từng dòng); `RequestedBy` của PR lấy từ người đăng nhập.
  - PO "Sent" hiển thị là `Ordered` + `sent_at`; "Completed" ứng với `Received`.
  - Chưa ép "người duyệt ≠ người lập" ở tầng ứng dụng; chỉ phát hiện sau bằng `v_sod_violations`.
- **`smoke_test_b2b.py` đã bỏ**: nó xóa chứng từ để dọn dẹp, trái với sổ kho/hóa đơn chỉ-ghi-thêm. `test_api_v2.py` thay thế, chạy trên DB thử dùng một lần.
- **Đã chạy thật trên MySQL 8.0 và MariaDB 10.11** (container dùng một lần): 39 test schema/di trú, 7 test API, seed + đối soát đều qua trên cả hai. Container thử đặt `mysql_native_password` vì app tắt TLS khi test; trên Aiven có TLS nên không cần. Chưa thử trên đúng phiên bản minor của Aiven.
- **Dữ liệu thử là dữ liệu giả lập** (fixture) — chưa chạy trên bản sao dữ liệu Aiven thật; các bất thường thật có thể khác. Migration thất bại thì ROLLBACK nên an toàn, nhưng có thể cần chỉnh.
- Chưa có: công nợ phải trả (hóa đơn nhà cung cấp, khớp 3 bên), chuyển kho, lô/hạn dùng, bảng giá theo khách, đa tiền tệ, phân quyền chi tiết bằng bảng quyền (hiện `role` mới chỉ 4 vai trò). Lược đồ đã chừa chỗ (FK, `role.account_type`, `reserved`, `payment`) nhưng chưa dựng.
- Sổ kho/`audit_log` chỉ-ghi-thêm phụ thuộc quyền DB (mục 4), chưa cấu hình.
