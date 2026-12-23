ALTER TABLE sales_shipment DROP CONSTRAINT ship_status_chk;
ALTER TABLE sales_shipment ADD CONSTRAINT ship_status_chk CHECK (status IN ('Draft', 'Picking', 'Packed', 'Dispatched', 'Delivered', 'Cancelled'));
