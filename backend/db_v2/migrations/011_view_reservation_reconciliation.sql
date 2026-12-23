-- Đối soát: drift phải bằng 0 (reserved = tổng giữ hàng Active).
CREATE OR REPLACE VIEW v_reservation_reconciliation AS
SELECT b.warehouse_id, b.product_id, b.reserved, COALESCE(r.active_sum, 0) AS active_sum,
       b.reserved - COALESCE(r.active_sum, 0) AS drift
FROM stock_balance b
LEFT JOIN (SELECT warehouse_id, product_id, SUM(quantity) AS active_sum FROM stock_reservation
            WHERE status = 'Active' GROUP BY warehouse_id, product_id) r
       ON r.warehouse_id = b.warehouse_id AND r.product_id = b.product_id;
