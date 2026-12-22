INSERT INTO role (code, account_type, name)
SELECT 'supplier', 'supplier', 'Nhà cung cấp' FROM DUAL
WHERE NOT EXISTS (SELECT 1 FROM role WHERE code = 'supplier');
