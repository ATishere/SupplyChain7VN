-- ============================================================================
--  Dữ liệu thử cho v1 — CỐ Ý chứa các lỗi dữ liệu thật mà migration phải xử lý.
--  Chạy trên DB `chainsync` SAU schema.sql + migration_b2b_v1.sql, CHỈ trên DB thử
--  (dùng ALTER ... ADD COLUMN IF NOT EXISTS của MariaDB).
--  Hash mật khẩu bên dưới là hash đã có sẵn trong schema.sql, không phải mật khẩu thật.
-- ============================================================================
USE chainsync;

-- Các đối tượng v1 do backend tự tạo khi khởi động (app.py: init_security_schema)
CREATE TABLE IF NOT EXISTS audit_log (
    AuditID BIGINT AUTO_INCREMENT PRIMARY KEY,
    EventTime DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    Actor VARCHAR(50) DEFAULT NULL, ActorRole VARCHAR(20) DEFAULT NULL,
    OrganizationID VARCHAR(20) DEFAULT NULL, Action VARCHAR(50) NOT NULL,
    EntityType VARCHAR(40) DEFAULT NULL, EntityID VARCHAR(40) DEFAULT NULL,
    FromStatus VARCHAR(30) DEFAULT NULL, ToStatus VARCHAR(30) DEFAULT NULL,
    Detail VARCHAR(500) DEFAULT NULL, IPAddress VARCHAR(45) DEFAULT NULL,
    Success TINYINT(1) NOT NULL DEFAULT 1
);
ALTER TABLE `user` ADD COLUMN IF NOT EXISTS PasswordChangedAt DATETIME NULL;
ALTER TABLE return_orders MODIFY RefundStatus VARCHAR(20) NOT NULL DEFAULT 'None';

-- v1 chỉ kiểm tra status cũ: nới CHECK để chứa trạng thái v1 thật (Sent, Completed...) đã có từ migration_b2b_v1.

-- ── Tổ chức / khách hàng ────────────────────────────────────────────────────
INSERT INTO organizations (OrganizationID, OrganizationCode, OrganizationName, TaxCode, OrganizationType, Address,
                           Representative, RepresentativePhone, RepresentativeEmail, Status) VALUES
('ORG001', 'ABC', 'Công ty TNHH ABC', '0301234567', 'OrganizationCustomer', '12 Lê Lợi, Quận 1, TP.HCM',
 'Nguyễn Văn An', '0912345678', 'an@abc.example', 'Active'),
('ORG002', 'XYZ', 'Công ty CP XYZ',  '0309999999', 'OrganizationCustomer', '99 Nguyễn Trãi, Hà Nội',
 'Lê Thị Xuân', '0911111111', 'xuan@xyz.example', 'Active');
UPDATE customer SET OrganizationID = 'ORG001' WHERE CustomerID = 'C001';
-- Trùng mã số thuế với C004 (v1 không có UNIQUE trên customer.TaxCode)
INSERT INTO customer (CustomerID, CustomerName, ContactNumber, Address, TaxCode, CustomerType)
VALUES ('C006', 'Phạm Dung (bản trùng)', '0938000000', 'TP.HCM', '0301234569', 'Business');

-- ── Người dùng ──────────────────────────────────────────────────────────────
INSERT INTO `user` (Username, PasswordHash, Role, CustomerID, OrganizationID, FullName, Position, Email, Status, PasswordChangedAt) VALUES
('an.nguyen', '$2b$12$z7waJAK0QAundU1xdXEVBeF/GujKv8aW6v1nHVYz71CC6nd/xTTOe', 'org_manager', NULL,   'ORG001', 'Nguyễn Văn An', 'Giám đốc mua hàng', 'an@abc.example', 'Active', '2026-03-01 09:00:00'),
('binh.tran', '$2b$12$z7waJAK0QAundU1xdXEVBeF/GujKv8aW6v1nHVYz71CC6nd/xTTOe', 'org_staff',   'C001', 'ORG001', 'Trần Thị Bình', 'Nhân viên mua hàng', NULL, 'Active', NULL),
('ghost',     '$2b$12$z7waJAK0QAundU1xdXEVBeF/GujKv8aW6v1nHVYz71CC6nd/xTTOe', 'org_staff',   NULL,   NULL,     'Không gắn tổ chức', NULL, NULL, 'Active', NULL);
INSERT INTO token_blacklist (jti) VALUES ('jti-test-0001'), ('jti-test-0002');

