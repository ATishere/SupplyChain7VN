-- ============================================================================
--  SupplyChain7VN — DATABASE SCHEMA v2
--  Đích: MySQL 8.0+ (Aiven) — đã chạy thử thêm trên MariaDB 10.11.
--  Chạy:  mysql -h <host> -P <port> -u <user> -p < schema_v2.sql
--  Chỉ dùng cú pháp chạy được trên cả hai engine (không trigger, không
--  DELIMITER, không thủ tục) để tương thích quyền hạn của DB cloud.
--  Tài liệu thiết kế: docs/DB_V2_DESIGN.md
-- ============================================================================
--  QUY ƯỚC
--   * Khóa chính: id BIGINT UNSIGNED AUTO_INCREMENT (nội bộ, không đổi).
--     Mã chứng từ hiển thị cho người dùng nằm ở cột `code` (UNIQUE):
--       SO-2026-000123, PO-2026-000045 ... ; chứng từ di trú giữ mã cũ (ORD001).
--   * Tiền: DECIMAL(18,2). Tỷ lệ %: DECIMAL(5,2). Số lượng: INT.
--   * Tổng tiền KHÔNG lưu ở header (tránh lệch) — tính từ dòng hàng qua view v_*.
--     Ngoại lệ có chủ đích: sales_invoice (hóa đơn đã phát hành phải bất biến).
--   * Dữ liệu gốc (customer, supplier, product, warehouse, app_user) xóa MỀM
--     bằng deleted_at; mọi FK đều RESTRICT, chỉ dòng hàng (item) CASCADE theo header.
--   * Ràng buộc nghiệp vụ nằm ở DB (CHECK / UNIQUE / FK kép), không chỉ ở app.
-- ============================================================================

CREATE DATABASE IF NOT EXISTS supplychain7vn
    DEFAULT CHARACTER SET utf8mb4 DEFAULT COLLATE utf8mb4_unicode_ci;
USE supplychain7vn;

SET FOREIGN_KEY_CHECKS = 0;

