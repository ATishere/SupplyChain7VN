-- Đối soát: reserved = giữ cho đơn bán (Active) + nguyên liệu giữ cho lệnh sản xuất đang mở.
CREATE OR REPLACE VIEW v_reservation_reconciliation AS
SELECT b.warehouse_id, b.product_id, b.reserved, COALESCE(r.active_sum, 0) AS active_sum,
       b.reserved - COALESCE(r.active_sum, 0) AS drift
FROM stock_balance b
LEFT JOIN (SELECT warehouse_id, product_id, SUM(quantity) AS active_sum FROM (
              SELECT warehouse_id, product_id, quantity FROM stock_reservation WHERE status = 'Active'
              UNION ALL
              SELECT m.warehouse_id, m.component_id AS product_id, m.quantity FROM production_reservation m
                JOIN production_order o ON o.id = m.production_order_id AND o.status = 'Open'
           ) x GROUP BY warehouse_id, product_id) r
       ON r.warehouse_id = b.warehouse_id AND r.product_id = b.product_id;
