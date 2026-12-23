-- Cho phép loại tài khoản nhà cung cấp. Chạy lại được: bỏ ràng buộc cũ (nếu còn) rồi tạo lại.
ALTER TABLE role DROP CONSTRAINT role_type_chk;
ALTER TABLE role ADD CONSTRAINT role_type_chk CHECK (account_type IN ('internal', 'customer', 'supplier'));
