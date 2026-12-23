"""TiDB báo tranh chấp khóa bằng mã chung 1105: người dùng phải được mời thử lại, không phải lỗi 500."""
import mysql.connector

import app as app_module


def handle(errno, msg):
    with app_module.app.app_context():
        response, status = app_module.handle_mysql_error(mysql.connector.Error(msg=msg, errno=errno))
    return status, response.get_json()


def test_tidb_lock_retry_limit_is_a_conflict():
    status, body = handle(1105, "pessimistic lock retry limit reached")
    assert status == 409 and "thử lại" in body["error"]


def test_other_unknown_errors_stay_500():
    assert handle(1105, "something else broke")[0] == 500
