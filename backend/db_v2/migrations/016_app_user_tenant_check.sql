-- Ngoặc kép quanh biểu thức: TiDB kiểm sai CHECK có OR khi thêm vào bảng đã có dữ liệu.
-- Mỗi loại tài khoản gắn đúng một chủ sở hữu dữ liệu (nội bộ thì không gắn ai).
ALTER TABLE app_user DROP CONSTRAINT user_tenant_chk;
ALTER TABLE app_user ADD CONSTRAINT user_tenant_chk CHECK ((
    (account_type = 'internal' AND customer_id IS NULL AND supplier_id IS NULL)
    OR (account_type = 'customer' AND customer_id IS NOT NULL AND supplier_id IS NULL)
    OR (account_type = 'supplier' AND supplier_id IS NOT NULL AND customer_id IS NULL)
));
