-- Khóa tuần tự hóa mọi thay đổi cung/cầu của một sản phẩm (giữ hàng, lời hứa, PR thiếu hụt).
CREATE TABLE IF NOT EXISTS product_supply_lock (
    product_id BIGINT UNSIGNED NOT NULL,
    PRIMARY KEY (product_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
