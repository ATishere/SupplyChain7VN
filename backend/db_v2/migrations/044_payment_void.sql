CREATE TABLE IF NOT EXISTS payment_void (
    payment_id        BIGINT UNSIGNED NOT NULL,
    reason            VARCHAR(255) NOT NULL,
    voided_by_user_id BIGINT UNSIGNED NULL,
    voided_at         DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (payment_id),
    CONSTRAINT fk_pvoid_payment FOREIGN KEY (payment_id) REFERENCES payment (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
