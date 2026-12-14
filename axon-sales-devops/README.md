# Axon Sales DevOps Platform

Dashboard penjualan **Axon Classic Cars** yang dijalankan sebagai service
terkontainerisasi, lengkap dengan logging terpusat, metrics, alert, dan pipeline
dengan security gate.

## Prasyarat

- Docker Engine + Compose v2
- `make`, `curl`, `openssl`

## Mulai cepat

Prasyarat: Docker Engine + Compose v2, `make`, `curl`, `openssl`.

```bash
git clone <url-repo> axon-sales-devops
cd axon-sales-devops
make init        # membuat .env + password acak (sekali saja)
make full        # db + app + nginx + observability + logging
./scripts/verify-stack.sh
```

Dashboard: <http://127.0.0.1:8080>

Kredensial Grafana ada di `.env` (`grep GRAFANA .env`). Jangan commit `.env`.

## Port (semua loopback)

| Service | Port |
| --- | --- |
| Dashboard (nginx) | 8080 |
| Grafana | 3000 |
| Prometheus | 9090 |
| Loki | 3100 |
| Gitea | 3001 |
| Registry | 5000 |

## Struktur

- `app/` — dashboard Streamlit, query, metrics/health exporter
- `db/init/` — dump `classicmodels` + grant read-only
- `deploy/` — compose, nginx, env
- `observability/` — Prometheus, Grafana, Fluent Bit, Loki
- `security/` — konfigurasi Trivy/Gitleaks/Semgrep
- `ci/` — workflow Gitea Actions
- `scripts/` — bootstrap, verifikasi, backup, evidence
- `docs/` — rencana, runbook, laporan, presentasi
- `evidence/` — manifest dan report

## Perintah

```bash
make up        # jalankan stack inti
make full      # db + app + proxy + observability + logging
make obs       # jalankan observability
make logging   # jalankan Loki + Fluent Bit
make test      # unit test (menyalakan DB di 127.0.0.1:3307 sementara)
make scan      # security scan
make down      # hentikan semua
make evidence  # kumpulkan evidence
```

## CI/CD

Pipeline utama ada di `scripts/ci.sh` (test → Gitleaks → Semgrep → build →
SBOM → Trivy → push registry → deploy → healthcheck). Semua output tersimpan
di `evidence/ci/<commit>/`.

Gitea disediakan sebagai **opsional** (profile `gitea`) dan bukan bagian dari
pipeline default:

```bash
docker compose -f deploy/compose.ci.yml --profile gitea up -d gitea
```

## Dokumentasi

Lihat laporan lengkap studi kasus pada [`reports/axon-sales-devops/LAPORAN_AXON_SALES_DEVOPS.md`](../reports/axon-sales-devops/LAPORAN_AXON_SALES_DEVOPS.md).
