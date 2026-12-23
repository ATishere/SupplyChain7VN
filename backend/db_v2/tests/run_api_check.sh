#!/usr/bin/env bash
# Dựng DB thử SẠCH (chỉ schema_v2.sql, không cần dữ liệu v1) rồi chạy test tích hợp API Flask.
# Yêu cầu: Docker, python + pytest + toàn bộ requirements.txt của backend.
# Dùng:    bash db_v2/tests/run_api_check.sh [image] [port]      (mặc định mariadb:10.11, 33911)
set -euo pipefail
IMAGE="${1:-mariadb:10.11}"
PORT="${2:-33911}"
NAME="${SC7_CHECK_NAME:-sc7-api-check}"
HERE="$(cd "$(dirname "$0")" && pwd)"
BACKEND="$(cd "$HERE/../.." && pwd)"
PW="$(python -c 'import secrets;print(secrets.token_hex(8))')"   # mật khẩu ngẫu nhiên, chỉ sống cùng container

docker rm -f "$NAME" >/dev/null 2>&1 || true
case "$IMAGE" in
  mysql*) docker run -d --name "$NAME" -e MYSQL_ROOT_PASSWORD="$PW" -p "127.0.0.1:$PORT:3306" "$IMAGE" \
            --character-set-server=utf8mb4 --collation-server=utf8mb4_unicode_ci --default-authentication-plugin=mysql_native_password >/dev/null; CLI=mysql ;;
  *)      docker run -d --name "$NAME" -e MARIADB_ROOT_PASSWORD="$PW" -p "127.0.0.1:$PORT:3306" "$IMAGE" \
            --character-set-server=utf8mb4 --collation-server=utf8mb4_unicode_ci >/dev/null; CLI=mariadb ;;
esac
trap 'docker rm -f "$NAME" >/dev/null 2>&1 || true' EXIT

echo "Chờ DB sẵn sàng..."
for _ in $(seq 1 60); do
  docker exec "$NAME" "$CLI" -uroot -p"$PW" -e "select 1" >/dev/null 2>&1 && break
  sleep 2
done
docker exec -i "$NAME" "$CLI" -uroot -p"$PW" --default-character-set=utf8mb4 < "$BACKEND/db_v2/schema_v2.sql"
export PYTHON_DOTENV_DISABLED=1          # không để .env thật lọt vào test
cd "$BACKEND"
DB_HOST=127.0.0.1 DB_PORT="$PORT" DB_USER=root DB_PASSWORD="$PW" DB_NAME=supplychain7vn DB_SSL_DISABLED=1 \
  python db_v2/migrate.py
SC7_TEST_DB_HOST=127.0.0.1 SC7_TEST_DB_PORT="$PORT" SC7_TEST_DB_USER=root SC7_TEST_DB_PASSWORD="$PW" \
  python -m pytest db_v2/tests/test_api_v2.py -q -p no:cacheprovider -x

# ── Seed demo trên DB sạch rồi đối soát bằng các view thanh tra ──
echo "Kiểm tra seed_b2b_demo.py trên DB sạch..."
docker exec "$NAME" "$CLI" -uroot -p"$PW" -e "DROP DATABASE IF EXISTS supplychain7vn"
docker exec -i "$NAME" "$CLI" -uroot -p"$PW" --default-character-set=utf8mb4 < "$BACKEND/db_v2/schema_v2.sql"
export DB_HOST=127.0.0.1 DB_PORT="$PORT" DB_USER=root DB_PASSWORD="$PW" DB_NAME=supplychain7vn DB_SSL_DISABLED=1 \
       JWT_SECRET_KEY="seed-check-secret-key-seed-check-secret-key-0123" CORS_ORIGINS=http://localhost:3000
python db_v2/migrate.py
python seed_b2b_demo.py
python seed_b2b_demo.py | grep -q "bỏ qua seed"                      # chạy lần 2 phải idempotent
for v in v_stock_reconciliation_drift:"SELECT COUNT(*) FROM v_stock_reconciliation WHERE drift<>0" \
         v_reservation_drift:"SELECT COUNT(*) FROM v_reservation_reconciliation WHERE drift<>0" \
         v_bin_drift:"SELECT COUNT(*) FROM v_bin_reconciliation WHERE drift<>0" \
         v_over_received:"SELECT COUNT(*) FROM v_over_received" \
         v_over_returned:"SELECT COUNT(*) FROM v_over_returned" \
         v_over_shipped:"SELECT COUNT(*) FROM v_over_shipped"; do
  n="$(docker exec "$NAME" "$CLI" -uroot -p"$PW" -N -B supplychain7vn -e "${v#*:}")"
  echo "  ${v%%:*} = $n"; [ "$n" = "0" ]
done
echo "Seed OK"
