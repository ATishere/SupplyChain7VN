-- Phản hồi của nhà cung cấp trên đơn mua (chỉ thêm).
CREATE TABLE IF NOT EXISTS po_supplier_response (
    id               BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    po_id            BIGINT UNSIGNED NOT NULL,
    kind             VARCHAR(12) NOT NULL,
    line_no          SMALLINT UNSIGNED NULL,
    proposed_date    DATE NULL,
    note             VARCHAR(255) NULL,
    supplier_user_id BIGINT UNSIGNED NULL,
    created_at       DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    PRIMARY KEY (id),
    KEY idx_psr_po (po_id, created_at),
    CONSTRAINT fk_psr_po FOREIGN KEY (po_id) REFERENCES purchase_order (id) ON DELETE CASCADE,
    CONSTRAINT psr_kind_chk CHECK (kind IN ('CONFIRM', 'REJECT', 'PROPOSE_DATE'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
