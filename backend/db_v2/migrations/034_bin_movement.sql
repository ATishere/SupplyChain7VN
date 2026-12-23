-- Mỗi dòng sổ kho lấy/đặt ở vị trí nào.
CREATE TABLE IF NOT EXISTS bin_movement (
    movement_id    BIGINT UNSIGNED NOT NULL,
    location_id    BIGINT UNSIGNED NOT NULL,
    lot_id         BIGINT UNSIGNED NOT NULL DEFAULT 0,
    quantity_delta INT NOT NULL,
    PRIMARY KEY (movement_id, location_id, lot_id),
    KEY idx_binmove_loc (location_id),
    CONSTRAINT fk_binmove_move FOREIGN KEY (movement_id) REFERENCES stock_movement (id),
    CONSTRAINT fk_binmove_loc  FOREIGN KEY (location_id) REFERENCES warehouse_location (id),
    CONSTRAINT binmove_delta_chk CHECK (quantity_delta <> 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
