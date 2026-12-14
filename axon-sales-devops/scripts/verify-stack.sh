#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

fail() { echo "FAIL: $*" >&2; exit 1; }

echo "== dashboard health"
curl -sf http://127.0.0.1:8080/healthz >/dev/null || fail "dashboard health"

echo "== prometheus ready"
curl -sf http://127.0.0.1:9090/-/ready >/dev/null || fail "prometheus"

echo "== grafana health"
curl -sf http://127.0.0.1:3000/api/health >/dev/null || fail "grafana"

echo "== targets up"
python3 - <<'EOF'
import json, urllib.request
data = json.load(urllib.request.urlopen("http://127.0.0.1:9090/api/v1/targets", timeout=5))
active = data["data"]["activeTargets"]
down = [t["labels"].get("job") for t in active if t["health"] != "up"]
print(f"targets={len(active)} down={down}")
if down:
    raise SystemExit(1)
EOF

echo "== log streams"
python3 - <<'PY'
import json, urllib.parse, urllib.request
q = urllib.parse.quote('{job="fluent-bit"}')
url = f"http://127.0.0.1:3100/loki/api/v1/query_range?query={q}&limit=1"
try:
    data = json.load(urllib.request.urlopen(url, timeout=5))
    n = len(data.get("data", {}).get("result", []))
except Exception as exc:
    print("loki error:", exc); n = 0
print(f"streams={n}")
raise SystemExit(0 if n > 0 else 1)
PY

echo "== bind address"
ss -ltn | grep -E ':(8080|3000|9090|3001|5000)\b' | grep -v '127.0.0.1' && fail "ada port non-loopback"
echo "semua port loopback"

echo "OK"
