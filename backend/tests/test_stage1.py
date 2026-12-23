"""Giai đoạn 1, phần kiểm được không cần DB. Kịch bản đầy đủ: db_v2/tests/test_api_v2.py."""
import os
import sys

import bcrypt
import pytest

from conftest import account_row, auth
from core_utils import parse_int, validate_new_password

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "db_v2"))


@pytest.mark.parametrize("bad", [1.9, "1.5", True, None, "abc", 10 ** 12, "NaN"])
def test_parse_int_rejects_instead_of_truncating(bad):
    with pytest.raises(ValueError):
        parse_int(bad)


def test_parse_int_accepts_integral_values():
    assert [parse_int(v) for v in (3, "4", 5.0, " 6 ")] == [3, 4, 5, 6]


def test_password_limit_is_in_bytes():
    assert validate_new_password("a" * 72) is None
    assert "byte" in validate_new_password("ả" * 25)


def test_long_password_still_verifies_old_hash(fdb):
    import app as app_module
    stored = bcrypt.hashpw(b"x" * 72, bcrypt.gensalt(4))
    assert app_module.check_password("x" * 90, stored)
    assert not app_module.check_password("y" * 90, stored)


@pytest.mark.parametrize("body", [[1], {"a": {"b": 1}}, {"Items": "x"}, {"Items": [1]}, {"Quantity": 1e300}])
def test_malformed_body_is_400(client, fdb, make_token, body):
    fdb.when("FROM app_user u", [account_row()])
    assert client.post("/api/orders", json=body, headers=auth(make_token())).status_code == 400


def test_deleted_individual_customer_session_is_cut(client, fdb, make_token):
    fdb.when("FROM app_user u", [account_row("customer", customer_id="C1", org_status="Inactive")])
    r = client.get("/api/orders", headers=auth(make_token("c", "customer", customer_id="C1")))
    assert r.status_code == 403


def test_migration_files_are_well_formed():
    import migrate
    files = migrate.list_migrations()
    assert files[0][0] == 1
    assert len(migrate.split_statements(files[0][1].read_text(encoding="utf-8"))) == 1
