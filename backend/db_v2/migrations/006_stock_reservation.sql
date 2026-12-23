-- Giữ hàng theo dòng đơn và kho. stock_balance.reserved = tổng quantity các bản ghi Active.
CREATE TABLE IF NOT EXISTS stock_reservation (
    id                 BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    order_item_id      BIGINT UNSIGNED NOT NULL,
    warehouse_id       BIGINT UNSIGNED NOT NULL,
    product_id         BIGINT UNSIGNED NOT NULL,
    quantity           INT NOT NULL,
    status             VARCHAR(10) NOT NULL DEFAULT 'Active',
    created_at         DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    closed_at          DATETIME NULL,
    created_by_user_id BIGINT UNSIGNED NULL,
    PRIMARY KEY (id),
    KEY idx_resv_item (order_item_id, status),
    KEY idx_resv_balance (warehouse_id, product_id, status),
    CONSTRAINT fk_resv_item    FOREIGN KEY (order_item_id) REFERENCES sales_order_item (id),
    CONSTRAINT fk_resv_wh      FOREIGN KEY (warehouse_id)  REFERENCES warehouse (id),
    CONSTRAINT fk_resv_product FOREIGN KEY (product_id)    REFERENCES product (id),
    CONSTRAINT resv_qty_chk    CHECK (quantity > 0),
    CONSTRAINT resv_status_chk CHECK (status IN ('Active', 'Consumed', 'Released'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
