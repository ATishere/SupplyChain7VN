"""Đơn hàng / trả hàng: phân quyền, tiền bằng Decimal, hoàn kho đúng kho.
FakeDB khớp SQL v2; kịch bản đầy đủ trên DB thật ở db_v2/tests/test_api_v2.py."""
from decimal import Decimal

from conftest import account_row, auth

SESSION = "u.password_changed_at AS PasswordChangedAt"
ORDER_LOCK = "WHERE o.code=%s FOR UPDATE"
RETURN_LOCK = "WHERE r.code=%s FOR UPDATE"


def _as(fdb, role, **kw):
    fdb.when(SESSION, [account_row(role=role, **kw)])


def test_org_roles_cannot_create_orders_directly(client, fdb, make_token):
    _as(fdb, "org_manager", org_id="ORG1")
    tok = make_token("mgr", "org_manager", organization_id="ORG1")
    r = client.post("/api/orders", json={"OrderDate": "2026-01-01", "ProductID": "P1", "Quantity": 1},
                    headers=auth(tok))
    assert r.status_code == 403
    assert "customer-purchase-requests" in r.get_json()["error"]
    assert not fdb.sql("INSERT INTO sales_order")


def test_admin_order_vat_out_of_range_rejected(client, fdb, make_token):
    _as(fdb, "admin")
    r = client.post("/api/orders", json={"OrderDate": "2026-01-01", "ProductID": "P1", "CustomerID": "C1",
                                          "Quantity": 1, "VatRate": 150}, headers=auth(make_token()))
    assert r.status_code == 400


def test_customer_order_price_and_vat_come_from_the_server(client, fdb, make_token):
    _as(fdb, "customer", customer_id="C1")
    fdb.when("FROM customer WHERE code", [{"id": 1, "status": "Active", "deleted_at": None}])
    fdb.when("FROM product p JOIN tax_rate t", [{"id": 5, "list_price": Decimal("33333.33"), "rate": Decimal("10.00")}])
    fdb.when("LAST_INSERT_ID() AS n", [{"n": 7}])
    fdb.when("SELECT id FROM app_user WHERE username", [{"id": 1}])
    tok = make_token("cust1", "customer", customer_id="C1")
    r = client.post("/api/orders", json={"OrderDate": "2026-01-01", "ProductID": "P1", "Quantity": 3,
                                          "Bill": 1, "VatRate": 0}, headers=auth(tok))
    # Bill/VatRate do khách gửi bị bỏ qua: đơn giá lấy từ danh mục, VAT từ thuế suất của sản phẩm
    assert r.status_code == 201, r.get_json()
    item = fdb.params("INSERT INTO sales_order_item")[0]       # (order, product, qty, unit_price, vat_rate)
    assert item[2] == 3 and item[3] == Decimal("33333.33") and item[4] == Decimal("10.00")
    assert fdb.sql("INSERT INTO audit_log")


def _order_row(status):
    return {"id": 1, "Status": status, "CustomerCode": "C1"}


def test_customer_cannot_cancel_an_accepted_order(client, fdb, make_token):
    _as(fdb, "customer", customer_id="C1")
    fdb.when(ORDER_LOCK, [_order_row("Accepted")])
    tok = make_token("cust1", "customer", customer_id="C1")
    r = client.patch("/api/orders/ORD1/status", json={"Status": "Cancelled"}, headers=auth(tok))
    assert r.status_code == 403
    assert not fdb.sql("UPDATE sales_order SET status")


def test_customer_cannot_touch_another_customers_order(client, fdb, make_token):
    _as(fdb, "customer", customer_id="C2")
    fdb.when(ORDER_LOCK, [_order_row("Pending")])             # đơn của C1
    tok = make_token("cust2", "customer", customer_id="C2")
    r = client.patch("/api/orders/ORD1/status", json={"Status": "Cancelled"}, headers=auth(tok))
    assert r.status_code == 403


