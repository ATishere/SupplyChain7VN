-- Phase 4.5: hồ sơ duyệt của từng chứng từ, lịch sử (chỉ thêm) và ủy quyền. Thời điểm lưu theo UTC của app.
CREATE TABLE IF NOT EXISTS approval_instance (
    id                 BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    doc_type           VARCHAR(2) NOT NULL,
    doc_id             BIGINT UNSIGNED NOT NULL,
    version_id         BIGINT UNSIGNED NOT NULL,
    amount             DECIMAL(18,2) NOT NULL,
    status             VARCHAR(10) NOT NULL DEFAULT 'Pending',
    current_step       TINYINT UNSIGNED NOT NULL DEFAULT 1,
    created_by_user_id BIGINT UNSIGNED NULL,
    created_at         DATETIME NOT NULL,
    closed_at          DATETIME NULL,
    PRIMARY KEY (id),
    KEY idx_apin_doc (doc_type, doc_id),
    KEY idx_apin_status (status),
    CONSTRAINT fk_apin_version FOREIGN KEY (version_id) REFERENCES workflow_version (id),
    CONSTRAINT apin_status_chk CHECK (status IN ('Pending', 'Approved', 'Rejected', 'Returned', 'Cancelled'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE TABLE IF NOT EXISTS approval_step (
    instance_id BIGINT UNSIGNED NOT NULL,
    seq         TINYINT UNSIGNED NOT NULL,
    step_id     BIGINT UNSIGNED NOT NULL,
    due_at      DATETIME NULL,
    PRIMARY KEY (instance_id, seq),
    CONSTRAINT fk_apst_instance FOREIGN KEY (instance_id) REFERENCES approval_instance (id),
    CONSTRAINT fk_apst_step FOREIGN KEY (step_id) REFERENCES workflow_step (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE TABLE IF NOT EXISTS approval_action (
    id                BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    instance_id       BIGINT UNSIGNED NOT NULL,
    seq               TINYINT UNSIGNED NOT NULL,
    action            VARCHAR(10) NOT NULL,
    actor_user_id     BIGINT UNSIGNED NOT NULL,
    principal_user_id BIGINT UNSIGNED NOT NULL,
    note              VARCHAR(255) NULL,
    created_at        DATETIME NOT NULL,
    PRIMARY KEY (id),
    KEY idx_apac_instance (instance_id, id),
    CONSTRAINT fk_apac_instance FOREIGN KEY (instance_id) REFERENCES approval_instance (id),
    CONSTRAINT apac_action_chk CHECK (action IN ('Approve', 'Reject', 'Return'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE TABLE IF NOT EXISTS approval_delegation (
    id           BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    from_user_id BIGINT UNSIGNED NOT NULL,
    to_user_id   BIGINT UNSIGNED NOT NULL,
    start_date   DATE NOT NULL,
    end_date     DATE NOT NULL,
    reason       VARCHAR(255) NOT NULL,
    revoked_at   DATETIME NULL,
    PRIMARY KEY (id),
    KEY idx_apdg_to (to_user_id, end_date),
    CONSTRAINT fk_apdg_from FOREIGN KEY (from_user_id) REFERENCES app_user (id),
    CONSTRAINT fk_apdg_to FOREIGN KEY (to_user_id) REFERENCES app_user (id),
    CONSTRAINT apdg_dates_chk CHECK (end_date >= start_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
