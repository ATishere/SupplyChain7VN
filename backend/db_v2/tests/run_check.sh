#!/usr/bin/env bash
# Dựng DB thử từ đầu và chạy toàn bộ kiểm tra v2:
#   v1 (schema.sql + migration_b2b_v1.sql + fixture) -> schema_v2.sql -> migrate_v1_to_v2.sql -> pytest
# Yêu cầu: Docker, python + pytest + mysql-connector-python.
# Dùng:    bash db_v2/tests/run_check.sh [image] [port]      (mặc định mariadb:10.11, 33907)
#          Dùng mysql:8.0 nếu muốn thử đúng engine của Aiven (cần tải image).
set -euo pipefail
IMAGE="${1:-mariadb:10.11}"
PORT="${2:-33907}"
NAME="${SC7_CHECK_NAME:-sc7-db-check}"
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
RUN() { docker exec -i "$NAME" "$CLI" -uroot -p"$PW" --default-character-set=utf8mb4 "$@"; }

echo "1/4 nạp v1";        RUN < "$BACKEND/schema.sql"; RUN < "$BACKEND/migration_b2b_v1.sql"; RUN < "$HERE/v1_fixture.sql"
echo "2/4 nạp schema v2"; RUN < "$BACKEND/db_v2/schema_v2.sql"
echo "3/4 di trú";        RUN < "$BACKEND/db_v2/migrate_v1_to_v2.sql"
echo "4/4 pytest"
cd "$BACKEND"
SC7_TEST_DB_HOST=127.0.0.1 SC7_TEST_DB_PORT="$PORT" SC7_TEST_DB_USER=root SC7_TEST_DB_PASSWORD="$PW" \
  python -m pytest db_v2/tests/test_db_v2.py -q -p no:cacheprovider