-- ── CPR ─────────────────────────────────────────────────────────────────────
SET @u_an = (SELECT UserID FROM `user` WHERE Username = 'an.nguyen');
SET @u_binh = (SELECT UserID FROM `user` WHERE Username = 'binh.tran');
INSERT INTO customer_purchase_requests (CPRID, OrganizationID, CustomerID, RequestedByUserID, RequestedByName, Status, Note,
                                        TotalEstimated, ApprovedByName, ApprovedAt, ConvertedAt) VALUES
('CPR001', 'ORG001', 'C001', @u_binh, 'Trần Thị Bình', 'Submitted', 'Cần gấp',   3000000.00, NULL, NULL, NULL),
-- Converted nhưng thiếu ApprovedAt/ConvertedAt (dữ liệu cũ) -> migration phải điền
('CPR002', 'ORG001', 'C001', @u_binh, 'Trần Thị Bình', 'Converted', 'Đơn quý 4', 5000000.00, 'an.nguyen', NULL, NULL),
('CPR003', 'ORG001', 'C001', @u_binh, 'Trần Thị Bình', 'Approved',  NULL,         1500000.00, 'an.nguyen', '2026-05-05 10:00:00', NULL);
INSERT INTO customer_purchase_request_items (CPRID, LineNo, ProductID, Quantity, UnitPrice) VALUES
('CPR001', 1, 'P003', 200, 15000.00),
('CPR002', 1, 'P003',  10, 15000.00),
('CPR002', 2, 'P004',   2, 1500000.00),
('CPR003', 1, 'P004',   1, 1500000.00);

-- ── Đơn bán bổ sung (ngoài 12 đơn mẫu trong schema.sql) ─────────────────────
INSERT INTO orders (OrderID, OrderDate, Bill, CustomerID, Status, ProductID, Quantity, InvoiceNumber, VatRate, VatAmount,
                    PaymentMethod, OrganizationID, SourceCPRID, WarehouseID, CreatedByUserID) VALUES
-- mất ProductID (sản phẩm đã bị xóa ở v1 do ON DELETE SET NULL)
('ORD013', '2026-11-10', 3000000.00, 'C002', 'Pending',   NULL,   3, NULL,        10.00,  300000.00, 'Tiền mặt',     NULL,     NULL,     NULL,   NULL),
('ORD014', '2026-11-12',  150000.00, 'C001', 'Completed', 'P003', 10, 'HD-ORD014', 10.00,   15000.00, 'Chuyển khoản', 'ORG001', 'CPR002', 'W001', @u_binh),
('ORD015', '2026-11-12', 3000000.00, 'C001', 'Completed', 'P004',  2, 'HD-ORD015', 10.00,  300000.00, 'Chuyển khoản', 'ORG001', 'CPR002', 'W001', @u_binh),
-- CPR của khách khác (vi phạm FK kép ở v2) -> source_cpr_id phải bị gỡ + ghi issue
('ORD016', '2026-11-15', 1500000.00, 'C002', 'Pending',   'P004',  1, NULL,        10.00,  150000.00, 'Chuyển khoản', NULL,     'CPR003', NULL,   NULL),
-- VAT 8% và đơn giá không chia hết (33.335 * 3)
('ORD017', '2026-11-20',  100005.00, 'C003', 'Accepted',  'P006',  3, 'HD-ORD017',  8.00,    8000.40, 'Ví điện tử',   NULL,     NULL,     NULL,   NULL),
('ORD018', '2026-11-21',  600000.00, 'C005', 'Cancelled', 'P006',  5, NULL,        10.00,   60000.00, 'Tiền mặt',     NULL,     NULL,     NULL,   NULL);

