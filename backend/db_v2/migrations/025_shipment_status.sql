-- Phiếu xuất có trước 3.3 đã rời kho: mặc định Delivered.
ALTER TABLE sales_shipment ADD COLUMN status VARCHAR(10) NOT NULL DEFAULT 'Delivered';
