CREATE TABLE IF NOT EXISTS rfq_item (
    id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    rfq_id      BIGINT UNSIGNED NOT NULL,
    line_no     SMALLINT UNSIGNED NOT NULL,
    product_id  BIGINT UNSIGNED NOT NULL,
    quantity    INT NOT NULL,
    needed_date DATE NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_rfqi_line (rfq_id, line_no),
    UNIQUE KEY uq_rfqi_product (rfq_id, product_id),
    CONSTRAINT fk_rfqi_rfq FOREIGN KEY (rfq_id) REFERENCES rfq (id) ON DELETE CASCADE,
    CONSTRAINT fk_rfqi_product FOREIGN KEY (product_id) REFERENCES product (id),
    CONSTRAINT rfqi_qty_chk CHECK (quantity > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
