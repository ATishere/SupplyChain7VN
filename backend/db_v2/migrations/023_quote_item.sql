CREATE TABLE IF NOT EXISTS quote_item (
    quote_id     BIGINT UNSIGNED NOT NULL,
    rfq_item_id  BIGINT UNSIGNED NOT NULL,
    unit_price   DECIMAL(18,2) NOT NULL,
    vat_rate     DECIMAL(5,2) NOT NULL,
    min_quantity INT NOT NULL DEFAULT 0,
    PRIMARY KEY (quote_id, rfq_item_id),
    CONSTRAINT fk_qi_quote FOREIGN KEY (quote_id) REFERENCES quote (id) ON DELETE CASCADE,
    CONSTRAINT fk_qi_item FOREIGN KEY (rfq_item_id) REFERENCES rfq_item (id) ON DELETE CASCADE,
    CONSTRAINT qi_price_chk CHECK (unit_price > 0),
    CONSTRAINT qi_vat_chk CHECK (vat_rate >= 0 AND vat_rate <= 100),
    CONSTRAINT qi_min_chk CHECK (min_quantity >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
