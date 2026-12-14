#!/usr/bin/env bash
# Uji restore ke database sementara, lalu hapus.
set -euo pipefail
cd "$(dirname "$0")/.."
set -a
. ./.env
set +a

DUMP="${1:-$(ls -t backups/*.sql | head -1)}"
[[ -f "$DUMP" ]] || { echo "dump tidak ditemukan" >&2; exit 1; }

echo "restore $DUMP ke restore_test"
docker exec -e MYSQL_PWD="$DB_ROOT_PASSWORD" axon-db \
  mysql -uroot -e "DROP DATABASE IF EXISTS restore_test; CREATE DATABASE restore_test;"
docker exec -i -e MYSQL_PWD="$DB_ROOT_PASSWORD" axon-db \
  mysql -uroot restore_test < "$DUMP"

count=$(docker exec -e MYSQL_PWD="$DB_ROOT_PASSWORD" axon-db \
  mysql -uroot -N -e "SELECT COUNT(*) FROM restore_test.customers;")
echo "customers setelah restore: $count"
[[ "$count" == "122" ]] || { echo "jumlah tidak sesuai" >&2; exit 1; }

docker exec -e MYSQL_PWD="$DB_ROOT_PASSWORD" axon-db \
  mysql -uroot -e "DROP DATABASE restore_test;"
echo "restore test: PASS"
