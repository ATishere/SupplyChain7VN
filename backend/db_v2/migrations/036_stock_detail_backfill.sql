-- Đổ tồn hiện có vào vị trí DEFAULT; chạy lại được (chỉ thêm phần chưa có chi tiết).
INSERT INTO warehouse_location (warehouse_id, code)
SELECT DISTINCT b.warehouse_id, 'DEFAULT' FROM stock_balance b
 WHERE b.on_hand > 0 AND NOT EXISTS (SELECT 1 FROM warehouse_location l WHERE l.warehouse_id = b.warehouse_id AND l.code = 'DEFAULT');
INSERT INTO stock_detail (warehouse_id, product_id, location_id, quantity)
SELECT b.warehouse_id, b.product_id, l.id, b.on_hand
  FROM stock_balance b JOIN warehouse_location l ON l.warehouse_id = b.warehouse_id AND l.code = 'DEFAULT'
 WHERE b.on_hand > 0 AND NOT EXISTS (SELECT 1 FROM stock_detail d WHERE d.warehouse_id = b.warehouse_id AND d.product_id = b.product_id);
