-- Ngoặc kép quanh biểu thức: TiDB kiểm sai CHECK có OR khi thêm vào bảng đã có dữ liệu.
ALTER TABLE stock_movement DROP CONSTRAINT move_type_chk;
ALTER TABLE stock_movement ADD CONSTRAINT move_type_chk CHECK (movement_type IN ('OpeningBalance', 'GoodsReceipt', 'SalesIssue', 'SalesReturn', 'IssueReversal', 'StocktakeAdjustment', 'ManualAdjustment', 'BinTransfer', 'ProductionIssue', 'ProductionReceipt'));
ALTER TABLE stock_movement DROP CONSTRAINT move_ref_type_chk;
ALTER TABLE stock_movement ADD CONSTRAINT move_ref_type_chk CHECK ((reference_type IS NULL OR reference_type IN ('GoodsReceipt', 'SalesShipment', 'SalesOrder', 'SalesReturn', 'Stocktake', 'BinTransfer', 'ProductionOrder')));
ALTER TABLE stock_movement DROP CONSTRAINT move_sign_chk;
ALTER TABLE stock_movement ADD CONSTRAINT move_sign_chk CHECK (((movement_type IN ('GoodsReceipt', 'SalesReturn', 'IssueReversal', 'ProductionReceipt') AND quantity_delta > 0) OR (movement_type IN ('SalesIssue', 'ProductionIssue') AND quantity_delta < 0) OR movement_type IN ('OpeningBalance', 'StocktakeAdjustment', 'ManualAdjustment', 'BinTransfer')));
