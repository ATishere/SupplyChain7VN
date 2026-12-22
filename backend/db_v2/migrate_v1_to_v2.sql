-- ============================================================================
--  SupplyChain7VN — DI TRÚ DỮ LIỆU v1 (DB `chainsync`) -> v2 (DB `supplychain7vn`)
--
--  ĐIỀU KIỆN:
--   * schema_v2.sql đã chạy; DB v2 còn TRỐNG (chỉ có dữ liệu tham chiếu của schema_v2).
--   * DB v1 và v2 cùng một máy chủ; tài khoản chạy có quyền SELECT trên v1, ghi trên v2.
--   * DB v1 đã có bảng audit_log và cột user.PasswordChangedAt (backend v1 tự tạo khi khởi động).
--   * Tên DB nguồn: tìm/thay `chainsync` ở khối A nếu DB của bạn tên khác.
--
--  CÁCH CHẠY:  mysql -h <host> -P <port> -u <user> -p < migrate_v1_to_v2.sql
--  AN TOÀN:    KHÔNG sửa/xóa gì trên DB v1. Toàn bộ DML chạy trong MỘT giao dịch:
--              lỗi giữa chừng => ROLLBACK, DB v2 giữ nguyên.
--  KẾT QUẢ:    bảng migration_issue liệt kê mọi dòng bị sửa (FIXED), bỏ qua (SKIPPED)
--              hoặc cần xem lại (INFO). Chạy verify_v2.sql để đối soát.
--  KHÔNG chạy lại trên DB v2 đã có dữ liệu (sẽ trùng khóa).
-- ============================================================================
USE supplychain7vn;

-- ============================================================================
-- A. SAO CHÉP BẢNG NGUỒN SANG BẢN `_s_*` ĐÃ ĐỔI COLLATION
--    Lý do: DB v1 trên MySQL 8 thường dùng utf8mb4_0900_ai_ci, còn v2 dùng
--    utf8mb4_unicode_ci; JOIN chuỗi giữa hai collation sẽ lỗi
--    "Illegal mix of collations". Chuyển một lần ở đây để phần còn lại viết gọn.
-- ============================================================================
DROP TABLE IF EXISTS _s_customer;
CREATE TABLE _s_customer AS SELECT * FROM chainsync.`customer`;
ALTER TABLE _s_customer CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
DROP TABLE IF EXISTS _s_organizations;
CREATE TABLE _s_organizations AS SELECT * FROM chainsync.`organizations`;
ALTER TABLE _s_organizations CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
DROP TABLE IF EXISTS _s_supplier;
CREATE TABLE _s_supplier AS SELECT * FROM chainsync.`supplier`;
ALTER TABLE _s_supplier CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
DROP TABLE IF EXISTS _s_product;
CREATE TABLE _s_product AS SELECT * FROM chainsync.`product`;
ALTER TABLE _s_product CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
DROP TABLE IF EXISTS _s_warehouse;
CREATE TABLE _s_warehouse AS SELECT * FROM chainsync.`warehouse`;
ALTER TABLE _s_warehouse CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
DROP TABLE IF EXISTS _s_inventory;
CREATE TABLE _s_inventory AS SELECT * FROM chainsync.`inventory`;
ALTER TABLE _s_inventory CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
DROP TABLE IF EXISTS _s_inventory_transactions;
CREATE TABLE _s_inventory_transactions AS SELECT * FROM chainsync.`inventory_transactions`;
ALTER TABLE _s_inventory_transactions CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
DROP TABLE IF EXISTS _s_user;
CREATE TABLE _s_user AS SELECT * FROM chainsync.`user`;
ALTER TABLE _s_user CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
DROP TABLE IF EXISTS _s_token_blacklist;
CREATE TABLE _s_token_blacklist AS SELECT * FROM chainsync.`token_blacklist`;
ALTER TABLE _s_token_blacklist CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
DROP TABLE IF EXISTS _s_customer_purchase_requests;
CREATE TABLE _s_customer_purchase_requests AS SELECT * FROM chainsync.`customer_purchase_requests`;
ALTER TABLE _s_customer_purchase_requests CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
DROP TABLE IF EXISTS _s_customer_purchase_request_items;
CREATE TABLE _s_customer_purchase_request_items AS SELECT * FROM chainsync.`customer_purchase_request_items`;
ALTER TABLE _s_customer_purchase_request_items CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
DROP TABLE IF EXISTS _s_orders;
CREATE TABLE _s_orders AS SELECT * FROM chainsync.`orders`;
ALTER TABLE _s_orders CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
DROP TABLE IF EXISTS _s_return_orders;
CREATE TABLE _s_return_orders AS SELECT * FROM chainsync.`return_orders`;
ALTER TABLE _s_return_orders CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
DROP TABLE IF EXISTS _s_purchase_requisitions;
CREATE TABLE _s_purchase_requisitions AS SELECT * FROM chainsync.`purchase_requisitions`;
ALTER TABLE _s_purchase_requisitions CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
DROP TABLE IF EXISTS _s_purchase_requisition_items;
CREATE TABLE _s_purchase_requisition_items AS SELECT * FROM chainsync.`purchase_requisition_items`;
ALTER TABLE _s_purchase_requisition_items CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
DROP TABLE IF EXISTS _s_purchase_orders;
CREATE TABLE _s_purchase_orders AS SELECT * FROM chainsync.`purchase_orders`;
ALTER TABLE _s_purchase_orders CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
DROP TABLE IF EXISTS _s_purchase_order_items;
CREATE TABLE _s_purchase_order_items AS SELECT * FROM chainsync.`purchase_order_items`;
ALTER TABLE _s_purchase_order_items CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
DROP TABLE IF EXISTS _s_goods_receipt_notes;
CREATE TABLE _s_goods_receipt_notes AS SELECT * FROM chainsync.`goods_receipt_notes`;
ALTER TABLE _s_goods_receipt_notes CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
DROP TABLE IF EXISTS _s_goods_receipt_items;
CREATE TABLE _s_goods_receipt_items AS SELECT * FROM chainsync.`goods_receipt_items`;
ALTER TABLE _s_goods_receipt_items CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
DROP TABLE IF EXISTS _s_stocktake_sessions;
CREATE TABLE _s_stocktake_sessions AS SELECT * FROM chainsync.`stocktake_sessions`;
ALTER TABLE _s_stocktake_sessions CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
DROP TABLE IF EXISTS _s_stocktake_items;
CREATE TABLE _s_stocktake_items AS SELECT * FROM chainsync.`stocktake_items`;
ALTER TABLE _s_stocktake_items CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
DROP TABLE IF EXISTS _s_audit_log;
CREATE TABLE _s_audit_log AS SELECT * FROM chainsync.`audit_log`;
ALTER TABLE _s_audit_log CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

