CREATE TABLE IF NOT EXISTS bin_transfer (
    id                 BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    request_key        VARCHAR(64) NOT NULL,
    warehouse_id       BIGINT UNSIGNED NOT NULL,
    product_id         BIGINT UNSIGNED NOT NULL,
    from_location_id   BIGINT UNSIGNED NOT NULL,
    to_location_id     BIGINT UNSIGNED NOT NULL,
    quantity           INT NOT NULL,
    note               VARCHAR(255) NULL,
    created_by_user_id BIGINT UNSIGNED NULL,
    created_at         DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_transfer_key (request_key),
    CONSTRAINT fk_transfer_from    FOREIGN KEY (warehouse_id, from_location_id) REFERENCES warehouse_location (warehouse_id, id),
    CONSTRAINT fk_transfer_to      FOREIGN KEY (warehouse_id, to_location_id) REFERENCES warehouse_location (warehouse_id, id),
    CONSTRAINT fk_transfer_product FOREIGN KEY (product_id) REFERENCES product (id),
    CONSTRAINT transfer_qty_chk CHECK (quantity > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
