-- Quyết định của quản trị viên cho đề xuất ngày; khóa chính chặn quyết định hai lần.
CREATE TABLE IF NOT EXISTS po_date_proposal_decision (
    response_id        BIGINT UNSIGNED NOT NULL,
    decision           VARCHAR(10) NOT NULL,
    reason             VARCHAR(255) NULL,
    decided_by_user_id BIGINT UNSIGNED NULL,
    decided_at         DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (response_id),
    CONSTRAINT fk_pdpd_response FOREIGN KEY (response_id) REFERENCES po_supplier_response (id) ON DELETE CASCADE,
    CONSTRAINT pdpd_decision_chk CHECK (decision IN ('Approved', 'Rejected'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
