from conftest import account_row, auth


def _mgr(fdb, make_token):
    fdb.when("FROM user u", [account_row(role="org_manager", org_id="ORG1")])
    return make_token("boss", "org_manager", organization_id="ORG1")


def test_manager_cannot_modify_another_manager(client, fdb, make_token):
    tok = _mgr(fdb, make_token)
    fdb.when("SELECT UserID, Role FROM user", [{"UserID": 2, "Role": "org_manager"}])
    r = client.put("/api/organizations/members/other_boss", json={"Password": "a-very-long-pass-1"},
                   headers=auth(tok))
    assert r.status_code == 403
    assert not fdb.sql("UPDATE user SET")


def test_manager_can_reset_staff_password_and_it_revokes_old_tokens(client, fdb, make_token):
    tok = _mgr(fdb, make_token)
    fdb.when("SELECT UserID, Role FROM user", [{"UserID": 3, "Role": "org_staff"}])
    r = client.put("/api/organizations/members/staff1", json={"Password": "cum tu mat khau dai"},
                   headers=auth(tok))
    assert r.status_code == 200, r.get_json()
    assert "PasswordChangedAt=UTC_TIMESTAMP()" in fdb.sql("UPDATE user SET")[0]
    assert fdb.sql("INSERT INTO audit_log")


def test_manager_cannot_deactivate_or_reset_self_via_member_api(client, fdb, make_token):
    tok = _mgr(fdb, make_token)
    fdb.when("SELECT UserID, Role FROM user", [{"UserID": 1, "Role": "org_manager"}])
    r = client.put("/api/organizations/members/boss", json={"Password": "cum tu mat khau dai"},
                   headers=auth(tok))
    assert r.status_code == 403


def test_add_member_rejects_weak_password(client, fdb, make_token):
    tok = _mgr(fdb, make_token)
    r = client.post("/api/organizations/members",
                    json={"Username": "newbie", "Password": "password123", "FullName": "A"}, headers=auth(tok))
    assert r.status_code == 400


def test_change_password_wrong_current_is_403(client, fdb, make_token):
    import bcrypt
    fdb.when("FROM user u", [account_row(role="admin")])
    fdb.when("SELECT PasswordHash FROM user",
             [{"PasswordHash": bcrypt.hashpw(b"right-password-123", bcrypt.gensalt(4)).decode()}])
    r = client.post("/api/auth/change-password",
                    json={"current_password": "wrong-password-123", "new_password": "brand new long phrase"},
                    headers=auth(make_token()))
    assert r.status_code == 403
    assert not fdb.sql("UPDATE user SET PasswordHash")


def test_change_password_success_revokes_current_token(client, fdb, make_token):
    import bcrypt
    import app as app_module
    fdb.when("FROM user u", [account_row(role="admin")])
    fdb.when("SELECT PasswordHash FROM user",
             [{"PasswordHash": bcrypt.hashpw(b"right-password-123", bcrypt.gensalt(4)).decode()}])
    r = client.post("/api/auth/change-password",
                    json={"current_password": "right-password-123", "new_password": "brand new long phrase"},
                    headers=auth(make_token()))
    assert r.status_code == 200, r.get_json()
    assert "PasswordChangedAt=UTC_TIMESTAMP()" in fdb.sql("UPDATE user SET PasswordHash")[0]
    assert fdb.sql("INSERT IGNORE INTO token_blacklist")
    assert len(app_module._BLACKLISTED_JTIS) == 1


def test_change_password_rejects_same_or_weak(client, fdb, make_token):
    fdb.when("FROM user u", [account_row(role="admin")])
    for new in ("short", "right-password-123"):
        r = client.post("/api/auth/change-password",
                        json={"current_password": "right-password-123", "new_password": new},
                        headers=auth(make_token()))
        assert r.status_code == 400


def test_audit_logs_admin_only(client, fdb, make_token):
    fdb.when("FROM user u", [account_row(role="customer", customer_id="C1")])
    tok = make_token("c", "customer", customer_id="C1")
    assert client.get("/api/audit-logs", headers=auth(tok)).status_code == 403


def test_login_blocked_for_inactive_org_and_logged(client, fdb):
    import bcrypt
    fdb.when("SELECT * FROM user WHERE Username", [{
        "Username": "an", "PasswordHash": bcrypt.hashpw(b"right-password-123", bcrypt.gensalt(4)).decode(),
        "Status": "Active", "Role": "org_staff", "OrganizationID": "ORG1", "CustomerID": None, "FullName": "An"}])
    fdb.when("FROM organizations WHERE OrganizationID",
             [{"OrganizationID": "ORG1", "OrganizationCode": "X", "OrganizationName": "X", "Status": "Inactive"}])
    r = client.post("/api/auth/login", json={"username": "an", "password": "right-password-123"})
    assert r.status_code == 403
    assert any("LOGIN_BLOCKED" in p for p in fdb.params("INSERT INTO audit_log"))


def test_customer_login_respects_inactive_status(client, fdb):
    import bcrypt
    fdb.when("SELECT * FROM user WHERE CustomerID", [{
        "Username": "cust1", "PasswordHash": bcrypt.hashpw(b"right-password-123", bcrypt.gensalt(4)).decode(),
        "Status": "Inactive", "Role": "customer", "CustomerID": "C1"}])
    r = client.post("/api/auth/customer-login", json={"customer_id": "C1", "password": "right-password-123"})
    assert r.status_code == 403


def test_failed_login_is_audited(client, fdb):
    fdb.when("SELECT * FROM user WHERE Username", [])
    r = client.post("/api/auth/login", json={"username": "ghost", "password": "whatever-1234"})
    assert r.status_code == 401
    assert any("LOGIN_FAILED" in p for p in fdb.params("INSERT INTO audit_log"))
