-- Yêu cầu báo giá. deadline lưu UTC; 'Published' đã qua hạn được code coi là 'Closed'.
CREATE TABLE IF NOT EXISTS rfq (
    id                 BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    code               VARCHAR(30) NOT NULL,
    title              VARCHAR(150) NOT NULL,
    pr_id              BIGINT UNSIGNED NULL,
    warehouse_id       BIGINT UNSIGNED NULL,
    deadline           DATETIME NOT NULL,
    status             VARCHAR(10) NOT NULL DEFAULT 'Draft',
    note               VARCHAR(255) NULL,
    close_reason       VARCHAR(255) NULL,
    created_by_user_id BIGINT UNSIGNED NULL,
    published_at       DATETIME NULL,
    closed_at          DATETIME NULL,
    created_at         DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_rfq_code (code),
    KEY idx_rfq_pr (pr_id),
    CONSTRAINT fk_rfq_pr FOREIGN KEY (pr_id) REFERENCES purchase_requisition (id),
    CONSTRAINT fk_rfq_wh FOREIGN KEY (warehouse_id) REFERENCES warehouse (id),
    CONSTRAINT rfq_status_chk CHECK (status IN ('Draft', 'Published', 'Closed', 'Awarded', 'Cancelled'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
