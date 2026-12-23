-- Lead time thực của từng dòng PO đã nhận đủ: từ ngày gửi NCC đến lần nhận cuối.
CREATE OR REPLACE VIEW v_po_lead_time AS
SELECT po.supplier_id, i.product_id, po.id AS po_id, i.id AS po_item_id,
       DATEDIFF(MAX(g.received_at), po.sent_at) AS days
FROM purchase_order_item i
JOIN purchase_order po ON po.id = i.po_id
JOIN goods_receipt_item gi ON gi.po_item_id = i.id
JOIN goods_receipt g ON g.id = gi.grn_id AND g.status = 'Posted'
WHERE po.sent_at IS NOT NULL
GROUP BY po.supplier_id, i.product_id, po.id, i.id, i.quantity, po.sent_at
HAVING SUM(gi.quantity) >= i.quantity;
