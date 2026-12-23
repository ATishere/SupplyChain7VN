-- Cách theo dõi của sản phẩm: none / lot / serial. Dữ liệu cũ mặc định none.
ALTER TABLE product
    ADD COLUMN tracking_mode VARCHAR(10) NOT NULL DEFAULT 'none',
    ADD COLUMN has_expiry TINYINT(1) NOT NULL DEFAULT 0;
