-- Phase 4.4 (CTP): tổ máy, định mức một cấp, lệnh sản xuất, giữ nguyên liệu, tải công suất.
CREATE TABLE IF NOT EXISTS work_center (
    id              BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    code            VARCHAR(30) NOT NULL,
    name            VARCHAR(150) NOT NULL,
    warehouse_id    BIGINT UNSIGNED NOT NULL,
    minutes_per_day INT NOT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_work_center_code (code),
    CONSTRAINT fk_wc_wh FOREIGN KEY (warehouse_id) REFERENCES warehouse (id),
    CONSTRAINT wc_minutes_chk CHECK (minutes_per_day > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE TABLE IF NOT EXISTS product_recipe (
    product_id       BIGINT UNSIGNED NOT NULL,
    work_center_id   BIGINT UNSIGNED NOT NULL,
    setup_minutes    INT NOT NULL DEFAULT 0,
    minutes_per_unit INT NOT NULL,
    PRIMARY KEY (product_id),
    CONSTRAINT fk_recipe_product FOREIGN KEY (product_id) REFERENCES product (id),
    CONSTRAINT fk_recipe_wc FOREIGN KEY (work_center_id) REFERENCES work_center (id),
    CONSTRAINT recipe_time_chk CHECK (minutes_per_unit > 0 AND setup_minutes >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE TABLE IF NOT EXISTS bom_line (
    product_id   BIGINT UNSIGNED NOT NULL,
    component_id BIGINT UNSIGNED NOT NULL,
    quantity     INT NOT NULL,
    PRIMARY KEY (product_id, component_id),
    KEY idx_bom_component (component_id),
    CONSTRAINT fk_bom_recipe FOREIGN KEY (product_id) REFERENCES product_recipe (product_id) ON DELETE CASCADE,
    CONSTRAINT fk_bom_component FOREIGN KEY (component_id) REFERENCES product (id),
    CONSTRAINT bom_qty_chk CHECK (quantity > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE TABLE IF NOT EXISTS production_order (
    id                 BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    code               VARCHAR(30) NOT NULL,
    product_id         BIGINT UNSIGNED NOT NULL,
    work_center_id     BIGINT UNSIGNED NOT NULL,
    quantity           INT NOT NULL,
    status             VARCHAR(12) NOT NULL DEFAULT 'Open',
    start_date         DATE NOT NULL,
    due_date           DATE NOT NULL,
    sales_order_id     BIGINT UNSIGNED NULL,
    client_key         VARCHAR(40) NULL,
    close_reason       VARCHAR(255) NULL,
    created_by_user_id BIGINT UNSIGNED NULL,
    created_at         DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    closed_at          DATETIME NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_mo_code (code),
    UNIQUE KEY uq_mo_client_key (client_key),
    KEY idx_mo_product (product_id, status),
    CONSTRAINT fk_mo_product FOREIGN KEY (product_id) REFERENCES product (id),
    CONSTRAINT fk_mo_wc FOREIGN KEY (work_center_id) REFERENCES work_center (id),
    CONSTRAINT mo_qty_chk CHECK (quantity > 0),
    CONSTRAINT mo_status_chk CHECK (status IN ('Open', 'Completed', 'Cancelled'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE TABLE IF NOT EXISTS production_material (
    production_order_id BIGINT UNSIGNED NOT NULL,
    component_id        BIGINT UNSIGNED NOT NULL,
    quantity            INT NOT NULL,
    PRIMARY KEY (production_order_id, component_id),
    KEY idx_momat_component (component_id),
    CONSTRAINT fk_momat_mo FOREIGN KEY (production_order_id) REFERENCES production_order (id),
    CONSTRAINT momat_qty_chk CHECK (quantity > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE TABLE IF NOT EXISTS production_reservation (
    production_order_id BIGINT UNSIGNED NOT NULL,
    component_id        BIGINT UNSIGNED NOT NULL,
    warehouse_id        BIGINT UNSIGNED NOT NULL,
    quantity            INT NOT NULL,
    PRIMARY KEY (production_order_id, component_id, warehouse_id),
    KEY idx_mores_stock (warehouse_id, component_id),
    CONSTRAINT fk_mores_mo FOREIGN KEY (production_order_id) REFERENCES production_order (id),
    CONSTRAINT mores_qty_chk CHECK (quantity > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE TABLE IF NOT EXISTS production_load (
    production_order_id BIGINT UNSIGNED NOT NULL,
    load_date           DATE NOT NULL,
    minutes             INT NOT NULL,
    PRIMARY KEY (production_order_id, load_date),
    CONSTRAINT fk_moload_mo FOREIGN KEY (production_order_id) REFERENCES production_order (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
