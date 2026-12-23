-- Phase 4.5: định nghĩa quy trình phê duyệt theo phiên bản (phiên bản và bước không sửa sau khi tạo).
CREATE TABLE IF NOT EXISTS workflow_version (
    id                 BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    doc_type           VARCHAR(2) NOT NULL,
    version            INT NOT NULL,
    active             TINYINT(1) NOT NULL DEFAULT 1,
    created_by_user_id BIGINT UNSIGNED NULL,
    created_at         DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    PRIMARY KEY (id),
    UNIQUE KEY uq_wfv (doc_type, version),
    CONSTRAINT wfv_type_chk CHECK (doc_type IN ('PR', 'PO'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE TABLE IF NOT EXISTS workflow_step (
    id         BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    version_id BIGINT UNSIGNED NOT NULL,
    step_no    TINYINT UNSIGNED NOT NULL,
    name       VARCHAR(100) NOT NULL,
    min_amount DECIMAL(18,2) NOT NULL DEFAULT 0,
    due_hours  INT NOT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_wfs (version_id, step_no),
    CONSTRAINT fk_wfs_version FOREIGN KEY (version_id) REFERENCES workflow_version (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE TABLE IF NOT EXISTS workflow_step_approver (
    step_id BIGINT UNSIGNED NOT NULL,
    user_id BIGINT UNSIGNED NOT NULL,
    PRIMARY KEY (step_id, user_id),
    CONSTRAINT fk_wfsa_step FOREIGN KEY (step_id) REFERENCES workflow_step (id),
    CONSTRAINT fk_wfsa_user FOREIGN KEY (user_id) REFERENCES app_user (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
