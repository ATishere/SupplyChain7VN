from decimal import Decimal

from conftest import account_row, auth


def _as(fdb, role, **kw):
    fdb.when("FROM user u", [account_row(role=role, **kw)])


def test_org_roles_cannot_create_orders_directly(client, fdb, make_token):
    _as(fdb, "org_manager", org_id="ORG1")
    tok = make_token("mgr", "org_manager", organization_id="ORG1")
    r = client.post("/api/orders", json={"OrderDate": "2026-01-01", "ProductID": "P1", "Quantity": 1},
                    headers=auth(tok))
    assert r.status_code == 403
    assert "customer-purchase-requests" in r.get_json()["error"]
    assert not fdb.sql("INSERT INTO orders")


def test_admin_order_vat_out_of_range_rejected(client, fdb, make_token):
    _as(fdb, "admin")
    r = client.post("/api/orders", json={"OrderDate": "2026-01-01", "ProductID": "P1", "CustomerID": "C1",
                                          "Quantity": 1, "VatRate": 150}, headers=auth(make_token()))
    assert r.status_code == 400


def test_customer_order_bill_and_vat_computed_in_decimal(client, fdb, make_token):
    _as(fdb, "customer", customer_id="C1")
    fdb.when("SELECT OrganizationID FROM customer", [{"OrganizationID": None}])
    fdb.when("SELECT UnitPrice FROM product", [{"UnitPrice": Decimal("33333.33")}])
    fdb.when("LAST_INSERT_ID() AS n", [{"n": 7}])
    fdb.when("SELECT UserID FROM user", [{"UserID": 1}])
    tok = make_token("cust1", "customer", customer_id="C1")
    r = client.post("/api/orders", json={"OrderDate": "2026-01-01", "ProductID": "P1", "Quantity": 3,
                                          "Bill": 1, "VatRate": 0}, headers=auth(tok))
    # Bill/VatRate do client gửi bị bỏ qua/whitelist: Bill vào whitelist nhưng customer không được dùng
    assert r.status_code == 201, r.get_json()
    params = fdb.params("INSERT INTO orders")[0]
    assert params[2] == Decimal("99999.99")      # Bill
    assert params[9] == Decimal("10000.00")      # VatAmount = 10%
    assert fdb.sql("INSERT INTO audit_log")


def _order_row(status, qty=2):
    return {"ProductID": "P1", "CustomerID": "C1", "OrganizationID": None, "Status": status, "Quantity": qty}


def test_customer_cannot_cancel_an_accepted_order(client, fdb, make_token):
    _as(fdb, "customer", customer_id="C1")
    fdb.when("FROM orders WHERE OrderID=%s FOR UPDATE", [_order_row("Accepted")])
    tok = make_token("cust1", "customer", customer_id="C1")
    r = client.patch("/api/orders/ORD1/status", json={"Status": "Cancelled"}, headers=auth(tok))
    assert r.status_code == 403
    assert not fdb.sql("UPDATE orders SET Status")


def test_admin_cancelling_accepted_order_restores_stock_to_origin_warehouse(client, fdb, make_token):
    _as(fdb, "admin")
    fdb.when("FROM orders WHERE OrderID=%s FOR UPDATE", [_order_row("Accepted")])
    fdb.when("FROM return_orders", [])
    fdb.when("FROM inventory_transactions", [{"WarehouseID": "W2", "ProductID": "P1", "Qty": Decimal(2)}])
    fdb.when("FROM inventory WHERE ProductID=%s AND WarehouseID=%s", [{"InventoryID": "INV9", "QuantityAvailable": 5}])
    fdb.when("LAST_INSERT_ID() AS n", [{"n": 1}])
    r = client.patch("/api/orders/ORD1/status", json={"Status": "Cancelled"}, headers=auth(make_token()))
    assert r.status_code == 200, r.get_json()
    upd = fdb.params("UPDATE inventory SET QuantityAvailable")
    assert upd and upd[0][0] == 7 and upd[0][1] == "INV9"            # 5 + 2
    txn = fdb.params("INSERT INTO inventory_transactions")
    assert txn and "OrderCancel" in txn[0]
    audit = fdb.params("INSERT INTO audit_log")
    assert any("ORDER_STATUS_CHANGED" in p and "Accepted" in p and "Cancelled" in p for p in audit)
    assert "commit" in fdb.events


