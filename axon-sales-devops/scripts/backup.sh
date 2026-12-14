#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
set -a
. ./.env
set +a

mkdir -p backups
STAMP="$(date +%Y%m%d-%H%M%S)"
OUT="backups/classicmodels-$STAMP.sql"

docker exec -e MYSQL_PWD="$DB_ROOT_PASSWORD" axon-db \
  mysqldump -uroot --single-transaction --routines --triggers classicmodels > "$OUT"
sha256sum "$OUT" > "$OUT.sha256"
echo "backup: $OUT"
cat "$OUT.sha256"
