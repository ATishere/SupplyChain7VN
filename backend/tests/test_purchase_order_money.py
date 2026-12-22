from decimal import Decimal

from conftest import account_row, auth

SESSION = "u.password_changed_at AS PasswordChangedAt"


def _admin(fdb):
    fdb.when(SESSION, [account_row(role="admin")])


def _po_rules(fdb):
    fdb.when("SELECT id FROM supplier WHERE code", [{"id": 1}])
    fdb.when("FROM product p JOIN tax_rate t", [{"id": 5, "list_price": Decimal("1.00"), "rate": Decimal("10.00")}])
    fdb.when("LAST_INSERT_ID() AS n", [{"n": 1}])
    fdb.when("SELECT id FROM app_user WHERE username", [{"id": 1}])
    fdb.when("FROM v_purchase_order_total", [{"subtotal": Decimal("100.02"), "grand_total": Decimal("115.52")}])


def test_purchase_order_line_price_uses_decimal_not_float(client, fdb, make_token):
    _admin(fdb)
    _po_rules(fdb)
    body = {
        "SupplierID": "S1",
        # 33.335 không biểu diễn chính xác bằng float; phải làm tròn HALF_UP thành 33.34
        "Items": [{"ProductID": "P1", "Quantity": 3, "UnitPrice": 33.335}],
        "TaxAmount": 10.0,       # bị bỏ qua: VAT tính theo thuế suất từng sản phẩm
        "ShippingFee": 5.5,
    }
    r = client.post("/api/purchase-orders", json=body, headers=auth(make_token()))
    assert r.status_code == 201, r.get_json()
    # tổng tiền do DB tính (cột sinh + view); API chỉ chuyển tiếp
    assert r.get_json()["TotalAmount"] == 100.02 and r.get_json()["GrandTotal"] == 115.52

    header = fdb.params("INSERT INTO purchase_order (")[0]
    assert Decimal("5.50") in header and not any(isinstance(p, float) for p in header)
    # (po, line, product, quantity, unit_price, vat_rate)
    line = fdb.params("INSERT INTO purchase_order_item")[0]
    assert isinstance(line[4], Decimal) and line[4] == Decimal("33.34")
    assert line[3] == 3 and line[5] == Decimal("10.00")


def test_purchase_order_rejects_negative_or_garbage_price(client, fdb, make_token):
    _admin(fdb)
    _po_rules(fdb)
    for bad in ("abc", -1):
        body = {"SupplierID": "S1", "Items": [{"ProductID": "P1", "Quantity": 1, "UnitPrice": bad}]}
        r = client.post("/api/purchase-orders", json=body, headers=auth(make_token()))
        assert r.status_code == 400
    assert not fdb.sql("INSERT INTO purchase_order (")


def test_supplier_create_writes_audit_row(client, fdb, make_token):
    _admin(fdb)
    body = {"SupplierID": "S9", "SupplierName": "NCC Test", "ContactNumber": "0900000000",
            "Location": "Hà Nội"}
    r = client.post("/api/suppliers", json=body, headers=auth(make_token()))
    assert r.status_code in (200, 201), r.get_json()
    audit = fdb.params("INSERT INTO audit_log")
    assert any("SUPPLIER_CREATED" in p and "S9" in p for p in audit)
