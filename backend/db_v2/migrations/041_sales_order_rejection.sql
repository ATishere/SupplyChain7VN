CREATE TABLE IF NOT EXISTS sales_order_rejection (
    order_id            BIGINT UNSIGNED NOT NULL,
    reason_code         VARCHAR(20) NOT NULL,
    note                VARCHAR(255) NULL,
    rejected_by_user_id BIGINT UNSIGNED NULL,
    rejected_at         DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (order_id),
    CONSTRAINT fk_sorej_order FOREIGN KEY (order_id) REFERENCES sales_order (id) ON DELETE CASCADE,
    CONSTRAINT sorej_code_chk CHECK (reason_code IN ('OUT_OF_STOCK', 'PRICE', 'CREDIT', 'CUSTOMER_REQUEST', 'OTHER'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