def test_admin_cancelling_accepted_order_restores_stock_to_origin_warehouse(client, fdb, make_token):
    _as(fdb, "admin")
    fdb.when(ORDER_LOCK, [_order_row("Accepted")])
    fdb.when("FROM sales_return WHERE order_id", [])
    fdb.when("SELECT id FROM app_user WHERE username", [{"id": 1}])
    fdb.when("FROM stock_movement m JOIN sales_shipment s",
             [{"warehouse_id": 2, "product_id": 5, "qty": Decimal(2)}])
    fdb.when("FROM stock_balance WHERE warehouse_id=%s AND product_id=%s FOR UPDATE",
             [{"id": 9, "on_hand": 5, "reserved": 0}])
    r = client.patch("/api/orders/ORD1/status", json={"Status": "Cancelled"}, headers=auth(make_token()))
    assert r.status_code == 200, r.get_json()
    upd = fdb.params("UPDATE stock_balance SET on_hand")
    assert upd and upd[0] == (7, 9)                                    # 5 + 2, đúng dòng số dư của kho gốc
    move = fdb.params("INSERT INTO stock_movement")
    assert move and "IssueReversal" in move[0] and 2 in move[0]
    assert fdb.sql("UPDATE sales_invoice SET status='Cancelled'")      # hóa đơn bị hủy cùng đơn
    audit = fdb.params("INSERT INTO audit_log")
    assert any("ORDER_STATUS_CHANGED" in p and "Accepted" in p and "Cancelled" in p for p in audit)
    assert "commit" in fdb.events


def test_cancel_blocked_when_active_return_exists(client, fdb, make_token):
    _as(fdb, "admin")
    fdb.when(ORDER_LOCK, [_order_row("Accepted")])
    fdb.when("FROM sales_return WHERE order_id", [{"1": 1}])
    fdb.when("SELECT id FROM app_user WHERE username", [{"id": 1}])
    r = client.patch("/api/orders/ORD1/status", json={"Status": "Cancelled"}, headers=auth(make_token()))
    assert r.status_code == 409
    assert not fdb.sql("INSERT INTO stock_movement")


def test_return_requires_completed_order(client, fdb, make_token):
    _as(fdb, "customer", customer_id="C1")
    fdb.when(ORDER_LOCK, [_order_row("Accepted")])
    tok = make_token("cust1", "customer", customer_id="C1")
    r = client.post("/api/returns", json={"OriginalOrderID": "ORD1", "Quantity": 1, "Reason": "Lỗi"},
                    headers=auth(tok))
    assert r.status_code == 409
    assert "Completed" in r.get_json()["error"]


def _return_rules(fdb, status="Pending"):
    fdb.when(RETURN_LOCK, [{"id": 1, "order_id": 1, "status": status, "OrderCode": "ORD1"}])
    fdb.when("SELECT id FROM app_user WHERE username", [{"id": 1}])


def test_return_refund_includes_vat(client, fdb, make_token):
    _as(fdb, "admin")
    _return_rules(fdb)
    fdb.when("FROM sales_return_item ri JOIN sales_order_item oi",
             [{"order_item_id": 1, "quantity": 1, "line_qty": 4, "line_net": Decimal("400000"),
               "vat_amount": Decimal("40000")}])
    fdb.when("FROM sales_return_item x JOIN sales_return r", [{"n": 0}])
    r = client.patch("/api/returns/RTN1/status", json={"Status": "Approved"}, headers=auth(make_token()))
    assert r.status_code == 200, r.get_json()
    assert r.get_json()["RefundAmount"] == 110000.0                    # 1/4 của (400.000 + 40.000)
    assert fdb.params("UPDATE sales_return_item SET refund_amount")[0][0] == Decimal("110000.00")


def test_received_returns_count_toward_return_limit(client, fdb, make_token):
    _as(fdb, "admin")
    _return_rules(fdb)
    fdb.when("FROM sales_return_item ri JOIN sales_order_item oi",
             [{"order_item_id": 1, "quantity": 1, "line_qty": 2, "line_net": Decimal("200"),
               "vat_amount": Decimal("20")}])
    fdb.when("FROM sales_return_item x JOIN sales_return r", [{"n": 2}])   # 2 sp đã Approved/Received
    r = client.patch("/api/returns/RTN2/status", json={"Status": "Approved"}, headers=auth(make_token()))
    assert r.status_code == 409


def test_receive_return_does_not_guess_a_warehouse(client, fdb, make_token):
    _as(fdb, "admin")
    fdb.when(RETURN_LOCK, [{"id": 1, "order_id": 1, "status": "Approved", "OrderCode": "ORD1",
                            "product_id": 5, "quantity": 1}])
    fdb.when("FROM stock_movement m JOIN sales_shipment s", [])        # không truy ra kho xuất gốc
    r = client.post("/api/returns/RTN1/receive", json={}, headers=auth(make_token()))
    assert r.status_code == 409
    assert not fdb.sql("UPDATE stock_balance SET")
