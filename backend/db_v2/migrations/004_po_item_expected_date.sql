-- Ngày dự kiến theo dòng PO. NULL + chưa có lịch sử đổi => lấy ngày của PO.
ALTER TABLE purchase_order_item ADD COLUMN expected_date DATE NULL;
