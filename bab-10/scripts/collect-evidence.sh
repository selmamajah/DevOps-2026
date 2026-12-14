#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
set -a
. ./.env
set +a

SHA="$(git rev-parse --short HEAD)"
mkdir -p evidence
TS="$(date -Iseconds)"

curl -sf http://127.0.0.1:9090/api/v1/targets > evidence/prometheus-targets.json || true
curl -sfG --data-urlencode 'query=ALERTS' http://127.0.0.1:9090/api/v1/query > evidence/alerts.json || true
ss -ltn > evidence/ports.txt || true
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8080/healthz > evidence/health.txt || true
curl -sG --data-urlencode 'query={job="fluent-bit"}' --data 'limit=20' \
  http://127.0.0.1:3100/loki/api/v1/query_range > evidence/log-sample.json || true

TARGETS_DOWN="$(python3 - <<'PY'
import json
try:
    d = json.load(open("evidence/prometheus-targets.json"))
    print(sum(1 for t in d["data"]["activeTargets"] if t["health"] != "up"))
except Exception:
    print("-")
PY
)"
LOG_STREAMS="$(python3 - <<'PY'
import json
try:
    d = json.load(open("evidence/log-sample.json"))
    print(len(d["data"]["result"]))
except Exception:
    print("-")
PY
)"

{
  echo "# Evidence manifest"
  echo
  echo "Dibuat: $TS"
  echo
  echo "| Item | Nilai |"
  echo "| --- | --- |"
  echo "| Commit (HEAD) | $SHA |"
  echo "| Image tag | $(docker inspect --format '{{.Config.Image}}' axon-app 2>/dev/null | sed 's#.*:##' || echo '-') |"
  echo "| Image terdeploy | $(docker inspect --format '{{.Config.Image}}' axon-app 2>/dev/null || echo '-') |"
  echo "| Image ID | $(docker inspect --format '{{.Image}}' axon-app 2>/dev/null || echo '-') |"
  echo "| Container app | $(docker inspect --format '{{.State.Status}} / {{.Config.Image}}' axon-app 2>/dev/null || echo '-') |"
  echo "| Health dashboard | $(cat evidence/health.txt 2>/dev/null || echo '-') |"
  echo "| Target down | $TARGETS_DOWN |"
  echo "| Log streams | $LOG_STREAMS |"
  echo "| Non-loopback port | $(grep -E ':(8080|3000|9090|3001|5000|3100)\b' evidence/ports.txt | grep -vc '127.0.0.1' || true) |"
  echo
  echo "## Artefak"
  find evidence -maxdepth 3 -type f | sort | sed 's/^/- /'
} > evidence/manifest.md

echo "manifest: evidence/manifest.md"
