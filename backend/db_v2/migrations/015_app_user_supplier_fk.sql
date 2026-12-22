ALTER TABLE app_user ADD CONSTRAINT fk_user_supplier FOREIGN KEY (supplier_id) REFERENCES supplier (id);
