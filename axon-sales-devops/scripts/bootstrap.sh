#!/usr/bin/env bash
# Buat .env dari template dengan password acak. Idempoten: tidak menimpa .env
# yang sudah ada.
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ -f .env ]]; then
  echo ".env sudah ada — tidak diubah."
  exit 0
fi

umask 077
cp .env.example .env

gen() { openssl rand -hex "${1:-16}"; }

sed -i "s/^DB_ROOT_PASSWORD=.*/DB_ROOT_PASSWORD=$(gen)/" .env
sed -i "s/^DB_PASSWORD=.*/DB_PASSWORD=$(gen)/" .env
sed -i "s/^LOG_DB_PASSWORD=.*/LOG_DB_PASSWORD=$(gen)/" .env
sed -i "s/^GRAFANA_ADMIN_PASSWORD=.*/GRAFANA_ADMIN_PASSWORD=$(gen 12)/" .env
sed -i "s/^GITEA_ADMIN_PASSWORD=.*/GITEA_ADMIN_PASSWORD=$(gen 12)/" .env

chmod 600 .env
echo ".env dibuat dengan password acak (mode 600)."
echo "Lihat kredensial Grafana: grep GRAFANA .env"