-- ── Tồn kho & sổ kho ────────────────────────────────────────────────────────
-- dòng tồn trùng (P001, W001): v1 cho phép, v2 phải gộp
INSERT INTO inventory (InventoryID, QuantityAvailable, ProductID, WarehouseID) VALUES ('I013', 5, 'P001', 'W001');

INSERT INTO purchase_requisitions (PRID, ProductID, Quantity, RequestedBy, Status, Reason, WarehouseID, ApprovedBy, ApprovedAt) VALUES
-- người duyệt = người yêu cầu (vi phạm tách nhiệm) -> chỉ hiện ở v_sod_violations
('PR001', 'P001', 50, 'admin', 'Approved', 'Bổ sung kho HCM', 'W001', 'admin', '2026-02-01 08:00:00'),
('PR002', 'P003', 500, 'admin', 'Pending_Approval', NULL, 'W003', NULL, NULL);
-- PR001 đã được backfill vào items lúc migrate b2b? (không: bảng items rỗng) -> PR001 có items, PR002 chỉ có cột header
INSERT INTO purchase_requisition_items (PRID, LineNo, ProductID, Quantity) VALUES ('PR001', 1, 'P001', 50);

INSERT INTO purchase_orders (POID, PRID, SupplierID, ProductID, Quantity, UnitPrice, TotalAmount, Status, OrderDate,
                             ExpectedDate, WarehouseID, TaxAmount, ShippingFee, Notes, SentAt, CompletedAt) VALUES
('PO001', 'PR001', 'S002', NULL, NULL, NULL, 1250000.00, 'Sent',      '2026-02-02', '2026-02-10', 'W001', 125000.00, 20000.00, 'Giao giờ hành chính', '2026-02-02 09:00:00', NULL),
('PO002', NULL,   'S005', NULL, NULL, NULL,   300000.00, 'Completed', '2026-03-01', '2026-03-08', 'W001',  30000.00,     0.00, NULL, '2026-03-01 09:00:00', '2026-03-07 15:00:00'),
('PO003', NULL,   'S001', NULL, NULL, NULL,        0.00, 'Draft',     '2026-03-05', NULL,         NULL,        0.00,     0.00, 'PO rỗng, không có dòng', NULL, NULL),
-- ExpectedDate < OrderDate -> migration phải bỏ ngày sai
('PO004', NULL,   'S003', NULL, NULL, NULL,   120000.00, 'Ordered',   '2026-04-10', '2026-04-01', 'W003',      0.00,     0.00, NULL, NULL, NULL);
INSERT INTO purchase_order_items (POID, LineNo, ProductID, Quantity, UnitPrice, LineTotal, ReceivedQuantity) VALUES
('PO001', 1, 'P001', 100, 12500.00, 1250000.00, 0),
('PO002', 1, 'P003',  20, 15000.00,  300000.00, 20),
('PO004', 1, 'P006',   1, 120000.00, 120000.00, 0);

INSERT INTO goods_receipt_notes (GRNID, POID, WarehouseID, ReceivedBy, ReceivedAt, Notes, Status) VALUES
('GRN001', 'PO002', 'W001', 'admin', '2026-03-07 15:00:00', 'Đủ hàng', 'Posted');
INSERT INTO goods_receipt_items (GRNID, LineNo, ProductID, QuantityReceived) VALUES
('GRN001', 1, 'P003', 20),
('GRN001', 2, 'P002',  5);   -- sản phẩm không thuộc PO -> SKIPPED

INSERT INTO return_orders (ReturnID, OriginalOrderID, ProductID, Quantity, Reason, Status, RefundAmount,
                           ReviewedBy, ReviewedAt, ReceivedBy, ReceivedAt, RefundStatus, OrganizationID) VALUES
('RTN001', 'ORD001', 'P001', 1, 'Hàng lỗi', 'Received', 13750000.00, 'admin', NULL, 'admin', NULL, 'Completed', NULL),
('RTN002', 'ORD002', 'P002', 10, 'Sai quy cách', 'Pending', 0.00, NULL, NULL, NULL, NULL, 'None', NULL);

