CREATE TABLE IF NOT EXISTS warehouse_location (
    id           BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    warehouse_id BIGINT UNSIGNED NOT NULL,
    code         VARCHAR(20) NOT NULL,
    zone         VARCHAR(20) NULL,
    aisle        VARCHAR(20) NULL,
    rack         VARCHAR(20) NULL,
    shelf        VARCHAR(20) NULL,
    status       VARCHAR(10) NOT NULL DEFAULT 'Active',
    created_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_loc_code (warehouse_id, code),
    UNIQUE KEY uq_loc_wh_id (warehouse_id, id),
    CONSTRAINT fk_loc_wh FOREIGN KEY (warehouse_id) REFERENCES warehouse (id),
    CONSTRAINT loc_status_chk CHECK (status IN ('Active', 'Inactive'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
