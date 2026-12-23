"""Phase 3.0: chặn mặc định. Vai trò lạ không gọi được gì; route chưa khai báo không ai gọi được."""
import re

import bcrypt
import pytest

import app as app_module
from conftest import account_row, auth

SESSION_SQL = "u.password_changed_at AS PasswordChangedAt"
KNOWN_ROLES = ("admin", "org_manager", "org_staff", "customer", "supplier")
# Toàn bộ những gì tài khoản nhà cung cấp được gọi; thêm mục vào đây là một quyết định bảo mật
SUPPLIER_MAY = {
    ("GET", "/api/auth/me"), ("POST", "/api/auth/logout"), ("POST", "/api/auth/change-password"),
    ("GET", "/api/supplier/me"), ("GET", "/api/supplier/purchase-orders"),
    ("GET", "/api/supplier/purchase-orders/X1"),
    ("POST", "/api/supplier/purchase-orders/X1/respond"),
    ("POST", "/api/supplier/purchase-orders/X1/propose-date"),
    ("GET", "/api/supplier/rfqs"), ("GET", "/api/supplier/rfqs/X1"),
    ("POST", "/api/supplier/rfqs/X1/quotes"),
}


def _protected_routes():
    """(method, path) của mọi API cần đăng nhập, điền tham số giả."""
    out = []
    for rule in app_module.app.url_map.iter_rules():
        if not rule.rule.startswith("/api/") or rule.rule in app_module.PUBLIC_PATHS:
            continue
        path = re.sub(r"<int:[^<>]+>", "1", rule.rule)
        path = re.sub(r"<[^<>]+>", "X1", path)
        out.extend((m, path) for m in sorted(rule.methods - {"HEAD", "OPTIONS"}))
    return out


@pytest.mark.parametrize("role", ["vendor", "auditor", "", "ADMIN"])
def test_unknown_role_is_denied_everywhere(client, fdb, make_token, role):
    """Tài khoản còn hoạt động, token khớp DB, nhưng vai trò không nằm trong danh sách."""
    fdb.when(SESSION_SQL, lambda: [account_row(role=role, customer_id="C1")])
    leaked = []
    for method, path in _protected_routes():
        # token mới mỗi lần: gọi trúng /logout sẽ thu hồi token đang dùng
        token = make_token("ncc", role, customer_id="C1", organization_id="C1", supplier_id="S1")
        r = client.open(path, method=method, headers=auth(token), json={})
        if r.status_code != 403:
            leaked.append((method, path, r.status_code))
    assert leaked == []
    # không câu SQL nghiệp vụ nào được chạy: chỉ có kiểm token thu hồi và kiểm phiên
    assert [s for s, _ in fdb.executed if SESSION_SQL not in s and "revoked_token" not in s] == []


def test_every_route_declares_its_roles():
    from access import ENDPOINT_ROLES
    declared = set(ENDPOINT_ROLES)
    actual = {r.endpoint for r in app_module.app.url_map.iter_rules()
              if r.rule.startswith("/api/") and r.rule not in app_module.PUBLIC_PATHS}
    assert actual - declared == set(), "route chưa khai báo quyền"
    assert declared - actual == set(), "chính sách trỏ tới route không tồn tại"
    for endpoint, roles in ENDPOINT_ROLES.items():
        assert roles and set(roles) <= set(KNOWN_ROLES), endpoint


def test_undeclared_route_is_denied_even_for_admin(client, fdb, make_token, monkeypatch):
    import access
    monkeypatch.delitem(access.ENDPOINT_ROLES, "get_suppliers")
    fdb.when(SESSION_SQL, [account_row(role="admin")])
    assert client.get("/api/suppliers", headers=auth(make_token())).status_code == 403
    assert fdb.sql("FROM supplier") == []


def test_unknown_role_cannot_log_in(client, fdb):
    hashed = bcrypt.hashpw(b"Mat-khau-thu-1", bcrypt.gensalt(4)).decode()
    fdb.when("FROM app_user u", [{"UserID": 9, "Username": "ncc", "PasswordHash": hashed, "Role": "vendor",
                                  "UStatus": "Active", "AccountType": "supplier", "CustomerCode": None, "CustomerStatus": None,
                                  "FullName": "NCC", "Email": None}])
    r = client.post("/api/auth/login", json={"username": "ncc", "password": "Mat-khau-thu-1"})
    assert r.status_code == 403
    assert "access_token" not in r.get_json()


def test_locked_account_old_token_is_rejected_on_every_route(client, fdb, make_token):
    fdb.when(SESSION_SQL, lambda: [account_row(role="admin", status="Locked")])
    for method, path in _protected_routes():
        token = make_token()
        assert client.open(path, method=method, headers=auth(token), json={}).status_code == 401, (method, path)


