-- Ngày yêu cầu trên yêu cầu mua của khách; chép sang đơn khi chuyển.
ALTER TABLE customer_purchase_request ADD COLUMN requested_date DATE NULL;
