-- Đo độ sẵn sàng dữ liệu cho Phase 4. CHỈ ĐỌC: toàn bộ là SELECT, không ghi gì.
SELECT 'don_ban' AS muc, status, COUNT(*) AS so_luong, MIN(order_date) AS tu_ngay, MAX(order_date) AS den_ngay,
       COUNT(DISTINCT DATE_FORMAT(order_date, '%Y-%m')) AS so_thang FROM sales_order GROUP BY status;

SELECT 'lich_su_theo_san_pham' AS muc, COUNT(*) AS san_pham_co_ban,
       SUM(x.weeks >= 104) AS tu_104_tuan, SUM(x.weeks >= 52 AND x.weeks < 104) AS tu_52_den_103,
       SUM(x.weeks >= 12 AND x.weeks < 52) AS tu_12_den_51, SUM(x.weeks < 12) AS duoi_12_tuan_co_don
  FROM (SELECT i.product_id, COUNT(DISTINCT YEARWEEK(o.order_date, 3)) AS weeks
          FROM sales_order_item i JOIN sales_order o ON o.id = i.order_id
         WHERE o.status NOT IN ('Cancelled', 'Rejected') GROUP BY i.product_id) x;

SELECT 'san_pham' AS muc, COUNT(*) AS tong,
       SUM(NOT EXISTS (SELECT 1 FROM sales_order_item i WHERE i.product_id = p.id)) AS chua_tung_ban,
       SUM(reorder_level IS NOT NULL AND reorder_level > 0) AS co_muc_dat_lai
  FROM product p WHERE deleted_at IS NULL;

SELECT 'tra_hang' AS muc, status, COUNT(*) AS so_luong FROM sales_return GROUP BY status;

SELECT 'cung_ung' AS muc, COUNT(*) AS lien_ket, SUM(lead_time_days IS NOT NULL) AS co_lead_time,
       SUM(unit_cost > 0) AS co_gia_mua FROM supplier_product;

SELECT 'po' AS muc, COUNT(*) AS dong_po, SUM(COALESCE(i.expected_date, po.expected_date) IS NOT NULL) AS co_ngay_hen,
       SUM(EXISTS (SELECT 1 FROM goods_receipt_item gi WHERE gi.po_item_id = i.id)) AS da_co_nhan_hang
  FROM purchase_order_item i JOIN purchase_order po ON po.id = i.po_id;

SELECT 'ncc_du_mau' AS muc, COUNT(*) AS ncc_co_po, SUM(x.n >= 10) AS tu_10_po
  FROM (SELECT supplier_id, COUNT(*) AS n FROM purchase_order WHERE status = 'Received' GROUP BY supplier_id) x;

SELECT 'thanh_toan' AS muc, (SELECT COUNT(*) FROM sales_invoice WHERE status = 'Issued') AS hoa_don,
       (SELECT COUNT(*) FROM payment) AS thanh_toan;
