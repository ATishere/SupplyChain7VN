-- Đợt chưa xuất kho chưa có ngày xuất.
ALTER TABLE sales_shipment MODIFY shipped_at DATETIME NULL DEFAULT NULL;
