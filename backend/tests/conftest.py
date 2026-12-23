"""Hạ tầng test KHÔNG đụng DB thật.

`FakeDB` thay `db.get_connection`: trả về kết nối giả ghi lại mọi câu SQL và trả dữ liệu
theo luật (chuỗi con của SQL -> dòng kết quả). Nhờ vậy test chạy được mà không cần MySQL
và không bao giờ chạm vào DB cloud trong .env.
"""
import os
import sys

# Phải đặt TRƯỚC khi import app (app đọc env ngay lúc import)
os.environ["JWT_SECRET_KEY"] = "test-secret-key-test-secret-key-0123456789"
os.environ["DB_HOST"] = "unused"
os.environ["DB_PORT"] = "3306"
os.environ["DB_USER"] = "unused"
os.environ["DB_PASSWORD"] = ""
os.environ["DB_NAME"] = "unused"
os.environ["CORS_ORIGINS"] = "http://localhost:3000"

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest


class FakeCursor:
    def __init__(self, db, dictionary=False):
        self.db = db
        self._rows = []
        self.rowcount = 1
        self.lastrowid = 1

    def execute(self, sql, params=None):
        flat = " ".join(sql.split())
        self.db.executed.append((flat, params))
        self._rows = []
        for needle, rows in self.db.rules:
            if needle in flat:
                self._rows = list(rows() if callable(rows) else rows)
                break
        return None

    def fetchone(self):
        return self._rows.pop(0) if self._rows else None

    def fetchall(self):
        rows, self._rows = self._rows, []
        return rows

    def close(self):
        pass


class FakeConn:
    def __init__(self, db):
        self.db = db

    def cursor(self, dictionary=False, **kw):
        return FakeCursor(self.db, dictionary)

    def start_transaction(self, **kw):
        self.db.events.append("start")

    def commit(self):
        self.db.events.append("commit")

    def rollback(self):
        self.db.events.append("rollback")

    def close(self):
        pass


class FakeDB:
    def __init__(self):
        self.rules = []      # [(needle, rows)] khớp theo thứ tự thêm vào
        self.executed = []
        self.events = []

    def when(self, needle, rows):
        self.rules.append((needle, rows))
        return self

    def sql(self, needle):
        return [s for s, _ in self.executed if needle in s]

    def params(self, needle):
        return [p for s, p in self.executed if needle in s]


_FAKE = {"db": FakeDB()}


def _fake_get_connection():
    return FakeConn(_FAKE["db"])


# Vá get_connection TRƯỚC khi import app (init_* chạy lúc import)
import db as _db_module
_db_module.get_connection = _fake_get_connection
import app as app_module  # noqa: E402
app_module.get_connection = _fake_get_connection
app_module.limiter.enabled = False


@pytest.fixture
def fdb():
    _FAKE["db"] = FakeDB()
    app_module._BLACKLISTED_JTIS.clear()
    return _FAKE["db"]


@pytest.fixture
def client(fdb):
    app_module.app.config["TESTING"] = True
    return app_module.app.test_client()


@pytest.fixture
def make_token():
    from flask_jwt_extended import create_access_token

    def _make(username="admin", role="admin", **claims):
        with app_module.app.app_context():
            return create_access_token(identity=username, additional_claims={"role": role, **claims})
    return _make


def account_row(role="admin", status="Active", org_id=None, customer_id=None,
                org_status="Active", password_changed_at=None, supplier_id=None, supplier_status=None):
    return {"Role": role, "Status": status, "OrganizationID": org_id, "CustomerID": customer_id,
            "PasswordChangedAt": password_changed_at, "OrgStatus": org_status,
            "SupplierID": supplier_id, "SupplierStatus": supplier_status}


def auth(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(autouse=True)
def _no_bin_allocation(monkeypatch):
    """DB giả không mô phỏng tồn theo vị trí; phân bổ bin được kiểm trên DB thật (db_v2/tests)."""
    import bins
    monkeypatch.setattr(bins, "apply", lambda *args: None)
