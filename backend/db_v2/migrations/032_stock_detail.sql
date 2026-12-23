-- Chi tiết tồn theo vị trí; lot_id = 0 là chưa có lô. Tổng theo (kho, sản phẩm) = stock_balance.on_hand.
CREATE TABLE IF NOT EXISTS stock_detail (
    warehouse_id BIGINT UNSIGNED NOT NULL,
    product_id   BIGINT UNSIGNED NOT NULL,
    location_id  BIGINT UNSIGNED NOT NULL,
    lot_id       BIGINT UNSIGNED NOT NULL DEFAULT 0,
    quantity     INT NOT NULL,
    PRIMARY KEY (warehouse_id, product_id, location_id, lot_id),
    KEY idx_detail_product (product_id),
    CONSTRAINT fk_detail_loc     FOREIGN KEY (warehouse_id, location_id) REFERENCES warehouse_location (warehouse_id, id),
    CONSTRAINT fk_detail_product FOREIGN KEY (product_id) REFERENCES product (id),
    CONSTRAINT detail_qty_chk CHECK (quantity > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
