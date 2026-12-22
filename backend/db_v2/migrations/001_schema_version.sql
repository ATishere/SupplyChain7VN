-- Sổ ghi các migration đã chạy. Chỉ THÊM: không xóa/đổi tên; mỗi ALTER một thay đổi (TiDB + MySQL 8).
CREATE TABLE IF NOT EXISTS schema_version (
    version    INT          NOT NULL,
    name       VARCHAR(100) NOT NULL,
    applied_at DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (version)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
