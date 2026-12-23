CREATE TABLE IF NOT EXISTS shipment_event (
    id                 BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    shipment_id        BIGINT UNSIGNED NOT NULL,
    from_status        VARCHAR(10) NULL,
    to_status          VARCHAR(10) NOT NULL,
    note               VARCHAR(255) NULL,
    changed_by_user_id BIGINT UNSIGNED NULL,
    changed_at         DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    KEY idx_shipev (shipment_id, id),
    CONSTRAINT fk_shipev_ship FOREIGN KEY (shipment_id) REFERENCES sales_shipment (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
