"""Luồng CPR: nhân viên tạo Nháp → manager duyệt nội bộ → admin duyệt → chuyển đơn."""
from decimal import Decimal

from conftest import account_row, auth


def _login_rules(fdb, role, org="ORG1", customer_id=None):
    fdb.when("FROM user u", [account_row(role=role, org_id=org, customer_id=customer_id)])


def _cpr(status, org="ORG1", requested_by=10):
    return {"CPRID": "CPR1", "Status": status, "OrganizationID": org, "CustomerID": "C1",
            "RequestedByUserID": requested_by}


def _create(client, fdb, make_token, role):
    _login_rules(fdb, role)
    fdb.when("SELECT CustomerID FROM customer WHERE OrganizationID", [{"CustomerID": "C1"}])
    fdb.when("SELECT UnitPrice FROM product", [{"UnitPrice": Decimal("33333.33")}])
    fdb.when("LAST_INSERT_ID() AS n", [{"n": 1}])
    fdb.when("SELECT UserID FROM user", [{"UserID": 10}])
    tok = make_token("u1", role, organization_id="ORG1", full_name="U1")
    return client.post("/api/customer-purchase-requests",
                       json={"Items": [{"ProductID": "P1", "Quantity": 3}]}, headers=auth(tok))


def test_staff_request_starts_as_draft(client, fdb, make_token):
    r = _create(client, fdb, make_token, "org_staff")
    assert r.status_code == 201, r.get_json()
    assert r.get_json()["Status"] == "Draft"
    params = fdb.params("INSERT INTO customer_purchase_requests")[0]
    assert "Draft" in params
    assert params[-1] == Decimal("99999.99")          # tổng bằng Decimal, không float


def test_manager_request_goes_straight_to_submitted(client, fdb, make_token):
    r = _create(client, fdb, make_token, "org_manager")
    assert r.status_code == 201
    assert r.get_json()["Status"] == "Submitted"


def _patch(client, fdb, make_token, role, status, cpr, user_id=10, org="ORG1", customer_id=None):
    _login_rules(fdb, role, org=org, customer_id=customer_id)
    fdb.when("FROM customer_purchase_requests WHERE CPRID=%s FOR UPDATE", [cpr])
    fdb.when("SELECT UserID FROM user", [{"UserID": user_id}])
    claims = {"organization_id": org} if role in ("org_manager", "org_staff") else {}
    if customer_id:
        claims["customer_id"] = customer_id
    tok = make_token("u1", role, **claims)
    return client.patch("/api/customer-purchase-requests/CPR1/status", json={"Status": status},
                        headers=auth(tok))


def test_manager_internal_approval_moves_draft_to_submitted(client, fdb, make_token):
    r = _patch(client, fdb, make_token, "org_manager", "Submitted", _cpr("Draft"))
    assert r.status_code == 200, r.get_json()
    assert "Status='Submitted'" in fdb.sql("UPDATE customer_purchase_requests")[0]
    assert any("CPR_STATUS_CHANGED" in p for p in fdb.params("INSERT INTO audit_log"))


def test_internal_approval_only_from_draft(client, fdb, make_token):
    r = _patch(client, fdb, make_token, "org_manager", "Submitted", _cpr("Approved"))
    assert r.status_code == 409


def test_manager_cannot_approve_for_the_central_admin(client, fdb, make_token):
    r = _patch(client, fdb, make_token, "org_manager", "Approved", _cpr("Submitted"))
    assert r.status_code == 403


def test_manager_of_other_org_is_rejected(client, fdb, make_token):
    r = _patch(client, fdb, make_token, "org_manager", "Submitted", _cpr("Draft", org="ORG2"))
    assert r.status_code == 403


def test_admin_cannot_skip_internal_approval(client, fdb, make_token):
    r = _patch(client, fdb, make_token, "admin", "Approved", _cpr("Draft"))
    assert r.status_code == 409          # Draft chưa được tổ chức gửi lên
    r2 = _patch(client, fdb, make_token, "admin", "Submitted", _cpr("Draft"))
    assert r2.status_code == 403         # admin không duyệt nội bộ thay tổ chức


def test_admin_approves_submitted(client, fdb, make_token):
    r = _patch(client, fdb, make_token, "admin", "Approved", _cpr("Submitted"))
    assert r.status_code == 200, r.get_json()


def test_staff_can_cancel_only_own_draft(client, fdb, make_token):
    assert _patch(client, fdb, make_token, "org_staff", "Cancelled", _cpr("Draft", requested_by=10),
                  user_id=10).status_code == 200


def test_staff_cannot_cancel_someone_elses_draft(client, fdb, make_token):
    r = _patch(client, fdb, make_token, "org_staff", "Cancelled", _cpr("Draft", requested_by=99), user_id=10)
    assert r.status_code == 403


def test_staff_cannot_cancel_submitted_or_approve(client, fdb, make_token):
    assert _patch(client, fdb, make_token, "org_staff", "Cancelled", _cpr("Submitted"),
                  user_id=10).status_code == 403
    assert _patch(client, fdb, make_token, "org_staff", "Submitted", _cpr("Draft"),
                  user_id=10).status_code == 403


def test_customer_can_only_cancel(client, fdb, make_token):
    r = _patch(client, fdb, make_token, "customer", "Submitted", _cpr("Draft"), customer_id="C1")
    assert r.status_code == 403


def test_account_cache_skips_repeat_lookups_and_invalidates(client, fdb, make_token, monkeypatch):
    import app as app_module
    monkeypatch.setattr(app_module, "ACCOUNT_CACHE_SECONDS", 60.0)
    app_module.invalidate_account_cache()
    fdb.when("FROM user u", [account_row(role="admin")])
    fdb.when("FROM supplier", [])
    tok = make_token()
    for _ in range(3):
        assert client.get("/api/suppliers", headers=auth(tok)).status_code == 200
    assert len(fdb.sql("FROM user u")) == 1
    app_module.invalidate_account_cache("admin")
    client.get("/api/suppliers", headers=auth(tok))
    assert len(fdb.sql("FROM user u")) == 2
    app_module.invalidate_account_cache()
