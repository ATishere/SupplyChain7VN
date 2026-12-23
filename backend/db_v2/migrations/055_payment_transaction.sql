-- Phase 4.6: giao dịch cổng thanh toán. Thời điểm lưu theo UTC của app.
CREATE TABLE IF NOT EXISTS payment_transaction (
    id                 BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    txn_ref            VARCHAR(40) NOT NULL,
    invoice_id         BIGINT UNSIGNED NOT NULL,
    amount             DECIMAL(18,2) NOT NULL,
    status             VARCHAR(10) NOT NULL DEFAULT 'Pending',
    pay_url            VARCHAR(1200) NOT NULL,
    created_by_user_id BIGINT UNSIGNED NULL,
    created_at         DATETIME NOT NULL,
    expires_at         DATETIME NOT NULL,
    closed_at          DATETIME NULL,
    gateway_txn_no     VARCHAR(30) NULL,
    bank_code          VARCHAR(20) NULL,
    response_code      VARCHAR(4) NULL,
    note               VARCHAR(255) NULL,
    payment_id         BIGINT UNSIGNED NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_ptx_ref (txn_ref),
    KEY idx_ptx_invoice (invoice_id),
    CONSTRAINT fk_ptx_invoice FOREIGN KEY (invoice_id) REFERENCES sales_invoice (id),
    CONSTRAINT fk_ptx_payment FOREIGN KEY (payment_id) REFERENCES payment (id),
    CONSTRAINT ptx_status_chk CHECK (status IN ('Pending', 'Success', 'Failed', 'Review'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE TABLE IF NOT EXISTS payment_event (
    id             BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    transaction_id BIGINT UNSIGNED NOT NULL,
    source         VARCHAR(8) NOT NULL,
    response_code  VARCHAR(4) NULL,
    txn_status     VARCHAR(4) NULL,
    outcome        VARCHAR(40) NOT NULL,
    created_at     DATETIME NOT NULL,
    PRIMARY KEY (id),
    KEY idx_pev_txn (transaction_id, id),
    CONSTRAINT fk_pev_txn FOREIGN KEY (transaction_id) REFERENCES payment_transaction (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
