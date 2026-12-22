-- Đóng PO thiếu (K19): phần chưa nhận rời nguồn cung.
CREATE TABLE IF NOT EXISTS purchase_order_closure (
    po_id             BIGINT UNSIGNED NOT NULL,
    reason            VARCHAR(255) NOT NULL,
    closed_by_user_id BIGINT UNSIGNED NULL,
    closed_at         DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (po_id),
    CONSTRAINT fk_poc_po FOREIGN KEY (po_id) REFERENCES purchase_order (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
