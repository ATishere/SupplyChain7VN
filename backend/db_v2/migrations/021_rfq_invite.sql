CREATE TABLE IF NOT EXISTS rfq_invite (
    rfq_id      BIGINT UNSIGNED NOT NULL,
    supplier_id BIGINT UNSIGNED NOT NULL,
    PRIMARY KEY (rfq_id, supplier_id),
    KEY idx_rfqv_supplier (supplier_id),
    CONSTRAINT fk_rfqv_rfq FOREIGN KEY (rfq_id) REFERENCES rfq (id) ON DELETE CASCADE,
    CONSTRAINT fk_rfqv_supplier FOREIGN KEY (supplier_id) REFERENCES supplier (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
