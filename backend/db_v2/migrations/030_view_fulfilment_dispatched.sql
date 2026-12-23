-- Chỉ đợt đã rời kho mới tính là đã giao.
CREATE OR REPLACE VIEW v_so_item_fulfilment AS
SELECT i.id AS order_item_id, i.order_id, i.product_id, i.quantity AS ordered_qty,
       (SELECT COALESCE(SUM(s.quantity), 0) FROM sales_shipment_item s
          JOIN sales_shipment h ON h.id = s.shipment_id
         WHERE s.order_item_id = i.id AND h.status IN ('Dispatched', 'Delivered')) AS shipped_qty,
       (SELECT COALESCE(SUM(ri.quantity), 0)
          FROM sales_return_item ri JOIN sales_return r ON r.id = ri.return_id
         WHERE ri.order_item_id = i.id AND r.status IN ('Pending', 'Approved', 'Received')) AS returned_qty
FROM sales_order_item i;
