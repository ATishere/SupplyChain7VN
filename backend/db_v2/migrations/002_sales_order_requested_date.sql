-- Ngày khách yêu cầu nhận hàng (không bắt buộc).
ALTER TABLE sales_order ADD COLUMN requested_date DATE NULL;
