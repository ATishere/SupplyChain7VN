CREATE OR REPLACE VIEW v_bin_reconciliation AS
SELECT b.warehouse_id, b.product_id, b.on_hand,
       b.on_hand - COALESCE(d.total, 0) AS drift
  FROM stock_balance b
  LEFT JOIN (SELECT warehouse_id, product_id, SUM(quantity) AS total FROM stock_detail GROUP BY warehouse_id, product_id) d
         ON d.warehouse_id = b.warehouse_id AND d.product_id = b.product_id;