-- ============================================================================
-- 1. THAM CHIẾU (lookup)
-- ============================================================================
CREATE TABLE role (
    code          VARCHAR(20)  NOT NULL,
    account_type  VARCHAR(10)  NOT NULL,
    name          VARCHAR(60)  NOT NULL,
    PRIMARY KEY (code),
    UNIQUE KEY uq_role_type (code, account_type),
    CONSTRAINT role_type_chk CHECK (account_type IN ('internal', 'customer'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Vai trò. account_type quyết định tài khoản thuộc nội bộ hay khách hàng.';

CREATE TABLE tax_rate (
    id           BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    code         VARCHAR(20)  NOT NULL,
    rate         DECIMAL(5,2) NOT NULL,
    description  VARCHAR(100) DEFAULT NULL,
    is_active    TINYINT(1)   NOT NULL DEFAULT 1,
    PRIMARY KEY (id),
    UNIQUE KEY uq_tax_rate_code (code),
    CONSTRAINT tax_rate_range_chk CHECK (rate >= 0 AND rate <= 100)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Thuế suất GTGT. Sản phẩm trỏ vào đây thay vì hardcode 10% trong code.';

CREATE TABLE unit_of_measure (
    id    BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    code  VARCHAR(20) NOT NULL,
    name  VARCHAR(50) NOT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_uom_code (code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE product_category (
    id         BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    name       VARCHAR(80) NOT NULL,
    parent_id  BIGINT UNSIGNED DEFAULT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_category_name (name),
    CONSTRAINT fk_category_parent FOREIGN KEY (parent_id) REFERENCES product_category (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Cây danh mục. DB không cấm vòng lặp cha-con (CHECK không dùng được với cột AUTO_INCREMENT): app kiểm tra.';

CREATE TABLE payment_method (
    code  VARCHAR(20) NOT NULL,
    name  VARCHAR(60) NOT NULL,
    PRIMARY KEY (code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE doc_sequence (
    doc_type    VARCHAR(10)  NOT NULL,
    doc_year    SMALLINT     NOT NULL,
    next_value  INT UNSIGNED NOT NULL DEFAULT 1,
    PRIMARY KEY (doc_type, doc_year)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Bộ đếm mã chứng từ theo loại + năm. Cấp mã: UPDATE ... SET next_value=LAST_INSERT_ID(next_value+1).';

-- ============================================================================
-- 2. ĐỐI TÁC & TÀI KHOẢN
-- ============================================================================
-- customer = tài khoản thương mại (cũng là "tenant" phía mua). Gộp customer + organizations
-- của v1 (quan hệ 1-1 cưỡng ép bằng UNIQUE) thành một thực thể.
CREATE TABLE customer (
    id                    BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    code                  VARCHAR(30)  NOT NULL,
    name                  VARCHAR(150) NOT NULL,
    customer_type         VARCHAR(12)  NOT NULL DEFAULT 'Individual',
    tax_code              VARCHAR(20)  DEFAULT NULL,
    phone                 VARCHAR(20)  DEFAULT NULL,
    email                 VARCHAR(100) DEFAULT NULL,
    address               VARCHAR(255) DEFAULT NULL,
    representative_name   VARCHAR(100) DEFAULT NULL,
    representative_phone  VARCHAR(20)  DEFAULT NULL,
    representative_email  VARCHAR(100) DEFAULT NULL,
    status                VARCHAR(10)  NOT NULL DEFAULT 'Active',
    created_at            DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at            DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    deleted_at            DATETIME     DEFAULT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_customer_code (code),
    UNIQUE KEY uq_customer_tax (tax_code),
    CONSTRAINT customer_type_chk   CHECK (customer_type IN ('Individual', 'Business')),
    CONSTRAINT customer_status_chk CHECK (status IN ('Active', 'Inactive'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE supplier (
    id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    code        VARCHAR(30)  NOT NULL,
    name        VARCHAR(150) NOT NULL,
    tax_code    VARCHAR(20)  DEFAULT NULL,
    phone       VARCHAR(20)  DEFAULT NULL,
    email       VARCHAR(100) DEFAULT NULL,
    address     VARCHAR(255) DEFAULT NULL,
    rating      TINYINT UNSIGNED NOT NULL DEFAULT 5,
    status      VARCHAR(10)  NOT NULL DEFAULT 'Active',
    created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    deleted_at  DATETIME     DEFAULT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_supplier_code (code),
    UNIQUE KEY uq_supplier_tax (tax_code),
    UNIQUE KEY uq_supplier_email (email),
    CONSTRAINT supplier_rating_chk CHECK (rating BETWEEN 1 AND 5),
    CONSTRAINT supplier_status_chk CHECK (status IN ('Active', 'Inactive'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Tỷ lệ giao đúng hạn KHÔNG lưu cứng: tính từ PO/GRN qua v_supplier_performance.';

-- Tài khoản: account_type + role được ràng buộc BẰNG FK KÉP tới role(code, account_type),
-- và (account_type='internal') <=> (customer_id IS NULL).
CREATE TABLE app_user (
    id                 BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    username           VARCHAR(50)  NOT NULL,
    password_hash      VARCHAR(100) NOT NULL,
    account_type       VARCHAR(10)  NOT NULL,
    role_code          VARCHAR(20)  NOT NULL,
    customer_id        BIGINT UNSIGNED DEFAULT NULL,
    full_name          VARCHAR(100) DEFAULT NULL,
    position_title     VARCHAR(50)  DEFAULT NULL,
    email              VARCHAR(100) DEFAULT NULL,
    status             VARCHAR(10)  NOT NULL DEFAULT 'Active',
    password_changed_at DATETIME    DEFAULT NULL,
    created_at         DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at         DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    deleted_at         DATETIME     DEFAULT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_user_username (username),
    KEY idx_user_customer (customer_id),
    CONSTRAINT fk_user_role     FOREIGN KEY (role_code, account_type) REFERENCES role (code, account_type),
    CONSTRAINT fk_user_customer FOREIGN KEY (customer_id) REFERENCES customer (id),
    CONSTRAINT user_status_chk  CHECK (status IN ('Active', 'Locked', 'Disabled')),
    CONSTRAINT user_tenant_chk  CHECK ((account_type = 'internal') = (customer_id IS NULL))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Không bao giờ DELETE vật lý: các chứng từ tham chiếu người tạo/duyệt.';

CREATE TABLE revoked_token (
    jti         VARCHAR(64) NOT NULL,
    revoked_at  DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at  DATETIME    DEFAULT NULL,
    PRIMARY KEY (jti),
    KEY idx_revoked_expires (expires_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='JWT bị thu hồi. expires_at cho phép dọn định kỳ các token đã hết hạn.';

-- ============================================================================
-- 3. DANH MỤC HÀNG HÓA & KHO
-- ============================================================================
CREATE TABLE product (
    id             BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    sku            VARCHAR(30)  NOT NULL,
    name           VARCHAR(150) NOT NULL,
    category_id    BIGINT UNSIGNED DEFAULT NULL,
    uom_id         BIGINT UNSIGNED NOT NULL,
    tax_rate_id    BIGINT UNSIGNED NOT NULL,
    origin_country VARCHAR(50)  DEFAULT NULL,
    list_price     DECIMAL(18,2) NOT NULL,
    reorder_level  INT          NOT NULL DEFAULT 50,
    status         VARCHAR(15)  NOT NULL DEFAULT 'Active',
    created_at     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    deleted_at     DATETIME     DEFAULT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_product_sku (sku),
    KEY idx_product_category (category_id),
    CONSTRAINT fk_product_category FOREIGN KEY (category_id) REFERENCES product_category (id),
    CONSTRAINT fk_product_uom      FOREIGN KEY (uom_id)      REFERENCES unit_of_measure (id),
    CONSTRAINT fk_product_tax      FOREIGN KEY (tax_rate_id) REFERENCES tax_rate (id),
    CONSTRAINT product_price_chk   CHECK (list_price >= 0),
    CONSTRAINT product_reorder_chk CHECK (reorder_level >= 0),
    CONSTRAINT product_status_chk  CHECK (status IN ('Active', 'Discontinued'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='list_price chỉ là giá niêm yết; đơn hàng luôn lưu giá chốt tại thời điểm bán.';

-- Nhiều nhà cung cấp cho một sản phẩm (v1 chỉ cho 1 NCC/sản phẩm).
CREATE TABLE supplier_product (
    supplier_id   BIGINT UNSIGNED NOT NULL,
    product_id    BIGINT UNSIGNED NOT NULL,
    supplier_sku  VARCHAR(40)   DEFAULT NULL,
    unit_cost     DECIMAL(18,2) DEFAULT NULL,
    lead_time_days SMALLINT UNSIGNED DEFAULT NULL,
    is_preferred  TINYINT(1)    NOT NULL DEFAULT 0,
    -- mỗi sản phẩm tối đa MỘT nhà cung cấp ưu tiên (UNIQUE bỏ qua NULL)
    preferred_product_id BIGINT UNSIGNED
        GENERATED ALWAYS AS (IF(is_preferred = 1, product_id, NULL)) STORED,
    PRIMARY KEY (supplier_id, product_id),
    UNIQUE KEY uq_one_preferred_supplier (preferred_product_id),
    KEY idx_sp_product (product_id),
    CONSTRAINT fk_sp_supplier FOREIGN KEY (supplier_id) REFERENCES supplier (id),
    CONSTRAINT fk_sp_product  FOREIGN KEY (product_id)  REFERENCES product (id),
    CONSTRAINT sp_cost_chk    CHECK (unit_cost IS NULL OR unit_cost >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE warehouse (
    id              BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    code            VARCHAR(30)  NOT NULL,
    name            VARCHAR(100) NOT NULL,
    address         VARCHAR(255) DEFAULT NULL,
    province_code   VARCHAR(10)  DEFAULT NULL,
    capacity_units  INT          NOT NULL,
    status          VARCHAR(10)  NOT NULL DEFAULT 'Active',
    created_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    deleted_at      DATETIME     DEFAULT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_warehouse_code (code),
    CONSTRAINT warehouse_cap_chk    CHECK (capacity_units > 0),
    CONSTRAINT warehouse_status_chk CHECK (status IN ('Active', 'Inactive'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Số dư tồn kho: UNIQUE (kho, sản phẩm) — v1 cho phép trùng dòng nên có thể lệch tồn.
CREATE TABLE stock_balance (
    id            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    warehouse_id  BIGINT UNSIGNED NOT NULL,
    product_id    BIGINT UNSIGNED NOT NULL,
    on_hand       INT NOT NULL DEFAULT 0,
    reserved      INT NOT NULL DEFAULT 0,
    available     INT GENERATED ALWAYS AS (on_hand - reserved) STORED,
    updated_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_balance_wh_product (warehouse_id, product_id),
    KEY idx_balance_product (product_id),
    CONSTRAINT fk_balance_wh      FOREIGN KEY (warehouse_id) REFERENCES warehouse (id),
    CONSTRAINT fk_balance_product FOREIGN KEY (product_id)   REFERENCES product (id),
    CONSTRAINT balance_onhand_chk   CHECK (on_hand >= 0),
    CONSTRAINT balance_reserved_chk CHECK (reserved >= 0 AND reserved <= on_hand)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Số dư là bản chiếu của stock_movement; đối soát bằng v_stock_reconciliation.';

-- Sổ kho: nguồn sự thật duy nhất. Chỉ INSERT (thu hồi quyền UPDATE/DELETE ở mức DB user).
-- Thay thế cả inventory_transactions lẫn inventory_adjustments của v1 (hai bảng ghi trùng nhau:
-- mọi lần điều chỉnh trong code v1 đều ghi cả hai nơi; lý do điều chỉnh nằm ở cột note).
CREATE TABLE stock_movement (
    id                 BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    movement_type      VARCHAR(25)  NOT NULL,
    warehouse_id       BIGINT UNSIGNED NOT NULL,
    product_id         BIGINT UNSIGNED NOT NULL,
    quantity_delta     INT NOT NULL,
    quantity_after     INT NOT NULL,
    reference_type     VARCHAR(20)  DEFAULT NULL,
    reference_id       BIGINT UNSIGNED DEFAULT NULL,
    note               VARCHAR(255) DEFAULT NULL,
    created_by_user_id BIGINT UNSIGNED DEFAULT NULL,
    created_at         DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    KEY idx_move_product (product_id, created_at),
    KEY idx_move_wh_product (warehouse_id, product_id, id),
    KEY idx_move_ref (reference_type, reference_id),
    CONSTRAINT fk_move_wh      FOREIGN KEY (warehouse_id) REFERENCES warehouse (id),
    CONSTRAINT fk_move_product FOREIGN KEY (product_id)   REFERENCES product (id),
    CONSTRAINT fk_move_user    FOREIGN KEY (created_by_user_id) REFERENCES app_user (id),
    CONSTRAINT move_type_chk CHECK (movement_type IN
        ('OpeningBalance', 'GoodsReceipt', 'SalesIssue', 'SalesReturn', 'IssueReversal',
         'StocktakeAdjustment', 'ManualAdjustment')),
    CONSTRAINT move_ref_type_chk CHECK (reference_type IS NULL OR reference_type IN
        ('GoodsReceipt', 'SalesShipment', 'SalesOrder', 'SalesReturn', 'Stocktake')),
    CONSTRAINT move_ref_pair_chk CHECK ((reference_type IS NULL) = (reference_id IS NULL)),
    CONSTRAINT move_delta_chk CHECK (quantity_delta <> 0),
    CONSTRAINT move_after_chk CHECK (quantity_after >= 0),
    -- hướng của biến động phải khớp loại nghiệp vụ
    CONSTRAINT move_sign_chk CHECK (
        (movement_type IN ('GoodsReceipt', 'SalesReturn', 'IssueReversal') AND quantity_delta > 0)
        OR (movement_type = 'SalesIssue' AND quantity_delta < 0)
        OR movement_type IN ('OpeningBalance', 'StocktakeAdjustment', 'ManualAdjustment'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ============================================================================
-- 4. BÁN HÀNG: CPR -> SO -> Shipment -> Invoice -> Payment ; Return
-- ============================================================================
CREATE TABLE customer_purchase_request (
    id                  BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    code                VARCHAR(30) NOT NULL,
    customer_id         BIGINT UNSIGNED NOT NULL,
    requested_by_user_id BIGINT UNSIGNED DEFAULT NULL,
    status              VARCHAR(12) NOT NULL DEFAULT 'Draft',
    note                VARCHAR(500) DEFAULT NULL,
    reject_reason       VARCHAR(255) DEFAULT NULL,
    approved_by_user_id BIGINT UNSIGNED DEFAULT NULL,
    approved_at         DATETIME DEFAULT NULL,
    converted_at        DATETIME DEFAULT NULL,
    created_at          DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at          DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_cpr_code (code),
    UNIQUE KEY uq_cpr_id_customer (id, customer_id),   -- đích của FK kép từ sales_order
    KEY idx_cpr_customer (customer_id, status),
    CONSTRAINT fk_cpr_customer FOREIGN KEY (customer_id) REFERENCES customer (id),
    CONSTRAINT fk_cpr_req_user FOREIGN KEY (requested_by_user_id) REFERENCES app_user (id),
    CONSTRAINT fk_cpr_app_user FOREIGN KEY (approved_by_user_id)  REFERENCES app_user (id),
    CONSTRAINT cpr_status_chk CHECK (status IN
        ('Draft', 'Submitted', 'Approved', 'Rejected', 'Converted', 'Cancelled')),
    CONSTRAINT cpr_approved_chk  CHECK (status NOT IN ('Approved', 'Converted') OR approved_at IS NOT NULL),
    CONSTRAINT cpr_converted_chk CHECK ((status = 'Converted') = (converted_at IS NOT NULL))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE customer_purchase_request_item (
    id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    cpr_id      BIGINT UNSIGNED NOT NULL,
    line_no     SMALLINT UNSIGNED NOT NULL,
    product_id  BIGINT UNSIGNED NOT NULL,
    quantity    INT NOT NULL,
    est_unit_price DECIMAL(18,2) NOT NULL DEFAULT 0.00,
    est_line_amount DECIMAL(18,2) GENERATED ALWAYS AS (ROUND(quantity * est_unit_price, 2)) STORED,
    PRIMARY KEY (id),
    UNIQUE KEY uq_cpri_line (cpr_id, line_no),
    KEY idx_cpri_product (product_id),
    CONSTRAINT fk_cpri_cpr     FOREIGN KEY (cpr_id)     REFERENCES customer_purchase_request (id) ON DELETE CASCADE,
    CONSTRAINT fk_cpri_product FOREIGN KEY (product_id) REFERENCES product (id),
    CONSTRAINT cpri_qty_chk   CHECK (quantity > 0),
    CONSTRAINT cpri_price_chk CHECK (est_unit_price >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Đơn bán: header + nhiều dòng (v1 chỉ 1 sản phẩm/đơn, Bill lưu cứng).
CREATE TABLE sales_order (
    id                 BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    code               VARCHAR(30) NOT NULL,
    customer_id        BIGINT UNSIGNED NOT NULL,
    source_cpr_id      BIGINT UNSIGNED DEFAULT NULL,
    order_date         DATE NOT NULL,
    status             VARCHAR(12) NOT NULL DEFAULT 'Pending',
    payment_method_code VARCHAR(20) NOT NULL,
    created_by_user_id BIGINT UNSIGNED DEFAULT NULL,
    note               VARCHAR(255) DEFAULT NULL,
    created_at         DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at         DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_so_code (code),
    KEY idx_so_customer (customer_id, status),
    KEY idx_so_date (order_date),
    KEY idx_so_cpr (source_cpr_id),
    -- đơn sinh từ CPR thì CPR phải cùng khách hàng (không thể lẫn tenant)
    CONSTRAINT fk_so_cpr      FOREIGN KEY (source_cpr_id, customer_id)
                              REFERENCES customer_purchase_request (id, customer_id),
    CONSTRAINT fk_so_customer FOREIGN KEY (customer_id) REFERENCES customer (id),
    CONSTRAINT fk_so_payment  FOREIGN KEY (payment_method_code) REFERENCES payment_method (code),
    CONSTRAINT fk_so_user     FOREIGN KEY (created_by_user_id) REFERENCES app_user (id),
    CONSTRAINT so_status_chk CHECK (status IN
        ('Pending', 'Accepted', 'Processing', 'Completed', 'Rejected', 'Cancelled'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Công thức tiền (khớp backend): line_net = ROUND(qty*unit_price,2);
-- vat_amount = ROUND(line_net*vat_rate/100,2); line_total = line_net + vat_amount.
CREATE TABLE sales_order_item (
    id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    order_id    BIGINT UNSIGNED NOT NULL,
    line_no     SMALLINT UNSIGNED NOT NULL,
    product_id  BIGINT UNSIGNED NOT NULL,
    quantity    INT NOT NULL,
    unit_price  DECIMAL(18,2) NOT NULL,
    vat_rate    DECIMAL(5,2)  NOT NULL,
    line_net    DECIMAL(18,2) GENERATED ALWAYS AS (ROUND(quantity * unit_price, 2)) STORED,
    vat_amount  DECIMAL(18,2) GENERATED ALWAYS AS (ROUND(line_net * vat_rate / 100, 2)) STORED,
    line_total  DECIMAL(18,2) GENERATED ALWAYS AS (line_net + vat_amount) STORED,
    PRIMARY KEY (id),
    UNIQUE KEY uq_soi_line (order_id, line_no),
    UNIQUE KEY uq_soi_order_id (order_id, id),          -- đích FK kép (shipment/return)
    KEY idx_soi_product (product_id),
    CONSTRAINT fk_soi_order   FOREIGN KEY (order_id)   REFERENCES sales_order (id) ON DELETE CASCADE,
    CONSTRAINT fk_soi_product FOREIGN KEY (product_id) REFERENCES product (id),
    CONSTRAINT soi_qty_chk   CHECK (quantity > 0),
    CONSTRAINT soi_price_chk CHECK (unit_price >= 0),
    CONSTRAINT soi_vat_chk   CHECK (vat_rate >= 0 AND vat_rate <= 100)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Phiếu xuất kho: một đơn có thể xuất từ nhiều kho (v1 trừ kho "tự do" rồi chỉ ghi vào sổ).
CREATE TABLE sales_shipment (
    id            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    code          VARCHAR(30) NOT NULL,
    order_id      BIGINT UNSIGNED NOT NULL,
    warehouse_id  BIGINT UNSIGNED NOT NULL,
    shipped_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    shipped_by_user_id BIGINT UNSIGNED DEFAULT NULL,
    note          VARCHAR(255) DEFAULT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_ship_code (code),
    UNIQUE KEY uq_ship_id_order (id, order_id),
    KEY idx_ship_order (order_id),
    KEY idx_ship_wh (warehouse_id),
    CONSTRAINT fk_ship_order FOREIGN KEY (order_id)     REFERENCES sales_order (id),
    CONSTRAINT fk_ship_wh    FOREIGN KEY (warehouse_id) REFERENCES warehouse (id),
    CONSTRAINT fk_ship_user  FOREIGN KEY (shipped_by_user_id) REFERENCES app_user (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE sales_shipment_item (
    shipment_id   BIGINT UNSIGNED NOT NULL,
    order_id      BIGINT UNSIGNED NOT NULL,
    order_item_id BIGINT UNSIGNED NOT NULL,
    quantity      INT NOT NULL,
    PRIMARY KEY (shipment_id, order_item_id),
    KEY idx_shipi_item (order_id, order_item_id),
    -- dòng xuất phải thuộc ĐÚNG đơn của phiếu xuất
    CONSTRAINT fk_shipi_ship FOREIGN KEY (shipment_id, order_id)
        REFERENCES sales_shipment (id, order_id) ON DELETE CASCADE,
    CONSTRAINT fk_shipi_item FOREIGN KEY (order_id, order_item_id)
        REFERENCES sales_order_item (order_id, id),
    CONSTRAINT shipi_qty_chk CHECK (quantity > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Hóa đơn bán: lưu tổng tại thời điểm phát hành (bất biến theo luật hóa đơn),
-- đây là chỗ duy nhất có tổng tiền lưu cứng.
CREATE TABLE sales_invoice (
    id            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    invoice_no    VARCHAR(30) NOT NULL,
    order_id      BIGINT UNSIGNED NOT NULL,
    issue_date    DATE NOT NULL,
    status        VARCHAR(10) NOT NULL DEFAULT 'Issued',
    subtotal      DECIMAL(18,2) NOT NULL,
    vat_total     DECIMAL(18,2) NOT NULL,
    grand_total   DECIMAL(18,2) NOT NULL,
    created_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_invoice_no (invoice_no),
    UNIQUE KEY uq_invoice_order (order_id),            -- 1 đơn = 1 hóa đơn (mở rộng xuất từng phần: bỏ khóa này)
    CONSTRAINT fk_invoice_order FOREIGN KEY (order_id) REFERENCES sales_order (id),
    CONSTRAINT invoice_status_chk CHECK (status IN ('Issued', 'Cancelled')),
    CONSTRAINT invoice_amount_chk CHECK (subtotal >= 0 AND vat_total >= 0 AND grand_total = subtotal + vat_total)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE payment (
    id             BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    invoice_id     BIGINT UNSIGNED NOT NULL,
    method_code    VARCHAR(20) NOT NULL,
    amount         DECIMAL(18,2) NOT NULL,
    paid_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    reference_no   VARCHAR(60) DEFAULT NULL,
    status         VARCHAR(10) NOT NULL DEFAULT 'Completed',
    recorded_by_user_id BIGINT UNSIGNED DEFAULT NULL,
    PRIMARY KEY (id),
    KEY idx_payment_invoice (invoice_id),
    CONSTRAINT fk_payment_invoice FOREIGN KEY (invoice_id)  REFERENCES sales_invoice (id),
    CONSTRAINT fk_payment_method  FOREIGN KEY (method_code) REFERENCES payment_method (code),
    CONSTRAINT fk_payment_user    FOREIGN KEY (recorded_by_user_id) REFERENCES app_user (id),
    CONSTRAINT payment_amount_chk CHECK (amount > 0),
    CONSTRAINT payment_status_chk CHECK (status IN ('Completed', 'Void'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE sales_return (
    id               BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    code             VARCHAR(30) NOT NULL,
    order_id         BIGINT UNSIGNED NOT NULL,
    status           VARCHAR(10) NOT NULL DEFAULT 'Pending',
    refund_status    VARCHAR(10) NOT NULL DEFAULT 'None',
    reason           VARCHAR(255) NOT NULL,
    created_by_user_id BIGINT UNSIGNED DEFAULT NULL,
    reviewed_by_user_id BIGINT UNSIGNED DEFAULT NULL,
    reviewed_at      DATETIME DEFAULT NULL,
    received_by_user_id BIGINT UNSIGNED DEFAULT NULL,
    received_at      DATETIME DEFAULT NULL,
    created_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_return_code (code),
    UNIQUE KEY uq_return_id_order (id, order_id),
    KEY idx_return_order (order_id),
    CONSTRAINT fk_return_order  FOREIGN KEY (order_id) REFERENCES sales_order (id),
    CONSTRAINT fk_return_creator FOREIGN KEY (created_by_user_id)  REFERENCES app_user (id),
    CONSTRAINT fk_return_review  FOREIGN KEY (reviewed_by_user_id) REFERENCES app_user (id),
    CONSTRAINT fk_return_recv    FOREIGN KEY (received_by_user_id) REFERENCES app_user (id),
    CONSTRAINT return_status_chk CHECK (status IN ('Pending', 'Approved', 'Rejected', 'Received', 'Cancelled')),
    CONSTRAINT return_refund_chk CHECK (refund_status IN ('None', 'Pending', 'Refunded')),
    CONSTRAINT return_reviewed_chk CHECK (status NOT IN ('Approved', 'Rejected', 'Received') OR reviewed_at IS NOT NULL),
    CONSTRAINT return_received_chk CHECK ((status = 'Received') = (received_at IS NOT NULL)),
    CONSTRAINT return_refund_state_chk CHECK (refund_status <> 'Refunded' OR status = 'Received')
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE sales_return_item (
    return_id      BIGINT UNSIGNED NOT NULL,
    order_id       BIGINT UNSIGNED NOT NULL,
    order_item_id  BIGINT UNSIGNED NOT NULL,
    quantity       INT NOT NULL,
    refund_amount  DECIMAL(18,2) NOT NULL DEFAULT 0.00,
    PRIMARY KEY (return_id, order_item_id),
    KEY idx_reti_item (order_id, order_item_id),
    CONSTRAINT fk_reti_return FOREIGN KEY (return_id, order_id)
        REFERENCES sales_return (id, order_id) ON DELETE CASCADE,
    CONSTRAINT fk_reti_item FOREIGN KEY (order_id, order_item_id)
        REFERENCES sales_order_item (order_id, id),
    CONSTRAINT reti_qty_chk    CHECK (quantity > 0),
    CONSTRAINT reti_refund_chk CHECK (refund_amount >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Tổng SL trả của một dòng đơn không được vượt SL đã bán: kiểm bằng v_over_returned.';

-- ============================================================================
-- 5. MUA HÀNG: PR -> PO -> GRN
-- ============================================================================
CREATE TABLE purchase_requisition (
    id                  BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    code                VARCHAR(30) NOT NULL,
    warehouse_id        BIGINT UNSIGNED DEFAULT NULL,
    requested_by_user_id BIGINT UNSIGNED DEFAULT NULL,
    status              VARCHAR(18) NOT NULL DEFAULT 'Draft',
    reason              VARCHAR(255) DEFAULT NULL,
    approved_by_user_id BIGINT UNSIGNED DEFAULT NULL,
    approved_at         DATETIME DEFAULT NULL,
    created_at          DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at          DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_pr_code (code),
    KEY idx_pr_status (status),
    CONSTRAINT fk_pr_wh       FOREIGN KEY (warehouse_id) REFERENCES warehouse (id),
    CONSTRAINT fk_pr_req_user FOREIGN KEY (requested_by_user_id) REFERENCES app_user (id),
    CONSTRAINT fk_pr_app_user FOREIGN KEY (approved_by_user_id)  REFERENCES app_user (id),
    CONSTRAINT pr_status_chk CHECK (status IN
        ('Draft', 'Pending_Approval', 'Approved', 'Rejected', 'Converted', 'Cancelled')),
    CONSTRAINT pr_approved_chk CHECK (status NOT IN ('Approved', 'Converted') OR approved_at IS NOT NULL)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Tách nhiệm vụ (người duyệt <> người yêu cầu) kiểm bằng v_sod_violations.';

CREATE TABLE purchase_requisition_item (
    id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    pr_id       BIGINT UNSIGNED NOT NULL,
    line_no     SMALLINT UNSIGNED NOT NULL,
    product_id  BIGINT UNSIGNED NOT NULL,
    quantity    INT NOT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_pri_line (pr_id, line_no),
    KEY idx_pri_product (product_id),
    CONSTRAINT fk_pri_pr      FOREIGN KEY (pr_id)      REFERENCES purchase_requisition (id) ON DELETE CASCADE,
    CONSTRAINT fk_pri_product FOREIGN KEY (product_id) REFERENCES product (id),
    CONSTRAINT pri_qty_chk CHECK (quantity > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE purchase_order (
    id                 BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    code               VARCHAR(30) NOT NULL,
    supplier_id        BIGINT UNSIGNED NOT NULL,
    pr_id              BIGINT UNSIGNED DEFAULT NULL,
    warehouse_id       BIGINT UNSIGNED DEFAULT NULL,
    order_date         DATE NOT NULL,
    expected_date      DATE DEFAULT NULL,
    status             VARCHAR(20) NOT NULL DEFAULT 'Draft',
    shipping_fee       DECIMAL(18,2) NOT NULL DEFAULT 0.00,
    note               VARCHAR(255) DEFAULT NULL,
    sent_at            DATETIME DEFAULT NULL,
    created_by_user_id BIGINT UNSIGNED DEFAULT NULL,
    created_at         DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at         DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_po_code (code),
    KEY idx_po_supplier (supplier_id, status),
    KEY idx_po_pr (pr_id),
    CONSTRAINT fk_po_supplier FOREIGN KEY (supplier_id) REFERENCES supplier (id),
    CONSTRAINT fk_po_pr       FOREIGN KEY (pr_id)       REFERENCES purchase_requisition (id),
    CONSTRAINT fk_po_wh       FOREIGN KEY (warehouse_id) REFERENCES warehouse (id),
    CONSTRAINT fk_po_user     FOREIGN KEY (created_by_user_id) REFERENCES app_user (id),
    CONSTRAINT po_status_chk CHECK (status IN
        ('Draft', 'Ordered', 'Partially_Received', 'Received', 'Cancelled')),
    CONSTRAINT po_shipping_chk CHECK (shipping_fee >= 0),
    CONSTRAINT po_dates_chk CHECK (expected_date IS NULL OR expected_date >= order_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE purchase_order_item (
    id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    po_id       BIGINT UNSIGNED NOT NULL,
    line_no     SMALLINT UNSIGNED NOT NULL,
    product_id  BIGINT UNSIGNED NOT NULL,
    quantity    INT NOT NULL,
    unit_price  DECIMAL(18,2) NOT NULL,
    vat_rate    DECIMAL(5,2)  NOT NULL DEFAULT 0.00,
    line_net    DECIMAL(18,2) GENERATED ALWAYS AS (ROUND(quantity * unit_price, 2)) STORED,
    vat_amount  DECIMAL(18,2) GENERATED ALWAYS AS (ROUND(line_net * vat_rate / 100, 2)) STORED,
    line_total  DECIMAL(18,2) GENERATED ALWAYS AS (line_net + vat_amount) STORED,
    PRIMARY KEY (id),
    UNIQUE KEY uq_poi_line (po_id, line_no),
    UNIQUE KEY uq_poi_po_id (po_id, id),
    KEY idx_poi_product (product_id),
    CONSTRAINT fk_poi_po      FOREIGN KEY (po_id)      REFERENCES purchase_order (id) ON DELETE CASCADE,
    CONSTRAINT fk_poi_product FOREIGN KEY (product_id) REFERENCES product (id),
    CONSTRAINT poi_qty_chk   CHECK (quantity > 0),
    CONSTRAINT poi_price_chk CHECK (unit_price >= 0),
    CONSTRAINT poi_vat_chk   CHECK (vat_rate >= 0 AND vat_rate <= 100)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='SL đã nhận KHÔNG lưu ở đây (v1 lưu ReceivedQuantity gây lệch): xem v_po_item_received.';

CREATE TABLE goods_receipt (
    id                  BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    code                VARCHAR(30) NOT NULL,
    po_id               BIGINT UNSIGNED NOT NULL,
    warehouse_id        BIGINT UNSIGNED NOT NULL,
    received_at         DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    received_by_user_id BIGINT UNSIGNED DEFAULT NULL,
    status              VARCHAR(10) NOT NULL DEFAULT 'Posted',
    note                VARCHAR(255) DEFAULT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_grn_code (code),
    UNIQUE KEY uq_grn_id_po (id, po_id),
    KEY idx_grn_po (po_id),
    CONSTRAINT fk_grn_po   FOREIGN KEY (po_id)        REFERENCES purchase_order (id),
    CONSTRAINT fk_grn_wh   FOREIGN KEY (warehouse_id) REFERENCES warehouse (id),
    CONSTRAINT fk_grn_user FOREIGN KEY (received_by_user_id) REFERENCES app_user (id),
    CONSTRAINT grn_status_chk CHECK (status IN ('Posted', 'Reversed'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE goods_receipt_item (
    id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    grn_id      BIGINT UNSIGNED NOT NULL,
    po_id       BIGINT UNSIGNED NOT NULL,
    po_item_id  BIGINT UNSIGNED NOT NULL,
    quantity    INT NOT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_gri_item (grn_id, po_item_id),
    KEY idx_gri_poitem (po_id, po_item_id),
    -- dòng nhận phải thuộc đúng PO của phiếu nhận (v1 chỉ lưu ProductID, không nối được dòng PO)
    CONSTRAINT fk_gri_grn FOREIGN KEY (grn_id, po_id)
        REFERENCES goods_receipt (id, po_id) ON DELETE CASCADE,
    CONSTRAINT fk_gri_poitem FOREIGN KEY (po_id, po_item_id)
        REFERENCES purchase_order_item (po_id, id),
    CONSTRAINT gri_qty_chk CHECK (quantity > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ============================================================================
-- 6. KIỂM KÊ
-- ============================================================================
CREATE TABLE stocktake_session (
    id            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    code          VARCHAR(30) NOT NULL,
    warehouse_id  BIGINT UNSIGNED NOT NULL,
    status        VARCHAR(12) NOT NULL DEFAULT 'Draft',
    created_by_user_id   BIGINT UNSIGNED DEFAULT NULL,
    completed_by_user_id BIGINT UNSIGNED DEFAULT NULL,
    created_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at  DATETIME DEFAULT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_stk_code (code),
    KEY idx_stk_wh (warehouse_id, status),
    CONSTRAINT fk_stk_wh      FOREIGN KEY (warehouse_id) REFERENCES warehouse (id),
    CONSTRAINT fk_stk_creator FOREIGN KEY (created_by_user_id)   REFERENCES app_user (id),
    CONSTRAINT fk_stk_closer  FOREIGN KEY (completed_by_user_id) REFERENCES app_user (id),
    CONSTRAINT stk_status_chk CHECK (status IN ('Draft', 'In_Progress', 'Completed')),
    CONSTRAINT stk_completed_chk CHECK ((status = 'Completed') = (completed_at IS NOT NULL))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE stocktake_item (
    session_id   BIGINT UNSIGNED NOT NULL,
    product_id   BIGINT UNSIGNED NOT NULL,
    system_qty   INT NOT NULL,
    counted_qty  INT DEFAULT NULL,
    difference   INT GENERATED ALWAYS AS (counted_qty - system_qty) STORED,
    PRIMARY KEY (session_id, product_id),
    KEY idx_stki_product (product_id),
    CONSTRAINT fk_stki_session FOREIGN KEY (session_id) REFERENCES stocktake_session (id) ON DELETE CASCADE,
    CONSTRAINT fk_stki_product FOREIGN KEY (product_id) REFERENCES product (id),
    CONSTRAINT stki_system_chk  CHECK (system_qty >= 0),
    CONSTRAINT stki_counted_chk CHECK (counted_qty IS NULL OR counted_qty >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='difference là cột tính toán — v1 lưu Difference riêng nên có thể lệch.';

-- ============================================================================
-- 7. NHẬT KÝ KIỂM TOÁN (chỉ INSERT)
-- ============================================================================
CREATE TABLE audit_log (
    id           BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    event_time   DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    actor_username VARCHAR(50)  DEFAULT NULL,
    actor_role   VARCHAR(20)  DEFAULT NULL,
    customer_id  BIGINT UNSIGNED DEFAULT NULL,
    action       VARCHAR(50)  NOT NULL,
    entity_type  VARCHAR(40)  DEFAULT NULL,
    entity_id    VARCHAR(40)  DEFAULT NULL,
    from_status  VARCHAR(30)  DEFAULT NULL,
    to_status    VARCHAR(30)  DEFAULT NULL,
    detail       VARCHAR(500) DEFAULT NULL,
    ip_address   VARCHAR(45)  DEFAULT NULL,
    success      TINYINT(1)   NOT NULL DEFAULT 1,
    PRIMARY KEY (id),
    KEY idx_audit_entity (entity_type, entity_id),
    KEY idx_audit_actor (actor_username, event_time),
    KEY idx_audit_time (event_time),
    KEY idx_audit_customer (customer_id, event_time)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Không FK có chủ đích: log phải sống sót khi bản ghi gốc bị vô hiệu/xóa, và ghi cả đăng nhập sai.';

-- Bảng ghi lại dòng không di trú được / phải sửa khi chuyển từ v1 (xem migrate_v1_to_v2.sql)
CREATE TABLE migration_issue (
    id           BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    source_table VARCHAR(60)  NOT NULL,
    source_key   VARCHAR(80)  NOT NULL,
    severity     VARCHAR(10)  NOT NULL,
    message      VARCHAR(300) NOT NULL,
    created_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    CONSTRAINT mi_severity_chk CHECK (severity IN ('INFO', 'FIXED', 'SKIPPED'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

SET FOREIGN_KEY_CHECKS = 1;

-- ============================================================================
-- 8. DỮ LIỆU THAM CHIẾU CẤU TRÚC
-- ============================================================================
INSERT INTO role (code, account_type, name) VALUES
    ('admin',       'internal', 'Quản trị hệ thống'),
    ('org_manager', 'customer', 'Quản lý tổ chức khách hàng'),
    ('org_staff',   'customer', 'Nhân viên tổ chức khách hàng'),
    ('customer',    'customer', 'Khách hàng cá nhân');

INSERT INTO tax_rate (code, rate, description) VALUES
    ('VAT0',  0.00,  'Không chịu thuế / 0%'),
    ('VAT5',  5.00,  'Thuế suất 5%'),
    ('VAT8',  8.00,  'Thuế suất 8%'),
    ('VAT10', 10.00, 'Thuế suất 10%');

INSERT INTO payment_method (code, name) VALUES
    ('CASH',          'Tiền mặt'),
    ('BANK_TRANSFER', 'Chuyển khoản'),
    ('EWALLET',       'Ví điện tử');

-- ============================================================================
-- 9. VIEW — số liệu dẫn xuất (thay cho cột lưu cứng dễ lệch)
-- ============================================================================
CREATE VIEW v_sales_order_total AS
SELECT o.id AS order_id, o.code AS order_code, o.customer_id, o.status,
       COUNT(i.id)                       AS line_count,
       COALESCE(SUM(i.line_net), 0)      AS subtotal,
       COALESCE(SUM(i.vat_amount), 0)    AS vat_total,
       COALESCE(SUM(i.line_total), 0)    AS grand_total
FROM sales_order o
LEFT JOIN sales_order_item i ON i.order_id = o.id
GROUP BY o.id, o.code, o.customer_id, o.status;

CREATE VIEW v_cpr_total AS
SELECT c.id AS cpr_id, c.code, c.customer_id, c.status,
       COUNT(i.id) AS line_count,
       COALESCE(SUM(i.est_line_amount), 0) AS total_estimated
FROM customer_purchase_request c
LEFT JOIN customer_purchase_request_item i ON i.cpr_id = c.id
GROUP BY c.id, c.code, c.customer_id, c.status;

CREATE VIEW v_purchase_order_total AS
SELECT p.id AS po_id, p.code, p.supplier_id, p.status,
       COUNT(i.id)                    AS line_count,
       COALESCE(SUM(i.line_net), 0)   AS subtotal,
       COALESCE(SUM(i.vat_amount), 0) AS vat_total,
       p.shipping_fee,
       COALESCE(SUM(i.line_total), 0) + p.shipping_fee AS grand_total
FROM purchase_order p
LEFT JOIN purchase_order_item i ON i.po_id = p.id
GROUP BY p.id, p.code, p.supplier_id, p.status, p.shipping_fee;

CREATE VIEW v_po_item_received AS
SELECT i.id AS po_item_id, i.po_id, i.product_id, i.quantity AS ordered_qty,
       COALESCE(SUM(CASE WHEN g.status = 'Posted' THEN r.quantity END), 0) AS received_qty,
       i.quantity - COALESCE(SUM(CASE WHEN g.status = 'Posted' THEN r.quantity END), 0) AS outstanding_qty
FROM purchase_order_item i
LEFT JOIN goods_receipt_item r ON r.po_item_id = i.id
LEFT JOIN goods_receipt g ON g.id = r.grn_id
GROUP BY i.id, i.po_id, i.product_id, i.quantity;

CREATE VIEW v_so_item_fulfilment AS
SELECT i.id AS order_item_id, i.order_id, i.product_id, i.quantity AS ordered_qty,
       (SELECT COALESCE(SUM(s.quantity), 0) FROM sales_shipment_item s
         WHERE s.order_item_id = i.id) AS shipped_qty,
       (SELECT COALESCE(SUM(ri.quantity), 0)
          FROM sales_return_item ri JOIN sales_return r ON r.id = ri.return_id
         WHERE ri.order_item_id = i.id AND r.status IN ('Pending', 'Approved', 'Received')) AS returned_qty
FROM sales_order_item i;

CREATE VIEW v_invoice_balance AS
SELECT v.id AS invoice_id, v.invoice_no, v.order_id, v.grand_total,
       COALESCE(SUM(CASE WHEN p.status = 'Completed' THEN p.amount END), 0) AS paid_amount,
       v.grand_total - COALESCE(SUM(CASE WHEN p.status = 'Completed' THEN p.amount END), 0) AS outstanding
FROM sales_invoice v
LEFT JOIN payment p ON p.invoice_id = v.id
WHERE v.status = 'Issued'
GROUP BY v.id, v.invoice_no, v.order_id, v.grand_total;

-- Đối soát: số dư phải bằng tổng biến động trên sổ kho
CREATE VIEW v_stock_reconciliation AS
SELECT b.warehouse_id, b.product_id, b.on_hand,
       COALESCE(m.ledger_sum, 0) AS ledger_sum,
       b.on_hand - COALESCE(m.ledger_sum, 0) AS drift
FROM stock_balance b
LEFT JOIN (SELECT warehouse_id, product_id, SUM(quantity_delta) AS ledger_sum
             FROM stock_movement GROUP BY warehouse_id, product_id) m
       ON m.warehouse_id = b.warehouse_id AND m.product_id = b.product_id;

CREATE VIEW v_supplier_performance AS
SELECT s.id AS supplier_id, s.code, s.name,
       COUNT(f.po_id) AS pos_received,
       SUM(CASE WHEN f.first_received <= f.expected_date THEN 1 ELSE 0 END) AS pos_on_time,
       ROUND(100 * SUM(CASE WHEN f.first_received <= f.expected_date THEN 1 ELSE 0 END)
             / NULLIF(COUNT(f.po_id), 0), 2) AS on_time_rate
FROM supplier s
LEFT JOIN (SELECT p.supplier_id, p.id AS po_id, p.expected_date,
                  MIN(DATE(g.received_at)) AS first_received
             FROM purchase_order p
             JOIN goods_receipt g ON g.po_id = p.id AND g.status = 'Posted'
            WHERE p.expected_date IS NOT NULL
            GROUP BY p.supplier_id, p.id, p.expected_date) f ON f.supplier_id = s.id
GROUP BY s.id, s.code, s.name;

-- Các view "thanh tra": phải rỗng nếu dữ liệu sạch
CREATE VIEW v_over_received AS
SELECT * FROM v_po_item_received WHERE received_qty > ordered_qty;

CREATE VIEW v_over_returned AS
SELECT * FROM v_so_item_fulfilment WHERE returned_qty > ordered_qty;

CREATE VIEW v_over_shipped AS
SELECT * FROM v_so_item_fulfilment WHERE shipped_qty > ordered_qty;

CREATE VIEW v_sod_violations AS
SELECT 'PurchaseRequisition' AS doc_type, id AS doc_id, code
  FROM purchase_requisition
 WHERE approved_by_user_id IS NOT NULL AND approved_by_user_id = requested_by_user_id
UNION ALL
SELECT 'CustomerPurchaseRequest', id, code
  FROM customer_purchase_request
 WHERE approved_by_user_id IS NOT NULL AND approved_by_user_id = requested_by_user_id;
