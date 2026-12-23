-- Lô (serial là lô một đơn vị, mã = số serial).
CREATE TABLE IF NOT EXISTS lot (
    id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    product_id  BIGINT UNSIGNED NOT NULL,
    code        VARCHAR(64) NOT NULL,
    expiry_date DATE NULL,
    created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_lot_code (product_id, code),
    CONSTRAINT fk_lot_product FOREIGN KEY (product_id) REFERENCES product (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