def test_cancel_blocked_when_active_return_exists(client, fdb, make_token):
    _as(fdb, "admin")
    fdb.when("FROM orders WHERE OrderID=%s FOR UPDATE", [_order_row("Accepted")])
    fdb.when("FROM return_orders", [{"1": 1}])
    r = client.patch("/api/orders/ORD1/status", json={"Status": "Cancelled"}, headers=auth(make_token()))
    assert r.status_code == 409
    assert not fdb.sql("INSERT INTO inventory_transactions")


def test_return_requires_completed_order(client, fdb, make_token):
    _as(fdb, "customer", customer_id="C1")
    fdb.when("FROM orders WHERE OrderID=%s FOR UPDATE", [_order_row("Accepted")])
    tok = make_token("cust1", "customer", customer_id="C1")
    r = client.post("/api/returns", json={"OriginalOrderID": "ORD1", "Quantity": 1, "Reason": "Lỗi"},
                    headers=auth(tok))
    assert r.status_code == 409
    assert "Completed" in r.get_json()["error"]


def test_return_refund_includes_vat(client, fdb, make_token):
    _as(fdb, "admin")
    fdb.when("FROM return_orders WHERE ReturnID=%s FOR UPDATE",
             [{"ReturnID": "RTN1", "Status": "Pending", "OriginalOrderID": "ORD1", "Quantity": 1}])
    fdb.when("FROM orders WHERE OrderID=%s FOR UPDATE",
             [{"OrderID": "ORD1", "ProductID": "P1", "Quantity": 4, "Bill": Decimal("400000"),
               "VatAmount": Decimal("40000"), "Status": "Completed"}])
    fdb.when("FROM return_orders WHERE OriginalOrderID", [])
    r = client.patch("/api/returns/RTN1/status", json={"Status": "Approved"}, headers=auth(make_token()))
    assert r.status_code == 200, r.get_json()
    assert r.get_json()["RefundAmount"] == 110000.0


def test_received_returns_count_toward_return_limit(client, fdb, make_token):
    _as(fdb, "admin")
    fdb.when("FROM return_orders WHERE ReturnID=%s FOR UPDATE",
             [{"ReturnID": "RTN2", "Status": "Pending", "OriginalOrderID": "ORD1", "Quantity": 1}])
    fdb.when("FROM orders WHERE OrderID=%s FOR UPDATE",
             [{"OrderID": "ORD1", "ProductID": "P1", "Quantity": 2, "Bill": Decimal("200"),
               "VatAmount": Decimal("20"), "Status": "Completed"}])
    fdb.when("FROM return_orders WHERE OriginalOrderID", [{"Quantity": 2}])   # 2 sp đã Approved/Received
    r = client.patch("/api/returns/RTN2/status", json={"Status": "Approved"}, headers=auth(make_token()))
    assert r.status_code == 409


def test_receive_return_does_not_guess_a_warehouse(client, fdb, make_token):
    _as(fdb, "admin")
    fdb.when("FROM return_orders WHERE ReturnID=%s FOR UPDATE",
             [{"ReturnID": "RTN1", "Status": "Approved", "OriginalOrderID": "ORD1", "ProductID": "P1", "Quantity": 1}])
    fdb.when("FROM inventory_transactions", [])
    r = client.post("/api/returns/RTN1/receive", json={}, headers=auth(make_token()))
    assert r.status_code == 409
    assert not fdb.sql("UPDATE inventory SET")
