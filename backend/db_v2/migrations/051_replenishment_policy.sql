-- Phase 4.2: chính sách đặt hàng theo sản phẩm (không có dòng = mặc định 1 / 1 / 95% / 30 ngày).
CREATE TABLE IF NOT EXISTS replenishment_policy (
    product_id    BIGINT UNSIGNED NOT NULL,
    min_order_qty INT NOT NULL DEFAULT 1,
    pack_size     INT NOT NULL DEFAULT 1,
    service_level TINYINT UNSIGNED NOT NULL DEFAULT 95,
    review_days   SMALLINT UNSIGNED NOT NULL DEFAULT 30,
    PRIMARY KEY (product_id),
    CONSTRAINT fk_rpol_product FOREIGN KEY (product_id) REFERENCES product (id),
    CONSTRAINT rpol_moq_chk CHECK (min_order_qty >= 1),
    CONSTRAINT rpol_pack_chk CHECK (pack_size >= 1),
    CONSTRAINT rpol_level_chk CHECK (service_level IN (90, 95, 99)),
    CONSTRAINT rpol_review_chk CHECK (review_days >= 1)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