INSERT INTO stocktake_sessions (SessionID, WarehouseID, CreatedBy, Status, CompletedBy, CompletedAt) VALUES
('ST001', 'W001', 'admin', 'Completed', 'admin', NULL),   -- Completed nhưng thiếu CompletedAt
('ST002', 'W002', 'admin', 'Draft', NULL, NULL);
INSERT INTO stocktake_items (SessionID, ProductID, SystemQuantity, ActualQuantity, Difference) VALUES
('ST001', 'P001', 100, 98, -2),
('ST001', 'P004', 350, 350, 0),
('ST002', 'P001', 40, NULL, NULL);

INSERT INTO inventory_adjustments (AdjustmentID, InventoryID, OldQuantity, NewQuantity, Reason) VALUES
('ADJ001', 'I003', 7990, 8000, 'Điều chỉnh tay');

-- Sổ kho v1. Cố ý KHÔNG đủ để giải thích toàn bộ số dư -> migration phải sinh OpeningBalance
INSERT INTO inventory_transactions (TransactionID, InventoryID, ProductID, WarehouseID, TransactionType, QuantityChange,
        QuantityBefore, QuantityAfter, ReferenceType, ReferenceID, Notes, PerformedBy, CreatedAt) VALUES
('TXN001', 'I001', 'P001', 'W001', 'GoodsReceipt',      100,   20,  120, 'GRN',        'GRN001', 'Nhận hàng', 'admin', '2026-01-05 08:00:00'),
('TXN002', 'I001', 'P001', 'W001', 'SalesIssue',         -2,  120,  118, 'Order',      'ORD001', 'Xuất kho cho đơn ORD001', 'admin', '2026-01-15 10:00:00'),
-- ORD005 xuất từ HAI kho -> hai phiếu xuất
('TXN003', 'I011', 'P005', 'W001', 'SalesIssue',        -20,  220,  200, 'Order',      'ORD005', 'Xuất kho cho đơn ORD005', 'admin', '2026-05-22 09:00:00'),
('TXN004', 'I005', 'P005', 'W004', 'SalesIssue',        -30,  530,  500, 'Order',      'ORD005', 'Xuất kho cho đơn ORD005', 'admin', '2026-05-22 09:00:01'),
('TXN005', 'I001', 'P001', 'W001', 'CustomerReturn',      1,  118,  119, 'Return',     'RTN001', 'Hoàn hàng từ đơn ORD001', 'admin', '2026-02-20 10:00:00'),
('TXN006', 'I006', 'P006', 'W003', 'SalesIssue',         -5,  805,  800, 'Order',      'ORD018', 'Xuất kho cho đơn ORD018', 'admin', '2026-11-21 08:00:00'),
('TXN007', 'I006', 'P006', 'W003', 'OrderCancel',         5,  800,  805, 'Order',      'ORD018', 'Hoàn kho do hủy đơn ORD018', 'admin', '2026-11-21 09:00:00'),
('TXN008', 'I003', 'P003', 'W003', 'ManualAdjustment',   10, 7990, 8000, 'Adjustment', 'ADJ001', 'Điều chỉnh tay', 'admin', '2026-06-01 09:00:00'),
('TXN009', 'I001', 'P001', 'W001', 'StocktakeAdjustment',-2,  119,  117, 'Stocktake',  'ST001',  'Điều chỉnh theo kiểm kê', 'admin', '2026-04-01 09:00:00');

INSERT INTO audit_log (EventTime, Actor, ActorRole, OrganizationID, Action, EntityType, EntityID, FromStatus, ToStatus, Detail, IPAddress, Success) VALUES
('2026-01-15 10:00:00.123', 'admin',     'admin',       NULL,     'ORDER_STATUS_CHANGED', 'order', 'ORD001', 'Pending', 'Accepted', NULL, '203.0.113.7', 1),
('2026-03-01 09:00:00.000', 'an.nguyen', 'org_manager', 'ORG001', 'CPR_APPROVED',         'cpr',   'CPR002', 'Submitted', 'Approved', NULL, '203.0.113.8', 1),
('2026-03-02 09:00:00.000', 'unknown_x', NULL,          NULL,     'LOGIN_FAILED',         NULL,    NULL,     NULL, NULL, 'sai mật khẩu', '198.51.100.9', 0);
