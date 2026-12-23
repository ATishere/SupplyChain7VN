-- Báo giá (chỉ thêm): mỗi lần nộp là một phiên bản mới.
CREATE TABLE IF NOT EXISTS quote (
    id                   BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    rfq_id               BIGINT UNSIGNED NOT NULL,
    supplier_id          BIGINT UNSIGNED NOT NULL,
    version              SMALLINT UNSIGNED NOT NULL,
    delivery_date        DATE NOT NULL,
    lead_time_days       SMALLINT UNSIGNED NULL,
    note                 VARCHAR(255) NULL,
    submitted_by_user_id BIGINT UNSIGNED NULL,
    submitted_at         DATETIME NOT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_quote_version (rfq_id, supplier_id, version),
    CONSTRAINT fk_quote_invite FOREIGN KEY (rfq_id, supplier_id)
        REFERENCES rfq_invite (rfq_id, supplier_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
