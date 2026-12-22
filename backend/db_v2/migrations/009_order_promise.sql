-- Bản chụp lời hứa giao hàng, mỗi lần đổi thêm một revision (không sửa dòng cũ).
CREATE TABLE IF NOT EXISTS order_promise (
    id                 BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    order_item_id      BIGINT UNSIGNED NOT NULL,
    revision           INT NOT NULL,
    product_id         BIGINT UNSIGNED NOT NULL,
    quantity           INT NOT NULL,
    promised_date      DATE NULL,
    from_stock         INT NOT NULL DEFAULT 0,
    from_po            INT NOT NULL DEFAULT 0,
    sources            JSON NULL,
    reason             VARCHAR(255) NOT NULL,
    created_by_user_id BIGINT UNSIGNED NULL,
    created_at         DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    PRIMARY KEY (id),
    UNIQUE KEY uq_promise_rev (order_item_id, revision),
    KEY idx_promise_product (product_id),
    CONSTRAINT fk_promise_item FOREIGN KEY (order_item_id) REFERENCES sales_order_item (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