ADMIN_ONLY = ["/api/suppliers", "/api/warehouses", "/api/customers", "/api/purchase-orders",
              "/api/purchase-requisitions", "/api/inventory/transactions", "/api/audit-logs",
              "/api/admin/users", "/api/atp?product_id=P1", "/api/stocktake-sessions", "/api/rfqs", "/api/rfqs/X1"]

ADMIN_ONLY_WRITES = [("post", "/api/orders/X1/shipments"), ("patch", "/api/shipments/X1/status"),
                     ("post", "/api/orders/X1/close-short"), ("post", "/api/warehouses/W1/locations"),
                     ("patch", "/api/warehouses/W1/locations/A"), ("post", "/api/warehouses/W1/transfers"),
                     ("get", "/api/warehouses/W1/locations"),
                     ("patch", "/api/products/P1/tracking"), ("post", "/api/lots/write-off"),
                     ("get", "/api/lots"), ("get", "/api/lots/trace")]


@pytest.mark.parametrize("role", ["org_manager", "org_staff", "customer"])
def test_existing_customer_side_roles_still_cannot_reach_internal_data(client, fdb, make_token, role):
    is_org = role.startswith("org")
    fdb.when(SESSION_SQL, lambda: [account_row(role=role, org_id="O1" if is_org else None,
                                               customer_id="O1" if is_org else "C1")])
    token = make_token("u", role, **({"organization_id": "O1"} if is_org else {"customer_id": "C1"}))
    for path in ADMIN_ONLY:
        assert client.get(path, headers=auth(token)).status_code == 403, path
    for path in ["/api/products", "/api/inventory", "/api/orders", "/api/returns"]:
        fdb.when("FROM", [])
        assert client.get(path, headers=auth(token)).status_code == 200, path


# ── Phase 3.1: tài khoản nhà cung cấp ──────────────────────────────────────
def _supplier_row(**kw):
    return account_row(role="supplier", supplier_id=kw.pop("supplier_id", "S1"),
                       supplier_status=kw.pop("supplier_status", "Active"), **kw)


def test_supplier_reaches_only_its_own_endpoints(client, fdb, make_token):
    fdb.when(SESSION_SQL, lambda: [_supplier_row()])
    fdb.when("FROM supplier WHERE code", lambda: [{"id": 1}])     # handler tự tra mã nhà cung cấp
    allowed = set()
    for method, path in _protected_routes():
        token = make_token("ncc", "supplier", supplier_id="S1")
        r = client.open(path, method=method, headers=auth(token), json={})
        if r.status_code != 403:
            allowed.add((method, path))
    assert allowed == SUPPLIER_MAY


@pytest.mark.parametrize("role", ["admin", "org_manager", "org_staff", "customer"])
def test_supplier_endpoints_are_closed_to_other_roles(client, fdb, make_token, role):
    is_org = role.startswith("org")
    fdb.when(SESSION_SQL, lambda: [account_row(role=role, org_id="O1" if is_org else None,
                                               customer_id="O1" if is_org else "C1")])
    token = make_token("u", role, **({"organization_id": "O1"} if is_org else {"customer_id": "C1"}))
    assert client.get("/api/supplier/purchase-orders", headers=auth(token)).status_code == 403


@pytest.mark.parametrize("row,expected", [
    ({"status": "Locked"}, 401),
    ({"supplier_status": "Inactive"}, 403),
    ({"supplier_status": None}, 403),
    ({"supplier_id": "S2"}, 401),
    ({"supplier_id": None}, 401),
])
def test_supplier_session_is_checked_on_every_request(client, fdb, make_token, row, expected):
    fdb.when(SESSION_SQL, [_supplier_row(**row)])
    token = make_token("ncc", "supplier", supplier_id="S1")
    assert client.get("/api/supplier/purchase-orders", headers=auth(token)).status_code == expected


@pytest.mark.parametrize("role", ["org_manager", "org_staff", "customer", "supplier"])
def test_only_admin_moves_goods(client, fdb, make_token, role):
    supplier = role == "supplier"
    fdb.when(SESSION_SQL, lambda: [_supplier_row() if supplier else account_row(role=role, org_id="C1", customer_id="C1")])
    for method, path in ADMIN_ONLY_WRITES:
        token = make_token("u", role, customer_id="C1", organization_id="C1", supplier_id="S1")
        assert getattr(client, method)(path, headers=auth(token), **({} if method == "get" else {"json": {}})).status_code == 403, (role, path)
