#!/usr/bin/env bash
# Pipeline lokal: test -> secret scan -> SAST -> build -> SBOM -> image scan
# -> push -> deploy -> healthcheck. Semua output disimpan di evidence/ci/<sha>/.
set -euo pipefail
cd "$(dirname "$0")/.."
set -a
. ./.env
set +a

SCAN_ONLY=0
[[ "${1:-}" == "--scan-only" ]] && SCAN_ONLY=1

SHA="$(git rev-parse --short HEAD)"
OUT="evidence/ci/$SHA"
mkdir -p "$OUT"
: > "$OUT/pipeline.log"
LOG="$OUT/pipeline.log"

log() { echo "== $*" | tee -a "$LOG"; }
fail() { echo "GAGAL: $*" | tee -a "$LOG" >&2; exit 1; }

log "commit $SHA"

if [[ $SCAN_ONLY -eq 0 ]]; then
  log "pastikan database untuk test"
  ./scripts/compose.sh --dev up -d db >/dev/null

  log "unit test"
  .venv/bin/pytest -q 2>&1 | tee -a "$LOG" || fail "unit test"

  log "build image axon-sales:$SHA"
  docker build -f app/Dockerfile -t "axon-sales:$SHA" -t "127.0.0.1:5000/axon-sales:$SHA" . 2>&1 | tee -a "$LOG" \
    || fail "docker build"
fi

log "secret scan (gitleaks)"
docker run --rm -v "$PWD:/repo" -w /repo zricethezav/gitleaks:v8.21.2 \
  detect --config security/.gitleaks.toml --report-format json \
  --report-path "$OUT/gitleaks.json" 2>&1 | tee -a "$LOG" \
  && echo "gitleaks: PASS" | tee -a "$LOG" \
  || fail "gitleaks menemukan secret"

log "SAST (semgrep)"
docker run --rm -v "$PWD:/src" -w /src returntocorp/semgrep:1.96.0 \
  semgrep --config security/semgrep.yml --sarif --output "$OUT/semgrep.sarif" app 2>&1 | tee -a "$LOG" \
  && echo "semgrep: PASS" | tee -a "$LOG" \
  || fail "semgrep ERROR"

if [[ $SCAN_ONLY -eq 0 ]]; then
  log "SBOM (syft)"
  docker run --rm -v /var/run/docker.sock:/var/run/docker.sock anchore/syft:v1.18.1 \
    "axon-sales:$SHA" -o cyclonedx-json > "$OUT/sbom.cdx.json"

  log "image scan (trivy)"
  docker run --rm -v /var/run/docker.sock:/var/run/docker.sock -v "$PWD/$OUT:/out" \
    aquasec/trivy:0.58.1 image --config /dev/null --severity HIGH,CRITICAL \
    --exit-code 1 --ignore-unfixed --format json -o /out/trivy.json "axon-sales:$SHA" 2>&1 | tee -a "$LOG" \
    || fail "trivy HIGH/CRITICAL"

  log "push image"
  docker compose -f deploy/compose.ci.yml up -d registry >/dev/null
  for i in $(seq 1 20); do
    curl -sf http://127.0.0.1:5000/v2/ >/dev/null && break
    sleep 1
  done
  docker push "127.0.0.1:5000/axon-sales:$SHA" 2>&1 | tee -a "$LOG" || fail "push registry"

  log "deploy image digest"
  APP_IMAGE="127.0.0.1:5000/axon-sales:$SHA" ./scripts/compose.sh up -d 2>&1 | tee -a "$LOG" \
    || fail "deploy"

  log "healthcheck"
  for i in $(seq 1 30); do
    curl -sf http://127.0.0.1:8080/healthz >/dev/null && break
    sleep 2
  done
  curl -sf http://127.0.0.1:8080/healthz >/dev/null || fail "healthcheck"
  echo "healthcheck: PASS" | tee -a "$LOG"

  docker image inspect --format '{{.Id}}' "axon-sales:$SHA" > "$OUT/image-id.txt"
fi

log "selesai. evidence: $OUT"
