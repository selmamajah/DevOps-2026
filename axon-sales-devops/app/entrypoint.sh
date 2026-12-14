#!/bin/sh
set -eu

export PROMETHEUS_MULTIPROC_DIR="${PROMETHEUS_MULTIPROC_DIR:-/tmp/prom}"
mkdir -p "$PROMETHEUS_MULTIPROC_DIR"

python -m app.exporter &

exec streamlit run app/main.py \
  --server.port=8501 \
  --server.address=0.0.0.0 \
  --server.headless=true \
  --browser.gatherUsageStats=false
