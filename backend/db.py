import logging
import os
import threading

import mysql.connector
from mysql.connector import pooling

_log = logging.getLogger(__name__)
_pool = None
_pool_lock = threading.Lock()

def _config():
    # VULN-09 fix: no hardcoded fallbacks — all credentials must come from env vars
    host = os.environ.get("DB_HOST")
    if not host:
        raise EnvironmentError("DB_HOST is not set in environment variables")
    port_str = os.environ.get("DB_PORT")
    if not port_str:
        raise EnvironmentError("DB_PORT is not set in environment variables")
    user = os.environ.get("DB_USER")
    if not user:
        raise EnvironmentError("DB_USER is not set in environment variables")
    password = os.environ.get("DB_PASSWORD")
    if password is None:
        raise EnvironmentError("DB_PASSWORD is not set in environment variables")
    database = os.environ.get("DB_NAME")
    if not database:
        raise EnvironmentError("DB_NAME is not set in environment variables")
    return dict(
        host=host,
        port=int(port_str),
        user=user,
        password=password,
        database=database,
        connection_timeout=30,
        # Cloud (TiDB/Aiven) bắt buộc TLS. Chỉ tắt cho DB cục bộ khi DB_SSL_DISABLED=1 (test).
        ssl_disabled=os.environ.get("DB_SSL_DISABLED") == "1",
    )


def _pool_size():
    try:
        n = int(os.environ.get("DB_POOL_SIZE", "5"))
    except ValueError:
        n = 5
    return max(0, min(n, 32))  # 0 = tắt pool; 32 là trần của mysql-connector


def _get_pool():
    """Tạo pool một lần cho mỗi tiến trình. Mỗi request Flask mở 3-4 kết nối (kiểm tra token,
    kiểm tra phiên tài khoản, nghiệp vụ, audit); mở mới + bắt tay TLS mỗi lần là nguồn chậm chính."""
    global _pool
    if _pool is None:
        with _pool_lock:
            if _pool is None:
                _pool = pooling.MySQLConnectionPool(
                    pool_name="sc7", pool_size=_pool_size(), pool_reset_session=True, **_config()
                )
    return _pool


def get_connection():
    """Lấy kết nối từ pool; conn.close() trả nó về pool (và rollback giao dịch dở).
    Pool cạn hoặc DB_POOL_SIZE=0 thì mở kết nối riêng như trước để không bao giờ chặn request."""
    if _pool_size() == 0:
        return mysql.connector.connect(**_config())
    try:
        return _get_pool().get_connection()
    except pooling.PoolError:
        _log.warning("Pool kết nối cạn, mở kết nối riêng")
        return mysql.connector.connect(**_config())