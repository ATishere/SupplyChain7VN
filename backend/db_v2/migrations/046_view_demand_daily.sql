-- Nhu cầu = số đặt của đơn đã duyệt / đang xử lý / hoàn tất (đơn đóng thiếu giữ số đặt),
-- tính vào ngày khách cần; không có thì ngày đặt.
CREATE OR REPLACE VIEW v_demand_daily AS
SELECT i.product_id, COALESCE(o.requested_date, o.order_date) AS demand_date, SUM(i.quantity) AS quantity
FROM sales_order_item i
JOIN sales_order o ON o.id = i.order_id
WHERE o.status IN ('Accepted', 'Processing', 'Completed')
GROUP BY i.product_id, COALESCE(o.requested_date, o.order_date);
