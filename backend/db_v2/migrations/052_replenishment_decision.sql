-- Phase 4.2: quyết định trên đề xuất (chỉ thêm), kèm đầu vào lúc quyết định.
CREATE TABLE IF NOT EXISTS replenishment_decision (
    id                 BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    product_id         BIGINT UNSIGNED NOT NULL,
    decision           VARCHAR(10) NOT NULL,
    suggested_qty      INT NOT NULL,
    quantity           INT NOT NULL,
    reason             VARCHAR(255) NULL,
    inputs             TEXT NOT NULL,
    pr_id              BIGINT UNSIGNED NULL,
    client_key         VARCHAR(64) NOT NULL,
    decided_by_user_id BIGINT UNSIGNED NULL,
    decided_at         DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    PRIMARY KEY (id),
    UNIQUE KEY uq_rdec_key (client_key),
    KEY idx_rdec_product (product_id, decided_at),
    CONSTRAINT fk_rdec_product FOREIGN KEY (product_id) REFERENCES product (id),
    CONSTRAINT fk_rdec_pr FOREIGN KEY (pr_id) REFERENCES purchase_requisition (id),
    CONSTRAINT rdec_decision_chk CHECK (decision IN ('Accepted', 'Dismissed'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
