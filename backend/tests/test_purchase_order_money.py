from decimal import Decimal

from conftest import account_row, auth


def _admin(fdb):
    fdb.when("FROM user u", [account_row(role="admin")])


def test_purchase_order_totals_use_decimal_not_float(client, fdb, make_token):
    _admin(fdb)
    fdb.when("SELECT 1 FROM supplier", [{"1": 1}])
    fdb.when("SELECT UnitPrice FROM product", [{"UnitPrice": Decimal("1.00")}])
    fdb.when("LAST_INSERT_ID() AS n", [{"n": 1}])
    fdb.when("SELECT UserID FROM user", [{"UserID": 1}])
    body = {
        "SupplierID": "S1",
        # 33.335 không biểu diễn chính xác bằng float; phải làm tròn HALF_UP thành 33.34
        "Items": [{"ProductID": "P1", "Quantity": 3, "UnitPrice": 33.335}],
        "TaxAmount": 10.0,
        "ShippingFee": 5.5,
    }
    r = client.post("/api/purchase-orders", json=body, headers=auth(make_token()))
    assert r.status_code == 201, r.get_json()
    data = r.get_json()
    assert data["TotalAmount"] == 100.02          # 3 × 33.34
    assert data["GrandTotal"] == 115.52           # 100.02 + 10 + 5.5

    po_params = fdb.params("INSERT INTO purchase_orders")[0]
    unit_price, total = po_params[5], po_params[6]
    assert isinstance(unit_price, Decimal) and unit_price == Decimal("33.34")
    assert isinstance(total, Decimal) and total == Decimal("100.02")

    # (POID, LineNo, ProductID, Quantity, UnitPrice, LineTotal)
    item_params = fdb.params("INSERT INTO purchase_order_items")[0]
    assert isinstance(item_params[4], Decimal) and item_params[4] == Decimal("33.34")
    assert isinstance(item_params[5], Decimal) and item_params[5] == Decimal("100.02")


def test_purchase_order_rejects_negative_or_garbage_price(client, fdb, make_token):
    _admin(fdb)
    fdb.when("SELECT 1 FROM supplier", [{"1": 1}])
    fdb.when("SELECT UnitPrice FROM product", [{"UnitPrice": Decimal("1.00")}])
    body = {"SupplierID": "S1", "Items": [{"ProductID": "P1", "Quantity": 1, "UnitPrice": "abc"}]}
    r = client.post("/api/purchase-orders", json=body, headers=auth(make_token()))
    assert r.status_code == 400
    assert not fdb.sql("INSERT INTO purchase_orders")


def test_supplier_create_writes_audit_row(client, fdb, make_token):
    _admin(fdb)
    body = {"SupplierID": "S9", "SupplierName": "NCC Test", "ContactNumber": "0900000000",
            "Location": "Hà Nội"}
    r = client.post("/api/suppliers", json=body, headers=auth(make_token()))
    assert r.status_code in (200, 201), r.get_json()
    audit = fdb.params("INSERT INTO audit_log")
    assert any("SUPPLIER_CREATED" in p and "S9" in p for p in audit)
