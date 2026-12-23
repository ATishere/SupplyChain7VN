-- Trao thầu: khóa chính theo RFQ => mỗi RFQ tối đa một lần trao và một đơn mua.
CREATE TABLE IF NOT EXISTS rfq_award (
    rfq_id             BIGINT UNSIGNED NOT NULL,
    quote_id           BIGINT UNSIGNED NOT NULL,
    po_id              BIGINT UNSIGNED NOT NULL,
    reason             VARCHAR(255) NOT NULL,
    awarded_by_user_id BIGINT UNSIGNED NULL,
    awarded_at         DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (rfq_id),
    UNIQUE KEY uq_award_quote (quote_id),
    UNIQUE KEY uq_award_po (po_id),
    CONSTRAINT fk_award_rfq FOREIGN KEY (rfq_id) REFERENCES rfq (id),
    CONSTRAINT fk_award_quote FOREIGN KEY (quote_id) REFERENCES quote (id),
    CONSTRAINT fk_award_po FOREIGN KEY (po_id) REFERENCES purchase_order (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
