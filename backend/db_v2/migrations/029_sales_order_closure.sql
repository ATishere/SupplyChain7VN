-- Đóng phần còn lại của đơn đã giao một phần; hóa đơn giữ nguyên, ghi khoản điều chỉnh giảm ở đây.
CREATE TABLE IF NOT EXISTS sales_order_closure (
    order_id          BIGINT UNSIGNED NOT NULL,
    reason            VARCHAR(255) NOT NULL,
    reduced_subtotal  DECIMAL(18,2) NOT NULL,
    reduced_vat       DECIMAL(18,2) NOT NULL,
    closed_by_user_id BIGINT UNSIGNED NULL,
    closed_at         DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (order_id),
    CONSTRAINT fk_soclose_order FOREIGN KEY (order_id) REFERENCES sales_order (id),
    CONSTRAINT soclose_amount_chk CHECK (reduced_subtotal >= 0 AND reduced_vat >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
