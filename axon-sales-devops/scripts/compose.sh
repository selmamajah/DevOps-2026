#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ ! -f .env ]]; then
  ./scripts/bootstrap.sh
fi

COMPOSE_FILES=(-f deploy/compose.db.yml -f deploy/compose.yml)
while [[ $# -gt 0 ]]; do
  case "$1" in
    --dev) COMPOSE_FILES+=(-f deploy/compose.dev.yml); shift ;;
    --obs) COMPOSE_FILES+=(-f deploy/compose.observability.yml); shift ;;
    --logging) COMPOSE_FILES+=(-f deploy/compose.logging.yml); shift ;;
    --all) COMPOSE_FILES+=(-f deploy/compose.observability.yml -f deploy/compose.logging.yml); shift ;;
    *) break ;;
  esac
done

exec docker compose --env-file .env "${COMPOSE_FILES[@]}" "$@"
