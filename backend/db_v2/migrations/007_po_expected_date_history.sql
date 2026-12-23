-- Lịch sử đổi ngày dự kiến của dòng PO (chỉ thêm).
CREATE TABLE IF NOT EXISTS po_expected_date_history (
    id                 BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    po_item_id         BIGINT UNSIGNED NOT NULL,
    old_date           DATE NULL,
    new_date           DATE NULL,
    reason             VARCHAR(255) NOT NULL,
    changed_by_user_id BIGINT UNSIGNED NULL,
    changed_at         DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    PRIMARY KEY (id),
    KEY idx_podh_item (po_item_id, changed_at),
    CONSTRAINT fk_podh_item FOREIGN KEY (po_item_id) REFERENCES purchase_order_item (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
