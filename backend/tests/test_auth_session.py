"""Phiên đăng nhập phải được đối chiếu với DB trên mỗi request."""
from datetime import datetime, timedelta

from conftest import account_row, auth


def _setup(fdb, **row):
    fdb.when("FROM user u LEFT JOIN organizations", [account_row(**row)])
    # route đích không quan trọng: dùng /api/auth/me (cần user row đầy đủ)
    fdb.when("FROM user u LEFT JOIN organizations o ON o.OrganizationID = u.OrganizationID WHERE u.Username",
             [account_row(**row)])


def test_health_is_public(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.get_json() == {"status": "ok"}


def test_no_token_is_401(client):
    assert client.get("/api/suppliers").status_code == 401


def test_deactivated_user_is_cut_off_immediately(client, fdb, make_token):
    fdb.when("FROM user u", [account_row(role="admin", status="Inactive")])
    r = client.get("/api/suppliers", headers=auth(make_token()))
    assert r.status_code == 401


def test_deleted_user_is_rejected(client, fdb, make_token):
    fdb.when("FROM user u", [])
    assert client.get("/api/suppliers", headers=auth(make_token())).status_code == 401


def test_role_changed_after_login_forces_relogin(client, fdb, make_token):
    fdb.when("FROM user u", [account_row(role="org_staff", org_id="ORG1")])
    tok = make_token("an", "org_manager", organization_id="ORG1")
    assert client.get("/api/orders", headers=auth(tok)).status_code == 401


def test_org_change_forces_relogin(client, fdb, make_token):
    fdb.when("FROM user u", [account_row(role="org_staff", org_id="ORG2")])
    tok = make_token("an", "org_staff", organization_id="ORG1")
    assert client.get("/api/orders", headers=auth(tok)).status_code == 401


def test_inactive_organization_is_blocked_with_403(client, fdb, make_token):
    fdb.when("FROM user u", [account_row(role="org_staff", org_id="ORG1", org_status="Inactive")])
    tok = make_token("an", "org_staff", organization_id="ORG1")
    assert client.get("/api/orders", headers=auth(tok)).status_code == 403


def test_token_issued_before_password_change_is_rejected(client, fdb, make_token):
    future = datetime.utcnow() + timedelta(minutes=5)
    fdb.when("FROM user u", [account_row(role="admin", password_changed_at=future)])
    assert client.get("/api/suppliers", headers=auth(make_token())).status_code == 401


def test_valid_admin_passes_the_gate(client, fdb, make_token):
    fdb.when("FROM user u", [account_row(role="admin")])
    fdb.when("FROM supplier", [])
    assert client.get("/api/suppliers", headers=auth(make_token())).status_code == 200


def test_session_check_db_failure_is_fail_closed(client, fdb, make_token, monkeypatch):
    import app as app_module

    def boom():
        raise RuntimeError("db down")
    monkeypatch.setattr(app_module, "get_connection", boom)
    r = client.get("/api/suppliers", headers=auth(make_token()))
    assert r.status_code == 401
