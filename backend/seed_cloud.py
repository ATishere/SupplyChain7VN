"""Seed dữ liệu demo B2B lên MySQL Cloud (Aiven), schema v2.

Script này chỉ lo phần kết nối an toàn: nhận host/port/user/database từ CLI hoặc biến môi
trường, kiểm tra DB ĐÃ nạp schema v2, hỏi xác nhận, rồi gọi seed_b2b_demo.main() — nơi
duy nhất chứa logic seed (đi qua chính API của app, nên chứng từ luôn hợp lệ).

Cách dùng:
    export DB_HOST=mysql-xxxxx.aivencloud.com DB_PORT=12345 DB_USER=avnadmin DB_NAME=defaultdb
    export DB_PASSWORD=...            # hoặc để trống, script sẽ hỏi
    export JWT_SECRET_KEY=...         # >= 32 ký tự (app cần để khởi tạo)
    export CORS_ORIGINS=https://<fe>  # app cần để khởi tạo
    python backend/seed_cloud.py [--ssl-ca ca.pem] [--yes]

An toàn:
    - Idempotent: nếu tổ chức demo đã có thì không làm gì.
    - Đặt ADMIN_PASSWORD, ADMIN2_PASSWORD, DEMO_PASSWORD (>= 10 ký tự) nếu không muốn sinh ngẫu nhiên.
    - KHÔNG có --dry-run: seed gọi API, mỗi lời gọi tự commit. Hãy thử trên DB sao lưu
      hoặc DB thử trước (db_v2/tests/run_api_check.sh chạy seed trên container sạch).
    - Cần chạy db_v2/schema_v2.sql (DB mới) hoặc migrate_v1_to_v2.sql (DB cũ) TRƯỚC.
"""

import argparse
import getpass
import os
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import mysql.connector
from dotenv import load_dotenv

# Nạp .env local chỉ để lấy giá trị mặc định; biến môi trường/CLI luôn thắng.
load_dotenv(dotenv_path=BASE_DIR / ".env", override=False)

REQUIRED_TABLES = (
    "customer", "app_user", "product", "stock_balance", "stock_movement", "sales_order",
    "sales_invoice", "purchase_order", "goods_receipt", "doc_sequence", "audit_log",
)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Seed dữ liệu demo B2B (schema v2) lên MySQL Cloud.")
    parser.add_argument("--host", default=os.environ.get("DB_HOST"))
    parser.add_argument("--port", default=os.environ.get("DB_PORT"))
    parser.add_argument("--user", default=os.environ.get("DB_USER"))
    parser.add_argument("--password", default=os.environ.get("DB_PASSWORD"),
                        help="Không truyền sẽ hỏi (không in ra)")
    parser.add_argument("--database", default=os.environ.get("DB_NAME"))
    parser.add_argument("--ssl-ca", dest="ssl_ca", default=os.environ.get("DB_SSL_CA"),
                        help="Đường dẫn CA cert của Aiven (bật verify TLS)")
    parser.add_argument("--yes", "-y", action="store_true", help="Không hỏi xác nhận trước khi ghi")
    args = parser.parse_args(argv)
    missing = [n for n, v in (("host", args.host), ("port", args.port),
                              ("user", args.user), ("database", args.database)) if not v]
    if missing:
        parser.error("Thiếu thông tin kết nối: " + ", ".join(missing))
    if args.password is None:
        args.password = getpass.getpass("DB password: ")
    try:
        args.port = int(args.port)
    except ValueError:
        parser.error("--port phải là số nguyên")
    return args


def preflight(args):
    cfg = {"host": args.host, "port": args.port, "user": args.user, "password": args.password,
           "database": args.database, "connection_timeout": 30, "charset": "utf8mb4", "ssl_disabled": False}
    if args.ssl_ca:
        cfg["ssl_ca"] = args.ssl_ca
        cfg["ssl_verify_cert"] = True
    print(f"Kết nối {args.user}@{args.host}:{args.port}/{args.database} ...")
    conn = mysql.connector.connect(**cfg)
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT TABLE_NAME FROM information_schema.TABLES WHERE TABLE_SCHEMA = DATABASE()")
        existing = {row["TABLE_NAME"] for row in cur.fetchall()}
        missing = [t for t in REQUIRED_TABLES if t not in existing]
        if missing:
            raise SystemExit("Thiếu bảng v2: " + ", ".join(missing) +
                             "\n=> Chạy db_v2/schema_v2.sql (DB mới) hoặc migrate_v1_to_v2.sql (DB cũ) trước.")
        cur.execute("SELECT DATABASE() AS db, VERSION() AS version")
        info = cur.fetchone()
        print(f"  OK — Database: {info['db']} | Server: {info['version']}")
    finally:
        conn.close()


def main(argv=None):
    args = parse_args(argv)
    try:
        preflight(args)
        if not args.yes:
            answer = input(f"\nGhi dữ liệu demo vào DB CLOUD '{args.database}' @ {args.host}? [y/N] ").strip().lower()
            if answer not in ("y", "yes"):
                print("Đã hủy.")
                return 0
        # db.get_connection() đọc DB_* từ môi trường: đẩy giá trị CLI vào đó (không ghi .env)
        os.environ.update({"DB_HOST": args.host, "DB_PORT": str(args.port), "DB_USER": args.user,
                           "DB_PASSWORD": args.password, "DB_NAME": args.database})
        import seed_b2b_demo as demo  # nạp sau khi env đã đúng (app đọc env lúc import)
        demo.main()
        return 0
    except mysql.connector.Error as exc:
        print(f"\nLỖI MySQL: {exc}", file=sys.stderr)
        if getattr(exc, "errno", None) in (1045, 1044):
            print("Gợi ý: sai user/password hoặc user không có quyền trên database này.", file=sys.stderr)
        elif getattr(exc, "errno", None) in (2003, 2013):
            print("Gợi ý: sai host/port hoặc IP chưa được phép (Aiven > Allowed IP).", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
