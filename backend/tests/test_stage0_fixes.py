"""Hồi quy giai đoạn 0 (K01, K02, K05, K06) trên FakeDB."""
import pytest

from conftest import account_row, auth


@pytest.fixture
def admin(fdb, make_token):
    fdb.when("FROM app_user u", [account_row()])
    return auth(make_token())


def test_next_code_is_single_upsert(fdb):
    import app as app_module
    from conftest import FakeConn
    fdb.when("SELECT LAST_INSERT_ID()", [{"n": 7}])
    code = app_module.next_code(FakeConn(fdb).cursor(), "SO", "ORD")
    assert code.startswith("ORD-") and code.endswith("-000007")
    writes = fdb.sql("doc_sequence")
    assert len(writes) == 1 and "ON DUPLICATE KEY UPDATE" in writes[0]


@pytest.mark.parametrize("path,body", [
    ("/api/orders", {"OrderDate": "2026-01-01", "ProductID": "P1", "CustomerID": "C1", "OrderID": "ord-2026-000009"}),
    ("/api/organizations", {"OrganizationName": "X", "OrganizationID": "ORG-2026-000001"}),
    ("/api/customers", {"CustomerID": "org-2026-5 ", "CustomerName": "X", "ContactNumber": "1", "Address": "a"}),
])
def test_system_shaped_codes_are_rejected(client, admin, fdb, path, body):
    fdb.when("SELECT id FROM customer", [{"id": 1}])
    fdb.when("FROM product p", [{"id": 1, "list_price": 10, "rate": 10}])
    r = client.post(path, json=body, headers=admin)
    assert r.status_code == 400 and "YYYY" in r.get_json()["error"]
    assert not fdb.sql("INSERT INTO sales_order") and not fdb.sql("INSERT INTO customer")


def test_stocktake_completion_applies_count_time_difference(client, admin, fdb):
    fdb.when("FROM stocktake_session WHERE code", [{"id": 1, "status": "In_Progress", "warehouse_id": 1}])
    fdb.when("FROM stocktake_item", [{"product_id": 1, "system_qty": 10, "counted_qty": 9},
                                     {"product_id": 2, "system_qty": 5, "counted_qty": None}])
    # đã bán 5 sau khi đếm: tồn hiện tại 5 => 4
    fdb.when("SELECT on_hand FROM stock_balance", [{"on_hand": 5}])
    fdb.when("FROM stock_balance", [{"id": 1, "on_hand": 5, "reserved": 0}])
    r = client.patch("/api/stocktake-sessions/ST1/complete", headers=admin)
    assert r.status_code == 200 and r.get_json()["AdjustedCount"] == 1
    assert fdb.params("UPDATE stock_balance") == [(4, 1)]


def test_second_open_stocktake_is_refused(client, admin, fdb):
    fdb.when("SELECT id FROM warehouse", [{"id": 1}])
    fdb.when("SELECT product_id, on_hand", [{"product_id": 1, "on_hand": 1}])
    fdb.when("SELECT code FROM stocktake_session", [{"code": "ST-OPEN"}])
    fdb.when("SELECT LAST_INSERT_ID()", [{"n": 1}])
    r = client.post("/api/stocktake-sessions", json={"WarehouseID": "W1"}, headers=admin)
    assert r.status_code == 409 and "ST-OPEN" in r.get_json()["error"]
    assert not fdb.sql("INSERT INTO stocktake") and "commit" not in fdb.events


def test_order_detail_is_tenant_scoped(client, fdb, make_token):
    fdb.when("FROM app_user u", [account_row("org_manager", org_id="ORG-A")])
    token = make_token("m", "org_manager", organization_id="ORG-A")
    r = client.get("/api/orders/ORD1", headers=auth(token))
    assert r.status_code == 404
    assert fdb.params("FROM sales_order o JOIN customer cu") == [("ORD1", "ORG-A")]
