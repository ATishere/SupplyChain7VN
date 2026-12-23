"""Chạy các file db_v2/migrations/NNN_ten.sql chưa có trong bảng schema_version.

    python db_v2/migrate.py            # áp dụng
    python db_v2/migrate.py --status   # chỉ liệt kê, không ghi

Đọc DB_* như app (biến môi trường hoặc .env). DB mới: nạp schema_v2.sql trước rồi chạy file này.
Sao lưu trước khi chạy trên dữ liệu thật. DDL tự commit nên một file lỗi giữa chừng không tự hoàn tác:
file migration phải chạy lại được hoặc chỉ chứa một thay đổi. Câu lệnh kết thúc bằng ';' ở cuối dòng.
"""
import re
import sys
from pathlib import Path

# "Ràng buộc không tồn tại": MariaDB, MySQL (CHECK / CONSTRAINT). Cho phép bỏ rồi tạo lại được nhiều lần.
LOCK_NAME = "sc7_migrate"             # hai người chạy cùng lúc sẽ làm hỏng nhau

MISSING_CONSTRAINT = {1091, 3821, 3940}
DROP_CONSTRAINT = re.compile(r"ALTER\s+TABLE\s+\w+\s+DROP\s+CONSTRAINT\s+\w+", re.IGNORECASE)

BACKEND = Path(__file__).resolve().parent.parent
MIGRATIONS = Path(__file__).resolve().parent / "migrations"


def list_migrations(folder=MIGRATIONS):
    found = {}
    for path in sorted(folder.glob("*.sql")):
        match = re.fullmatch(r"(\d{3})_\w+\.sql", path.name)
        if not match:
            raise SystemExit(f"Tên file migration không hợp lệ: {path.name}")
        version = int(match.group(1))
        if version in found:
            raise SystemExit(f"Trùng số migration: {version:03d}")
        found[version] = path
    return sorted(found.items())


def split_statements(sql):
    lines = [line for line in sql.splitlines() if not line.lstrip().startswith("--")]
    return [s.strip() for s in re.split(r";[ \t]*(?:\n|$)", "\n".join(lines)) if s.strip()]


def applied_versions(cursor):
    cursor.execute("SELECT COUNT(*) FROM information_schema.tables "
                   "WHERE table_schema = DATABASE() AND table_name = 'schema_version'")
    if not cursor.fetchone()[0]:
        return set()
    cursor.execute("SELECT version FROM schema_version")
    return {row[0] for row in cursor.fetchall()}


def migrate(conn, status_only=False, out=print):
    cursor = conn.cursor()
    locked = False
    try:
        if not status_only:
            cursor.execute("SELECT GET_LOCK(%s, 0)", (LOCK_NAME,))
            locked = cursor.fetchall()[0][0] == 1
            if not locked:
                raise SystemExit("Đang có một lần migrate khác chạy trên CSDL này.")
        cursor.execute("SELECT COUNT(*) FROM information_schema.tables "
                       "WHERE table_schema = DATABASE() AND table_name = 'app_user'")
        if not cursor.fetchone()[0]:
            raise SystemExit("CSDL chưa có schema v2: nạp db_v2/schema_v2.sql (hoặc migrate_v1_to_v2.sql) trước.")
        done = applied_versions(cursor)
        pending = [(v, p) for v, p in list_migrations() if v not in done]
        for version, path in pending:
            if status_only:
                out(f"Chưa chạy: {path.name}")
                continue
            for statement in split_statements(path.read_text(encoding="utf-8")):
                try:
                    cursor.execute(statement)
                except Exception as error:
                    if not (DROP_CONSTRAINT.fullmatch(statement) and getattr(error, "errno", None) in MISSING_CONSTRAINT):
                        raise
            cursor.execute("INSERT INTO schema_version (version, name) VALUES (%s, %s)", (version, path.stem))
            conn.commit()
            out(f"Đã chạy: {path.name}")
        if not pending:
            out("Không có migration mới.")
        return [v for v, _ in pending]
    finally:
        if locked:
            cursor.execute("SELECT RELEASE_LOCK(%s)", (LOCK_NAME,))
            cursor.fetchall()
        cursor.close()


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    argv = sys.argv[1:] if argv is None else argv
    sys.path.insert(0, str(BACKEND))
    from dotenv import load_dotenv
    load_dotenv(BACKEND / ".env")
    from db import get_connection

    conn = get_connection()
    try:
        migrate(conn, status_only="--status" in argv)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