-- ============================================================================
-- B. BẢNG TRUNG GIAN (vẫn là DDL, trước giao dịch)
-- ============================================================================
CREATE TABLE _mig_org_map (
    org_id        VARCHAR(20) NOT NULL PRIMARY KEY,
    customer_code VARCHAR(30) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
INSERT INTO _mig_org_map
SELECT OrganizationID, CustomerID FROM _s_customer WHERE OrganizationID IS NOT NULL;
INSERT IGNORE INTO _mig_org_map
SELECT o.OrganizationID, o.OrganizationCode FROM _s_organizations o
WHERE o.OrganizationID NOT IN (SELECT OrganizationID FROM _s_customer WHERE OrganizationID IS NOT NULL);

-- Gộp customer + organizations -> một thực thể customer
CREATE TABLE _mig_customer_src AS
SELECT IF(o.OrganizationID IS NULL, 1, 0)                     AS prio,
       c.CustomerID                                           AS code,
       COALESCE(o.OrganizationName, c.CustomerName)           AS name,
       IF(o.OrganizationID IS NULL, COALESCE(NULLIF(c.CustomerType, ''), 'Individual'), 'Business') AS customer_type,
       NULLIF(TRIM(COALESCE(o.TaxCode, c.TaxCode)), '')       AS tax_code,
       c.ContactNumber                                        AS phone,
       c.Email                                                AS email,
       COALESCE(o.Address, c.Address)                         AS address,
       o.Representative                                       AS rep_name,
       o.RepresentativePhone                                  AS rep_phone,
       o.RepresentativeEmail                                  AS rep_email,
       COALESCE(o.Status, 'Active')                           AS status
FROM _s_customer c LEFT JOIN _s_organizations o ON o.OrganizationID = c.OrganizationID
UNION ALL
SELECT 2, o.OrganizationCode, o.OrganizationName, 'Business', NULLIF(TRIM(o.TaxCode), ''),
       o.RepresentativePhone, o.RepresentativeEmail, o.Address,
       o.Representative, o.RepresentativePhone, o.RepresentativeEmail, o.Status
FROM _s_organizations o
WHERE o.OrganizationID NOT IN (SELECT OrganizationID FROM _s_customer WHERE OrganizationID IS NOT NULL);

CREATE TABLE _mig_tax_rank AS
SELECT code, tax_code, ROW_NUMBER() OVER (PARTITION BY tax_code ORDER BY prio, code) AS rn
FROM _mig_customer_src WHERE tax_code IS NOT NULL;

CREATE TABLE _mig_sup_tax_rank AS
SELECT SupplierID, ROW_NUMBER() OVER (PARTITION BY NULLIF(TRIM(TaxCode), '') ORDER BY SupplierID) AS rn,
       NULLIF(TRIM(TaxCode), '') AS tax_code
FROM _s_supplier;

CREATE TABLE _mig_product_vat AS
SELECT ProductID, VatRate FROM (
    SELECT ProductID, VatRate,
           ROW_NUMBER() OVER (PARTITION BY ProductID ORDER BY OrderDate DESC, OrderID DESC) AS rn
    FROM _s_orders WHERE ProductID IS NOT NULL AND VatRate IS NOT NULL) x
WHERE rn = 1;

CREATE TABLE _mig_po_price AS
SELECT SupplierID, ProductID, UnitPrice FROM (
    SELECT p.SupplierID, i.ProductID, i.UnitPrice,
           ROW_NUMBER() OVER (PARTITION BY p.SupplierID, i.ProductID ORDER BY p.OrderDate DESC, p.POID DESC) AS rn
    FROM _s_purchase_order_items i JOIN _s_purchase_orders p ON p.POID = i.POID) x
WHERE rn = 1;

-- v1 lưu thuế PO ở header; v2 lưu theo dòng => quy ra % trên tổng dòng
CREATE TABLE _mig_po_vat AS
SELECT p.POID AS po_code,
       LEAST(100.00, GREATEST(0.00, ROUND(100 * COALESCE(p.TaxAmount, 0) / s.sub, 2))) AS vat_rate
FROM _s_purchase_orders p
JOIN (SELECT POID, SUM(LineTotal) AS sub FROM _s_purchase_order_items
       GROUP BY POID HAVING SUM(LineTotal) > 0) s ON s.POID = p.POID;

CREATE TABLE _mig_invoice_rank AS
SELECT OrderID, InvoiceNumber,
       ROW_NUMBER() OVER (PARTITION BY InvoiceNumber ORDER BY OrderID) AS rn
FROM _s_orders WHERE InvoiceNumber IS NOT NULL AND InvoiceNumber <> '';

CREATE TABLE _mig_move (
    seq                BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    ord                TINYINT      NOT NULL,
    created_at         DATETIME     NOT NULL,
    movement_type      VARCHAR(25)  NOT NULL,
    warehouse_id       BIGINT UNSIGNED NOT NULL,
    product_id         BIGINT UNSIGNED NOT NULL,
    quantity_delta     INT          NOT NULL,
    reference_type     VARCHAR(20)  DEFAULT NULL,
    reference_id       BIGINT UNSIGNED DEFAULT NULL,
    note               VARCHAR(255) DEFAULT NULL,
    created_by_user_id BIGINT UNSIGNED DEFAULT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ============================================================================
-- C. DI TRÚ — một giao dịch: lỗi ở đâu thì ROLLBACK toàn bộ, DB v2 giữ nguyên trống
-- ============================================================================
SET FOREIGN_KEY_CHECKS = 1;
SET @mig_now = NOW();
START TRANSACTION;

-- ── C1. Tham chiếu ─────────────────────────────────────────────────────────
INSERT IGNORE INTO unit_of_measure (code, name)
SELECT DISTINCT TRIM(Unit), TRIM(Unit) FROM _s_product WHERE Unit IS NOT NULL AND TRIM(Unit) <> '';
INSERT IGNORE INTO unit_of_measure (code, name) VALUES ('Cái', 'Cái');

INSERT IGNORE INTO product_category (name)
SELECT DISTINCT TRIM(Category) FROM _s_product WHERE Category IS NOT NULL AND TRIM(Category) <> '';

-- thuế suất đã dùng trong đơn hàng nhưng chưa có trong bảng tham chiếu
INSERT INTO tax_rate (code, rate, description)
SELECT CONCAT('VAT_', REPLACE(CAST(r.rate AS CHAR), '.', '_')), r.rate, 'Di trú từ dữ liệu v1'
FROM (SELECT DISTINCT VatRate AS rate FROM _s_orders WHERE VatRate IS NOT NULL) r
WHERE NOT EXISTS (SELECT 1 FROM tax_rate t WHERE t.rate = r.rate);

-- ── C2. Khách hàng (gộp organizations) ─────────────────────────────────────
INSERT INTO customer (code, name, customer_type, tax_code, phone, email, address,
                      representative_name, representative_phone, representative_email, status)
SELECT s.code, s.name, s.customer_type,
       CASE WHEN s.tax_code IS NULL OR r.rn = 1 THEN s.tax_code ELSE NULL END,
       s.phone, s.email, s.address, s.rep_name, s.rep_phone, s.rep_email,
       IF(s.status IN ('Active', 'Inactive'), s.status, 'Active')
FROM _mig_customer_src s
LEFT JOIN _mig_tax_rank r ON r.code = s.code
ORDER BY s.code;

INSERT INTO migration_issue (source_table, source_key, severity, message)
SELECT 'customer', s.code, 'FIXED', CONCAT('Mã số thuế ', s.tax_code, ' trùng với khách khác — đã để trống mã số thuế của bản ghi này')
FROM _mig_customer_src s JOIN _mig_tax_rank r ON r.code = s.code WHERE r.rn > 1;

INSERT INTO migration_issue (source_table, source_key, severity, message)
SELECT 'organizations', o.OrganizationID, 'INFO',
       'Tổ chức không có customer đi kèm — đã tạo customer mới với mã = OrganizationCode'
FROM _s_organizations o
WHERE o.OrganizationID NOT IN (SELECT OrganizationID FROM _s_customer WHERE OrganizationID IS NOT NULL);

-- ── C3. Nhà cung cấp ───────────────────────────────────────────────────────
INSERT INTO supplier (code, name, tax_code, phone, email, address, rating)
SELECT s.SupplierID, s.SupplierName,
       CASE WHEN r.tax_code IS NULL OR r.rn = 1 THEN r.tax_code ELSE NULL END,
       s.ContactNumber, NULLIF(TRIM(s.Email), ''), s.Location,
       LEAST(5, GREATEST(1, COALESCE(s.Rating, 5)))
FROM _s_supplier s JOIN _mig_sup_tax_rank r ON r.SupplierID = s.SupplierID
ORDER BY s.SupplierID;

INSERT INTO migration_issue (source_table, source_key, severity, message)
SELECT 'supplier', SupplierID, 'FIXED', CONCAT('Mã số thuế ', tax_code, ' trùng — đã để trống')
FROM _mig_sup_tax_rank WHERE tax_code IS NOT NULL AND rn > 1;

-- ── C4. Kho ────────────────────────────────────────────────────────────────
INSERT INTO warehouse (code, name, address, province_code, capacity_units)
SELECT WarehouseID, WarehouseName, Location, ProvinceCode, Capacity FROM _s_warehouse ORDER BY WarehouseID;

-- ── C5. Sản phẩm (+ sản phẩm giữ chỗ cho dữ liệu mồ côi) ───────────────────
INSERT INTO product (sku, name, category_id, uom_id, tax_rate_id, origin_country, list_price)
SELECT p.ProductID, TRIM(p.ProductName), c.id,
       u.id, t.id, p.Origin, p.UnitPrice
FROM _s_product p
LEFT JOIN product_category c ON c.name = TRIM(p.Category)
JOIN unit_of_measure u ON u.code = COALESCE(NULLIF(TRIM(p.Unit), ''), 'Cái')
LEFT JOIN _mig_product_vat v ON v.ProductID = p.ProductID
JOIN tax_rate t ON t.rate = COALESCE(v.VatRate, 10.00)
ORDER BY p.ProductID;

INSERT INTO product (sku, name, uom_id, tax_rate_id, list_price, status)
SELECT 'LEGACY-UNKNOWN', 'Sản phẩm không xác định (di trú từ v1)',
       (SELECT id FROM unit_of_measure WHERE code = 'Cái'),
       (SELECT id FROM tax_rate WHERE code = 'VAT10'), 0, 'Discontinued'
FROM DUAL
WHERE EXISTS (SELECT 1 FROM _s_orders o WHERE o.ProductID IS NULL);

INSERT INTO supplier_product (supplier_id, product_id, is_preferred)
SELECT s.id, p.id, 1
FROM _s_product sp
JOIN product p ON p.sku = sp.ProductID
JOIN supplier s ON s.code = sp.SupplierID;

INSERT IGNORE INTO supplier_product (supplier_id, product_id, unit_cost, is_preferred)
SELECT s.id, p.id, x.UnitPrice, 0
FROM _mig_po_price x
JOIN supplier s ON s.code = x.SupplierID
JOIN product p ON p.sku = x.ProductID;

-- ── C6. Tài khoản ──────────────────────────────────────────────────────────
INSERT INTO app_user (username, password_hash, account_type, role_code, customer_id, full_name,
                      position_title, email, status, password_changed_at, created_at)
SELECT u.Username, u.PasswordHash,
       IF(u.Role = 'admin', 'internal', 'customer'), u.Role,
       IF(u.Role = 'admin', NULL, COALESCE(co.id, cc.id)),
       u.FullName, u.Position, u.Email,
       IF(u.Status = 'Active', 'Active', 'Disabled'),
       u.PasswordChangedAt, COALESCE(u.CreatedAt, @mig_now)
FROM _s_user u
LEFT JOIN _mig_org_map om ON om.org_id = u.OrganizationID
LEFT JOIN customer co ON co.code = om.customer_code
LEFT JOIN customer cc ON cc.code = u.CustomerID
WHERE u.Role = 'admin' OR COALESCE(co.id, cc.id) IS NOT NULL
ORDER BY u.UserID;

INSERT INTO migration_issue (source_table, source_key, severity, message)
SELECT 'user', u.Username, 'SKIPPED',
       CONCAT('Tài khoản vai trò ', u.Role, ' không gắn khách hàng/tổ chức nào — v2 yêu cầu có customer_id')
FROM _s_user u LEFT JOIN app_user a ON a.username = u.Username WHERE a.id IS NULL;

INSERT INTO revoked_token (jti, revoked_at)
SELECT jti, COALESCE(RevokedAt, @mig_now) FROM _s_token_blacklist;

-- ── C7. Số dư tồn kho (gộp dòng trùng của v1) ──────────────────────────────
INSERT INTO stock_balance (warehouse_id, product_id, on_hand)
SELECT w.id, p.id, SUM(i.QuantityAvailable)
FROM _s_inventory i
JOIN warehouse w ON w.code = i.WarehouseID
JOIN product p ON p.sku = i.ProductID
GROUP BY w.id, p.id;

INSERT INTO migration_issue (source_table, source_key, severity, message)
SELECT 'inventory', CONCAT(i.WarehouseID, '/', i.ProductID), 'FIXED',
       CONCAT(COUNT(*), ' dòng tồn kho trùng (kho, sản phẩm) đã được cộng gộp thành ', SUM(i.QuantityAvailable))
FROM _s_inventory i GROUP BY i.WarehouseID, i.ProductID HAVING COUNT(*) > 1;

-- ── C8. Yêu cầu mua của khách (CPR) ────────────────────────────────────────
INSERT INTO customer_purchase_request (code, customer_id, requested_by_user_id, status, note, reject_reason,
                                       approved_by_user_id, approved_at, converted_at, created_at, updated_at)
SELECT c.CPRID, cu.id, ua.id, c.Status, c.Note, c.RejectReason, ub.id,
       CASE WHEN c.Status IN ('Approved', 'Converted') THEN COALESCE(c.ApprovedAt, c.UpdatedAt, c.CreatedAt)
            ELSE c.ApprovedAt END,
       CASE WHEN c.Status = 'Converted' THEN COALESCE(c.ConvertedAt, c.UpdatedAt, c.CreatedAt) ELSE NULL END,
       COALESCE(c.CreatedAt, @mig_now), COALESCE(c.UpdatedAt, c.CreatedAt, @mig_now)
FROM _s_customer_purchase_requests c
JOIN customer cu ON cu.code = c.CustomerID
LEFT JOIN _s_user ru ON ru.UserID = c.RequestedByUserID
LEFT JOIN app_user ua ON ua.username = ru.Username
LEFT JOIN app_user ub ON ub.username = c.ApprovedByName
ORDER BY c.CPRID;

INSERT INTO migration_issue (source_table, source_key, severity, message)
SELECT 'customer_purchase_requests', CPRID, 'FIXED',
       'Trạng thái Approved/Converted thiếu ApprovedAt/ConvertedAt — đã điền bằng UpdatedAt/CreatedAt'
FROM _s_customer_purchase_requests
WHERE (Status IN ('Approved', 'Converted') AND ApprovedAt IS NULL) OR (Status = 'Converted' AND ConvertedAt IS NULL);

INSERT INTO customer_purchase_request_item (cpr_id, line_no, product_id, quantity, est_unit_price)
SELECT r.id, i.LineNo, p.id, i.Quantity, COALESCE(i.UnitPrice, 0)
FROM _s_customer_purchase_request_items i
JOIN customer_purchase_request r ON r.code = i.CPRID
JOIN product p ON p.sku = i.ProductID;

-- ── C9. Đơn bán: 1 đơn v1 -> 1 header + 1 dòng ─────────────────────────────
INSERT INTO sales_order (code, customer_id, source_cpr_id, order_date, status, payment_method_code,
                         created_by_user_id, created_at)
SELECT o.OrderID, cu.id, cpr.id, o.OrderDate, o.Status,
       CASE o.PaymentMethod WHEN 'Tiền mặt' THEN 'CASH' WHEN 'Chuyển khoản' THEN 'BANK_TRANSFER'
                            WHEN 'Ví điện tử' THEN 'EWALLET' ELSE 'CASH' END,
       ua.id, TIMESTAMP(o.OrderDate)
FROM _s_orders o
JOIN customer cu ON cu.code = o.CustomerID
LEFT JOIN customer_purchase_request cpr ON cpr.code = o.SourceCPRID AND cpr.customer_id = cu.id
LEFT JOIN _s_user cb ON cb.UserID = o.CreatedByUserID
LEFT JOIN app_user ua ON ua.username = cb.Username
ORDER BY o.OrderID;

INSERT INTO sales_order_item (order_id, line_no, product_id, quantity, unit_price, vat_rate)
SELECT so.id, 1,
       COALESCE(p.id, (SELECT id FROM product WHERE sku = 'LEGACY-UNKNOWN')),
       COALESCE(NULLIF(o.Quantity, 0), 1),
       ROUND(o.Bill / COALESCE(NULLIF(o.Quantity, 0), 1), 2),
       COALESCE(o.VatRate, 0)
FROM _s_orders o
JOIN sales_order so ON so.code = o.OrderID
LEFT JOIN product p ON p.sku = o.ProductID;

INSERT INTO migration_issue (source_table, source_key, severity, message)
SELECT 'orders', OrderID, 'FIXED', 'Đơn mất ProductID (sản phẩm đã bị xóa ở v1) — gán sản phẩm giữ chỗ LEGACY-UNKNOWN, giữ nguyên thành tiền'
FROM _s_orders WHERE ProductID IS NULL;

INSERT INTO migration_issue (source_table, source_key, severity, message)
SELECT 'orders', o.OrderID, 'FIXED',
       CONCAT('SourceCPRID ', o.SourceCPRID, ' thuộc khách hàng khác hoặc không tồn tại — đã gỡ liên kết CPR')
FROM _s_orders o JOIN sales_order so ON so.code = o.OrderID
WHERE o.SourceCPRID IS NOT NULL AND so.source_cpr_id IS NULL;

INSERT INTO migration_issue (source_table, source_key, severity, message)
SELECT 'orders', o.OrderID, 'FIXED', CONCAT('PaymentMethod "', o.PaymentMethod, '" không nhận diện được — đặt CASH')
FROM _s_orders o
WHERE o.PaymentMethod IS NULL OR o.PaymentMethod NOT IN ('Tiền mặt', 'Chuyển khoản', 'Ví điện tử');

-- Đối soát tiền: v2 tính lại line_net/VAT từ (qty × đơn giá đã làm tròn)
INSERT INTO migration_issue (source_table, source_key, severity, message)
SELECT 'orders', o.OrderID, 'INFO',
       CONCAT('Lệch tiền sau quy đổi: Bill v1=', o.Bill, ' / v2 line_net=', i.line_net,
              '; VAT v1=', COALESCE(o.VatAmount, 0), ' / v2=', i.vat_amount)
FROM _s_orders o JOIN sales_order so ON so.code = o.OrderID
JOIN sales_order_item i ON i.order_id = so.id
WHERE ABS(o.Bill - i.line_net) > 0.005 OR ABS(COALESCE(o.VatAmount, 0) - i.vat_amount) > 0.005;

-- ── C10. Hóa đơn (bất biến: chụp tổng tại thời điểm di trú) ────────────────
INSERT INTO sales_invoice (invoice_no, order_id, issue_date, status, subtotal, vat_total, grand_total)
SELECT o.InvoiceNumber, so.id, o.OrderDate,
       IF(o.Status IN ('Cancelled', 'Rejected'), 'Cancelled', 'Issued'),
       t.subtotal, t.vat_total, t.grand_total
FROM _s_orders o
JOIN _mig_invoice_rank k ON k.OrderID = o.OrderID AND k.rn = 1
JOIN sales_order so ON so.code = o.OrderID
JOIN v_sales_order_total t ON t.order_id = so.id;

INSERT INTO migration_issue (source_table, source_key, severity, message)
SELECT 'orders', OrderID, 'SKIPPED', CONCAT('Số hóa đơn ', InvoiceNumber, ' trùng với đơn khác — không tạo hóa đơn cho đơn này')
FROM _mig_invoice_rank WHERE rn > 1;

-- ── C11. Phiếu xuất kho dựng lại từ sổ kho v1 (mỗi đơn × kho một phiếu) ───
INSERT INTO sales_shipment (code, order_id, warehouse_id, shipped_at, shipped_by_user_id, note)
SELECT CONCAT('SHP-', t.ReferenceID, '-', t.WarehouseID), so.id, w.id,
       MIN(t.CreatedAt), MAX(ua.id), 'Dựng lại từ sổ kho v1'
FROM _s_inventory_transactions t
JOIN sales_order so ON so.code = t.ReferenceID
JOIN warehouse w ON w.code = t.WarehouseID
LEFT JOIN app_user ua ON ua.username = t.PerformedBy
WHERE t.TransactionType = 'SalesIssue' AND t.ReferenceType = 'Order'
GROUP BY t.ReferenceID, t.WarehouseID, so.id, w.id;

-- số lượng ròng = xuất - hoàn do hủy; chỉ ghi dòng có ròng > 0
INSERT INTO sales_shipment_item (shipment_id, order_id, order_item_id, quantity)
SELECT sh.id, sh.order_id, soi.id, n.net_qty
FROM (SELECT t.ReferenceID AS order_code, t.WarehouseID AS wh_code, t.ProductID AS sku,
             -SUM(CASE WHEN t.TransactionType IN ('SalesIssue', 'OrderCancel') THEN t.QuantityChange ELSE 0 END) AS net_qty
        FROM _s_inventory_transactions t
       WHERE t.ReferenceType = 'Order' AND t.TransactionType IN ('SalesIssue', 'OrderCancel')
       GROUP BY t.ReferenceID, t.WarehouseID, t.ProductID) n
JOIN sales_shipment sh ON sh.code = CONCAT('SHP-', n.order_code, '-', n.wh_code)
JOIN product p ON p.sku = n.sku
JOIN sales_order_item soi ON soi.order_id = sh.order_id AND soi.product_id = p.id
WHERE n.net_qty > 0;

-- ── C12. Trả hàng ──────────────────────────────────────────────────────────
INSERT INTO sales_return (code, order_id, status, refund_status, reason, reviewed_by_user_id, reviewed_at,
                          received_by_user_id, received_at, created_at)
SELECT r.ReturnID, so.id, r.Status,
       CASE WHEN r.Status <> 'Received' AND r.RefundStatus = 'Completed' THEN 'Pending'
            WHEN r.RefundStatus = 'Completed' THEN 'Refunded'
            WHEN r.RefundStatus = 'Pending' THEN 'Pending' ELSE 'None' END,
       r.Reason, ub.id,
       CASE WHEN r.Status IN ('Approved', 'Rejected', 'Received') THEN COALESCE(r.ReviewedAt, r.CreatedAt) ELSE r.ReviewedAt END,
       uc.id,
       CASE WHEN r.Status = 'Received' THEN COALESCE(r.ReceivedAt, r.ReviewedAt, r.CreatedAt) ELSE NULL END,
       COALESCE(r.CreatedAt, @mig_now)
FROM _s_return_orders r
JOIN sales_order so ON so.code = r.OriginalOrderID
LEFT JOIN app_user ub ON ub.username = r.ReviewedBy
LEFT JOIN app_user uc ON uc.username = r.ReceivedBy
ORDER BY r.ReturnID;

INSERT INTO sales_return_item (return_id, order_id, order_item_id, quantity, refund_amount)
SELECT sr.id, sr.order_id, soi.id, r.Quantity, r.RefundAmount
FROM _s_return_orders r
JOIN sales_return sr ON sr.code = r.ReturnID
JOIN product p ON p.sku = r.ProductID
JOIN sales_order_item soi ON soi.order_id = sr.order_id AND soi.product_id = p.id;

INSERT INTO migration_issue (source_table, source_key, severity, message)
SELECT 'return_orders', r.ReturnID, 'SKIPPED', 'Sản phẩm trả không khớp dòng nào của đơn gốc — phiếu trả được tạo nhưng không có dòng'
FROM _s_return_orders r JOIN sales_return sr ON sr.code = r.ReturnID
WHERE NOT EXISTS (SELECT 1 FROM sales_return_item i WHERE i.return_id = sr.id);

-- ── C13. Yêu cầu mua hàng nội bộ (PR) ──────────────────────────────────────
INSERT INTO purchase_requisition (code, warehouse_id, requested_by_user_id, status, reason,
                                  approved_by_user_id, approved_at, created_at)
SELECT p.PRID, w.id, COALESCE(ua.id, uc.id), p.Status, p.Reason, ub.id,
       CASE WHEN p.Status IN ('Approved', 'Converted') THEN COALESCE(p.ApprovedAt, p.CreatedAt) ELSE p.ApprovedAt END,
       COALESCE(p.CreatedAt, @mig_now)
FROM _s_purchase_requisitions p
LEFT JOIN warehouse w ON w.code = p.WarehouseID
LEFT JOIN app_user ua ON ua.username = p.RequestedBy
LEFT JOIN _s_user cu ON cu.UserID = p.CreatedByUserID
LEFT JOIN app_user uc ON uc.username = cu.Username
LEFT JOIN app_user ub ON ub.username = p.ApprovedBy
ORDER BY p.PRID;

INSERT INTO purchase_requisition_item (pr_id, line_no, product_id, quantity)
SELECT r.id, i.LineNo, p.id, i.Quantity
FROM _s_purchase_requisition_items i
JOIN purchase_requisition r ON r.code = i.PRID
JOIN product p ON p.sku = i.ProductID;

-- PR kiểu cũ: sản phẩm/số lượng nằm ngay ở header, chưa có dòng
INSERT INTO purchase_requisition_item (pr_id, line_no, product_id, quantity)
SELECT r.id, 1, p.id, h.Quantity
FROM _s_purchase_requisitions h
JOIN purchase_requisition r ON r.code = h.PRID
JOIN product p ON p.sku = h.ProductID
WHERE h.Quantity > 0 AND NOT EXISTS (SELECT 1 FROM purchase_requisition_item x WHERE x.pr_id = r.id);

INSERT INTO migration_issue (source_table, source_key, severity, message)
SELECT 'purchase_requisitions', h.PRID, 'FIXED', 'PR kiểu cũ (sản phẩm ở header) — đã tạo dòng hàng số 1'
FROM _s_purchase_requisitions h
WHERE h.ProductID IS NOT NULL AND NOT EXISTS (SELECT 1 FROM _s_purchase_requisition_items x WHERE x.PRID = h.PRID);

-- ── C14. Đơn mua hàng (PO) ─────────────────────────────────────────────────
INSERT INTO purchase_order (code, supplier_id, pr_id, warehouse_id, order_date, expected_date, status,
                            shipping_fee, note, sent_at, created_by_user_id, created_at)
SELECT p.POID, s.id, pr.id, w.id, p.OrderDate,
       CASE WHEN p.ExpectedDate < p.OrderDate THEN NULL ELSE p.ExpectedDate END,
       CASE p.Status WHEN 'Sent' THEN 'Ordered' WHEN 'Completed' THEN 'Received' ELSE p.Status END,
       COALESCE(p.ShippingFee, 0), p.Notes, p.SentAt, ua.id, COALESCE(p.CreatedAt, TIMESTAMP(p.OrderDate))
FROM _s_purchase_orders p
JOIN supplier s ON s.code = p.SupplierID
LEFT JOIN purchase_requisition pr ON pr.code = p.PRID
LEFT JOIN warehouse w ON w.code = p.WarehouseID
LEFT JOIN _s_user cu ON cu.UserID = p.CreatedByUserID
LEFT JOIN app_user ua ON ua.username = cu.Username
ORDER BY p.POID;

INSERT INTO migration_issue (source_table, source_key, severity, message)
SELECT 'purchase_orders', POID, 'FIXED', 'ExpectedDate sớm hơn OrderDate — đã bỏ ngày dự kiến'
FROM _s_purchase_orders WHERE ExpectedDate < OrderDate;

INSERT INTO purchase_order_item (po_id, line_no, product_id, quantity, unit_price, vat_rate)
SELECT po.id, i.LineNo, p.id, i.Quantity, i.UnitPrice, COALESCE(v.vat_rate, 0)
FROM _s_purchase_order_items i
JOIN purchase_order po ON po.code = i.POID
JOIN product p ON p.sku = i.ProductID
LEFT JOIN _mig_po_vat v ON v.po_code = i.POID;

-- PO kiểu cũ: sản phẩm/số lượng/giá ở header, chưa có dòng
INSERT INTO purchase_order_item (po_id, line_no, product_id, quantity, unit_price, vat_rate)
SELECT po.id, 1, p.id, h.Quantity, h.UnitPrice,
       LEAST(100, ROUND(100 * COALESCE(h.TaxAmount, 0) / NULLIF(h.TotalAmount, 0), 2))
FROM _s_purchase_orders h
JOIN purchase_order po ON po.code = h.POID
JOIN product p ON p.sku = h.ProductID
WHERE h.Quantity > 0 AND h.UnitPrice IS NOT NULL
  AND NOT EXISTS (SELECT 1 FROM purchase_order_item x WHERE x.po_id = po.id);

INSERT INTO migration_issue (source_table, source_key, severity, message)
SELECT 'purchase_orders', po.code, 'INFO', 'PO không có dòng hàng nào (v1 cũng không có) — giữ header'
FROM purchase_order po
WHERE NOT EXISTS (SELECT 1 FROM purchase_order_item x WHERE x.po_id = po.id);

-- v1: TotalAmount = tạm tính (chưa thuế, chưa phí vận chuyển)
INSERT INTO migration_issue (source_table, source_key, severity, message)
SELECT 'purchase_orders', h.POID, 'INFO',
       CONCAT('Lệch tạm tính: v1 TotalAmount=', h.TotalAmount, ' / v2 subtotal=', t.subtotal)
FROM _s_purchase_orders h JOIN purchase_order po ON po.code = h.POID
JOIN v_purchase_order_total t ON t.po_id = po.id
WHERE t.line_count > 0 AND ABS(h.TotalAmount - t.subtotal) > 0.005;

-- ── C15. Phiếu nhận hàng (GRN) ─────────────────────────────────────────────
INSERT INTO goods_receipt (code, po_id, warehouse_id, received_at, received_by_user_id, status, note)
SELECT g.GRNID, po.id, w.id, COALESCE(g.ReceivedAt, @mig_now), ua.id,
       IF(g.Status IN ('Posted', 'Reversed'), g.Status, 'Posted'), g.Notes
FROM _s_goods_receipt_notes g
JOIN purchase_order po ON po.code = g.POID
JOIN warehouse w ON w.code = g.WarehouseID
LEFT JOIN app_user ua ON ua.username = g.ReceivedBy
ORDER BY g.GRNID;

-- v1 chỉ lưu ProductID ở dòng nhận => nối về dòng PO có cùng sản phẩm (dòng nhỏ nhất)
INSERT INTO goods_receipt_item (grn_id, po_id, po_item_id, quantity)
SELECT gr.id, gr.po_id, pi.id, SUM(i.QuantityReceived)
FROM _s_goods_receipt_items i
JOIN goods_receipt gr ON gr.code = i.GRNID
JOIN product p ON p.sku = i.ProductID
JOIN purchase_order_item pi ON pi.po_id = gr.po_id AND pi.product_id = p.id
 AND pi.line_no = (SELECT MIN(x.line_no) FROM purchase_order_item x WHERE x.po_id = gr.po_id AND x.product_id = p.id)
GROUP BY gr.id, gr.po_id, pi.id;

INSERT INTO migration_issue (source_table, source_key, severity, message)
SELECT 'goods_receipt_items', CONCAT(i.GRNID, '#', i.LineNo), 'SKIPPED',
       CONCAT('Sản phẩm ', i.ProductID, ' không có trong PO của phiếu nhận — bỏ dòng (', i.QuantityReceived, ' đơn vị)')
FROM _s_goods_receipt_items i
JOIN goods_receipt gr ON gr.code = i.GRNID
LEFT JOIN product p ON p.sku = i.ProductID
LEFT JOIN purchase_order_item pi ON pi.po_id = gr.po_id AND pi.product_id = p.id
WHERE pi.id IS NULL;

-- ── C16. Kiểm kê ───────────────────────────────────────────────────────────
INSERT INTO stocktake_session (code, warehouse_id, status, created_by_user_id, completed_by_user_id,
                               created_at, completed_at)
SELECT s.SessionID, w.id, s.Status, ua.id, ub.id, COALESCE(s.CreatedAt, @mig_now),
       CASE WHEN s.Status = 'Completed' THEN COALESCE(s.CompletedAt, s.CreatedAt, @mig_now) ELSE NULL END
FROM _s_stocktake_sessions s
JOIN warehouse w ON w.code = s.WarehouseID
LEFT JOIN app_user ua ON ua.username = s.CreatedBy
LEFT JOIN app_user ub ON ub.username = s.CompletedBy
ORDER BY s.SessionID;

INSERT INTO migration_issue (source_table, source_key, severity, message)
SELECT 'stocktake_sessions', SessionID, 'FIXED', 'Phiên Completed thiếu CompletedAt — đã điền bằng CreatedAt'
FROM _s_stocktake_sessions WHERE Status = 'Completed' AND CompletedAt IS NULL;

INSERT INTO stocktake_item (session_id, product_id, system_qty, counted_qty)
SELECT ss.id, p.id, i.SystemQuantity, i.ActualQuantity
FROM _s_stocktake_items i
JOIN stocktake_session ss ON ss.code = i.SessionID
JOIN product p ON p.sku = i.ProductID;

-- ── C17. Sổ kho: dựng lại + số dư đầu kỳ + cộng dồn quantity_after ─────────
INSERT INTO _mig_move (ord, created_at, movement_type, warehouse_id, product_id, quantity_delta,
                       reference_type, reference_id, note, created_by_user_id)
SELECT 1, COALESCE(t.CreatedAt, @mig_now),
       CASE t.TransactionType
            WHEN 'GoodsReceipt' THEN 'GoodsReceipt'
            WHEN 'SalesIssue' THEN 'SalesIssue'
            WHEN 'CustomerReturn' THEN 'SalesReturn'
            WHEN 'OrderCancel' THEN 'IssueReversal'
            WHEN 'StocktakeAdjustment' THEN 'StocktakeAdjustment'
            ELSE 'ManualAdjustment' END,
       w.id, p.id, t.QuantityChange,
       CASE WHEN g.id IS NOT NULL THEN 'GoodsReceipt'
            WHEN sh.id IS NOT NULL THEN 'SalesShipment'
            WHEN o2.id IS NOT NULL THEN 'SalesOrder'
            WHEN sr.id IS NOT NULL THEN 'SalesReturn'
            WHEN ss.id IS NOT NULL THEN 'Stocktake' END,
       COALESCE(g.id, sh.id, o2.id, sr.id, ss.id),
       t.Notes, ua.id
FROM _s_inventory_transactions t
JOIN warehouse w ON w.code = t.WarehouseID
JOIN product p ON p.sku = t.ProductID
JOIN stock_balance b ON b.warehouse_id = w.id AND b.product_id = p.id
LEFT JOIN goods_receipt g ON g.code = t.ReferenceID AND t.ReferenceType = 'GRN'
LEFT JOIN sales_shipment sh ON sh.code = CONCAT('SHP-', t.ReferenceID, '-', t.WarehouseID)
       AND t.ReferenceType = 'Order' AND t.TransactionType = 'SalesIssue'
LEFT JOIN sales_order o2 ON o2.code = t.ReferenceID AND t.ReferenceType = 'Order' AND t.TransactionType <> 'SalesIssue'
LEFT JOIN sales_return sr ON sr.code = t.ReferenceID AND t.ReferenceType = 'Return'
LEFT JOIN stocktake_session ss ON ss.code = t.ReferenceID AND t.ReferenceType = 'Stocktake'
LEFT JOIN app_user ua ON ua.username = t.PerformedBy
WHERE t.QuantityChange <> 0;

INSERT INTO migration_issue (source_table, source_key, severity, message)
SELECT 'inventory_transactions', t.TransactionID, 'SKIPPED', 'Không có số dư tồn tương ứng (kho, sản phẩm) — bỏ dòng sổ kho'
FROM _s_inventory_transactions t
LEFT JOIN warehouse w ON w.code = t.WarehouseID
LEFT JOIN product p ON p.sku = t.ProductID
LEFT JOIN stock_balance b ON b.warehouse_id = w.id AND b.product_id = p.id
WHERE b.id IS NULL;

-- Số dư đầu kỳ = tồn hiện tại − tổng biến động đã ghi => sổ kho luôn khớp tồn
INSERT INTO _mig_move (ord, created_at, movement_type, warehouse_id, product_id, quantity_delta, note)
SELECT 0, COALESCE(DATE_SUB(m.first_at, INTERVAL 1 SECOND), @mig_now), 'OpeningBalance',
       b.warehouse_id, b.product_id, b.on_hand - COALESCE(m.ledger_sum, 0),
       'Số dư đầu kỳ khi di trú từ v1'
FROM stock_balance b
LEFT JOIN (SELECT warehouse_id, product_id, SUM(quantity_delta) AS ledger_sum, MIN(created_at) AS first_at
             FROM _mig_move GROUP BY warehouse_id, product_id) m
       ON m.warehouse_id = b.warehouse_id AND m.product_id = b.product_id
WHERE b.on_hand - COALESCE(m.ledger_sum, 0) <> 0;

INSERT INTO stock_movement (movement_type, warehouse_id, product_id, quantity_delta, quantity_after,
                            reference_type, reference_id, note, created_by_user_id, created_at)
SELECT movement_type, warehouse_id, product_id, quantity_delta,
       SUM(quantity_delta) OVER (PARTITION BY warehouse_id, product_id ORDER BY created_at, ord, seq),
       reference_type, reference_id, note, created_by_user_id, created_at
FROM _mig_move
ORDER BY created_at, ord, seq;

-- ── C18. Nhật ký kiểm toán ─────────────────────────────────────────────────
INSERT INTO audit_log (event_time, actor_username, actor_role, customer_id, action, entity_type, entity_id,
                       from_status, to_status, detail, ip_address, success)
SELECT a.EventTime, a.Actor, a.ActorRole, cu.id, a.Action, a.EntityType, a.EntityID,
       a.FromStatus, a.ToStatus, a.Detail, a.IPAddress, a.Success
FROM _s_audit_log a
LEFT JOIN _mig_org_map om ON om.org_id = a.OrganizationID
LEFT JOIN customer cu ON cu.code = om.customer_code
ORDER BY a.AuditID;

COMMIT;

-- ============================================================================
-- D. DỌN BẢNG TẠM (giữ lại migration_issue để tra cứu)
-- ============================================================================
DROP TABLE IF EXISTS _mig_move, _mig_invoice_rank, _mig_po_vat, _mig_po_price, _mig_product_vat,
                     _mig_sup_tax_rank, _mig_tax_rank, _mig_customer_src, _mig_org_map;
DROP TABLE IF EXISTS _s_customer, _s_organizations, _s_supplier, _s_product, _s_warehouse, _s_inventory,
                     _s_inventory_transactions, _s_user, _s_token_blacklist, _s_customer_purchase_requests,
                     _s_customer_purchase_request_items, _s_orders, _s_return_orders, _s_purchase_requisitions,
                     _s_purchase_requisition_items, _s_purchase_orders, _s_purchase_order_items,
                     _s_goods_receipt_notes, _s_goods_receipt_items, _s_stocktake_sessions, _s_stocktake_items,
                     _s_audit_log;
