-- Đơn đóng thiếu: số phải thu giảm theo phần không giao (sales_order_closure).
CREATE OR REPLACE VIEW v_invoice_balance AS
SELECT v.id AS invoice_id, v.invoice_no, v.order_id, v.grand_total,
       COALESCE(SUM(CASE WHEN p.status = 'Completed' THEN p.amount END), 0) AS paid_amount,
       v.grand_total - COALESCE(MAX(c.reduced_subtotal + c.reduced_vat), 0)
           - COALESCE(SUM(CASE WHEN p.status = 'Completed' THEN p.amount END), 0) AS outstanding,
       v.grand_total - COALESCE(MAX(c.reduced_subtotal + c.reduced_vat), 0) AS receivable
FROM sales_invoice v
LEFT JOIN sales_order_closure c ON c.order_id = v.order_id
LEFT JOIN payment p ON p.invoice_id = v.id
WHERE v.status = 'Issued'
GROUP BY v.id, v.invoice_no, v.order_id, v.grand_total;
