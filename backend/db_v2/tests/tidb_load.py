"""Dựng lại database thử trên TiDB CỤC BỘ: xóa, nạp schema_v2.sql. Chỉ chấp nhận host 127.0.0.1/localhost."""
import os
import sys
from pathlib import Path

import mysql.connector

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from migrate import split_statements  # noqa: E402

host = os.environ.get("DB_HOST", "127.0.0.1")
if host not in ("127.0.0.1", "localhost"):
    raise SystemExit("tidb_load.py chỉ chạy với TiDB cục bộ.")
conn = mysql.connector.connect(host=host, port=int(os.environ.get("DB_PORT", "4000")), user="root",
                               password=os.environ.get("DB_PASSWORD", ""), ssl_disabled=True, autocommit=True)
cur = conn.cursor()
cur.execute("SELECT VERSION()")
print(cur.fetchone()[0])
cur.execute("SELECT @@global.tidb_enable_check_constraint")
print("tidb_enable_check_constraint mặc định =", cur.fetchone()[0])
cur.execute("SET GLOBAL tidb_enable_check_constraint = ON")
cur.execute("DROP DATABASE IF EXISTS supplychain7vn")
schema = (Path(__file__).resolve().parent.parent / "schema_v2.sql").read_text(encoding="utf-8")
for statement in split_statements(schema):
    try:
        cur.execute(statement)
    except mysql.connector.Error as error:
        print("LỖI:", error.errno, error.msg, "\n  ", statement[:200])
        raise SystemExit(1)
    if cur.with_rows:
        cur.fetchall()
print("Đã nạp schema_v2.sql")
