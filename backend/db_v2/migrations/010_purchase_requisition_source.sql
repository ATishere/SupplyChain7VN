-- Liên kết dòng PR với dòng đơn bán bị thiếu hàng (chống tạo PR trùng).
CREATE TABLE IF NOT EXISTS purchase_requisition_source (
    pr_item_id    BIGINT UNSIGNED NOT NULL,
    order_item_id BIGINT UNSIGNED NOT NULL,
    quantity      INT NOT NULL,
    created_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (pr_item_id),
    KEY idx_prs_item (order_item_id),
    CONSTRAINT fk_prs_pri  FOREIGN KEY (pr_item_id)    REFERENCES purchase_requisition_item (id) ON DELETE CASCADE,
    CONSTRAINT fk_prs_item FOREIGN KEY (order_item_id) REFERENCES sales_order_item (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
