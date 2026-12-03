# DevOps & DevSecOps Lab : 2026

Repositori ini memuat implementasi praktikum mata kuliah **DevSecOps dan Cloud Infrastructure**, yang mencakup arsitektur *Multi-Container Compose (Network, Volume, Bind Mount)*, *Centralized Logging*, *Resource & Container Monitoring*, sistem *Alerting*, serta integrasi analitik multi-service berbasis Docker.

* **Penulis:** Selma Humayra Majah
* **NRP**: 3126640019
* **Kelas:** STrLJ Teknik Informatika A 

---

## Arsitektur Terpadu & Alur Data (End-to-End Flow)

Sistem ini menggabungkan jalur logging transaksi aplikasi (Bab 6) dan pemantauan resource server/container (Bab 7) ke dalam satu platform analitik terpadu di Grafana:

```mermaid
flowchart TD
    subgraph S_BAB6 ["Bab 06: Jalur Log Transaksi PMB"]
        U["Browser / User"] --> API["Registration API"]
        API --> AUTH["Auth Service"]
        API --> W["Verification Worker"]
        API -. "stdout (JSON Log)" .-> FB["Fluent Bit :24224"]
        AUTH -. "stdout (JSON Log)" .-> FB
        W -. "stdout (JSON Log)" .-> FB
        FB -->|"Sensor Redact & INSERT"| LDB["PostgreSQL (log-db)"]
    end

    subgraph S_BAB7 ["Bab 07: Jalur Resource Monitoring"]
        HOST["Host Linux OS"] --> NE["Node Exporter :9100"]
        CONT["Container Docker"] --> CAD["cAdvisor :8080"]
        NE -->|"Pull Scrape 15s"| PROM["Prometheus :9090"]
        CAD -->|"Pull Scrape 15s"| PROM
        LOAD["Load Generator"] -->|"Resource Pressure"| CAD
    end

    subgraph S_VISUAL ["Platform Visualisasi & Analisis"]
        PROM -->|"PromQL (Metrik)"| GRAF["Grafana :3000"]
        LDB -.->|"SQL Query (Role: grafana_reader)"| GRAF
    end
```

### Penjelasan Runtut Alur Data (Hulu ke Hilir)

1. **Tahap 1: Sumber Data (*Data Sources*)**
   * **Log Aktivitas (Bab 6):** Interaksi pengguna pada portal PMB (login, pendaftaran) menghasilkan rekaman aktivitas berformat JSON terstruktur yang dipancarkan ke `stdout` oleh `registration-api`, `auth-service`, dan `verification-worker`.
   * **Metrik Infrastruktur (Bab 7):** Penggunaan resource fisik mesin host Linux dibaca oleh **Node Exporter**, sedangkan metrik isolasi resource per-kontainer Docker dibaca oleh **cAdvisor**.

2. **Tahap 2: Pengumpulan & Pemrosesan Data (*Collection & Processing*)**
   * **Jalur Log (*Push Method*):** Docker logging driver meneruskan aliran log ke port input **Fluent Bit (`:24224`)**. Fluent Bit memproses log melalui filter redaksi (`redact`) untuk menyamarkan kredensial atau token sensitif menjadi `[REDACTED]`, lalu menyimpannya (*INSERT*) ke dalam skema terisolasi `logs.fluentbit` pada basis data **PostgreSQL (`log-db`)**.
   * **Jalur Metrik (*Pull/Scrape Method*):** Secara berkala setiap 15 detik, time-series database **Prometheus (`:9090`)** mendatangi endpoint `node-exporter (:9100)` dan `cadvisor (:8080)` untuk menyedot (*scrape*) metrik mentah dan menyimpannya ke dalam Time-Series Storage.

3. **Tahap 3: Evaluasi Ambang Batas (*Alerting Engine*)**
   * Prometheus secara berkelanjutan mengevaluasi metrik menggunakan aturan turunan (*recording rules*) dan ambang batas (*alerting rules*). Apabila sebuah container melampaui batas wajar (misal konsumsi CPU > 0.3 core selama lebih dari 1 menit), Prometheus secara otomatis mengaktifkan status peringatan (**Alert Firing**) untuk deteksi dini insiden operasional.

4. **Tahap 4: Visualisasi & Observabilitas Terpadu di Grafana (*Single Pane of Glass*)**
   * Seluruh observabilitas bermuara pada antarmuka **Grafana (`:3000`)**:
     * **Observabilitas Resource:** Grafana mengeksekusi query PromQL ke Prometheus untuk menghasilkan grafik metrik real-time (utilisasi CPU host, penggunaan memori, top kontainer).
     * **Observabilitas Keamanan & Audit Log:** Grafana terhubung langsung ke basis data PostgreSQL Bab 6 melalui koneksi aman *least-privilege* (`grafana_reader`) untuk menampilkan tabel log insiden dan jejak audit transaksi.

---

## Struktur Repositori

```text
DevOps-2026/
├── bab-03/                 # Modul Docker Network, Volume, Bind Mount, dan Compose
│   ├── app/                # Source code Flask + Gunicorn (Dockerfile non-root)
│   ├── html/               # Konten statis untuk pengujian bind mount (:ro)
│   ├── nginx.conf          # Konfigurasi reverse proxy & static routing Nginx
│   └── compose.yaml        # Definisi stack tiga lapis (Nginx-Flask-PostgreSQL)
├── bab-04/                 # Modul Web Service Container: Apache, Nginx, Reverse Proxy & TLS
│   ├── apache/sites/       # Halaman statis Apache HTTP Server
│   ├── app/                # Source code Flask API + Gunicorn (Dockerfile non-root)
│   ├── nginx/conf/         # Konfigurasi reverse proxy, redirect HTTPS & TLS termination
│   ├── certs/              # Direktori sertifikat TLS lokal (private key diproteksi .gitignore)
│   └── compose.yaml        # Definisi stack proxy + apache-web + flask-app
├── bab-05/                 # Modul Database Service di Docker: PostgreSQL, pgAdmin, Backup & Restore
│   ├── init/               # Skrip SQL inisialisasi skema & data awal (01-schema.sql)
│   ├── pgadmin/            # Pre-registrasi server PostgreSQL (servers.json tanpa password)
│   ├── scripts/            # Skrip otomatisasi logical backup (SHA-256) & restore-test
│   ├── backup/             # Direktori output dump lokal (diproteksi .gitignore)
│   ├── compose.yaml        # Definisi stack postgres-db + pgadmin + named volumes
│   └── .env.example        # Template konfigurasi kredensial laboratorium
├── bab-06/                 # Modul Centralized Logging (Studi Kasus PMB)
│   ├── app/                # Source code Registration API, Auth Service, & Worker
│   ├── fluent-bit/         # Konfigurasi parser dan pipeline log Fluent Bit
│   ├── init-app/           # Skrip inisialisasi basis data aplikasi
│   ├── init-log/           # Skrip inisialisasi basis data log terpusat
│   ├── queries/            # Query SQL untuk analisis insiden keamanan
│   ├── scripts/            # Skrip otomatisasi validasi, verifikasi, dan demo
│   ├── compose.yaml        # Definisi multi-container stack Bab 6
│   └── .env.example        # Template konfigurasi variabel lingkungan
├── bab-07/                 # Modul Resource Monitoring & Alerting
│   ├── prometheus/         # Konfigurasi Prometheus, recording rules, dan alert rules
│   │   ├── rules/          # Rule PromQL turunan dan alert threshold
│   │   └── tests/          # Unit test deklaratif promtool
│   ├── grafana/            # Provisioning deklaratif data sources & dashboards
│   │   ├── dashboards/     # Definisi JSON Dashboard Bab 7 Overview
│   │   └── provisioning/   # Deklarasi data sources (Prometheus & PostgreSQL)
│   ├── scripts/            # Skrip verifikasi stack dan koneksi cross-network
│   ├── compose.yaml        # Definisi stack monitoring terisolasi
│   └── .env.example        # Template konfigurasi akun Grafana & PostgreSQL
├── bab-08/                 # Modul Docker Security: Hardening, Secrets, Trivy & Private Registry
│   ├── app/                # Aplikasi Flask + Multi-Stage Dockerfile (non-root UID 10001)
│   ├── secrets/            # Template secret (app_secret.txt aktif diproteksi .gitignore)
│   ├── scripts/            # Skrip TLS/bcrypt, Trivy gate, push registry & verify-hardening
│   ├── compose.yaml        # Stack app hardened, registry TLS 3.1.1 & Trivy 0.74.0
│   ├── .dockerignore       # Pembatasan build context agar secret tidak masuk image
│   └── .env.example        # Template konfigurasi image & akun registry
├── bab-09/                 # Modul IAM, OIDC (PKCE S256), & RBAC dengan Keycloak
│   ├── app/                # Relying Party Flask + Authlib + JWKS verification (non-root)
│   ├── realm/              # Realm-as-Code devsecops-lab-realm.json (client, role, users)
│   ├── scripts/            # Skrip generate-env, validate-lab, negative-tests & evidence
│   ├── compose.yaml        # Stack PostgreSQL 17.11 + Keycloak 26.7.2 + Flask RP
│   └── .env.example        # Template kredensial laboratorium (nilai acak diproteksi .gitignore)
├── reports/                # Laporan praktikum dan dokumen evaluasi akademik
│   ├── bab-01/             # Laporan Praktikum Bab 1 (.md & screenshots)
│   ├── bab-03/             # Laporan Praktikum Bab 3 (.md & screenshots)
│   ├── bab-04/             # Laporan Praktikum Bab 4 (.md & screenshots)
│   ├── bab-05/             # Laporan Praktikum Bab 5 (.md & screenshots)
│   ├── bab-06/             # Laporan Praktikum Bab 6 (.docx, .md & screenshots)
│   ├── bab-07/             # Laporan Praktikum Bab 7 (.md & screenshots)
│   ├── bab-08/             # Laporan Praktikum Bab 8 (.md & screenshots)
│   └── bab-09/             # Laporan Praktikum Bab 9 (.md & screenshots)
├── .gitignore              # Proteksi kebocoran kredensial dan artefak runtime
└── README.md               # Dokumentasi utama repositori
```

---

## Ringkasan Modul

### 1. Bab 01 — Fondasi Teoretis dan Kerangka Kerja DevSecOps

Modul ini menetapkan baseline laboratorium DevSecOps (struktur direktori `app`, `policy`, `reports`, `sbom`, `keys` mode `700`), merekam versi sistem operasi & perangkat inti (`Ubuntu 26.04.1 LTS`, `Docker Engine 29.1.3`, `Compose v2.29.2`, `Git 2.53.0`, `OpenSSL 3.5.5`, `cURL 8.18.0`), memeriksa `SecurityOptions` host (`apparmor`, `seccomp`, `cgroupns`), serta menyusun *Threat Statement* dan pemetaan NIST SSDF.

* **Laporan Praktikum:** [LAPORAN_PRAKTIKUM_BAB01.md](reports/bab-01/LAPORAN_PRAKTIKUM_BAB01.md)

---

### 2. Bab 03 — Docker Network, Volume, Bind Mount, dan Compose

Modul ini mengimplementasikan arsitektur aplikasi tiga lapis (*reverse proxy* Nginx, aplikasi web Flask + Gunicorn non-root, dan basis data PostgreSQL 16) dengan segmentasi jaringan (`frontend` dan `backend`), persistensi data *named volume* (`pg-data`), *read-only bind mount*, serta orkestrasi startup berbasis `healthcheck`.

* **Komponen:**
  * `web` (`nginx:alpine`): Reverse proxy pada `127.0.0.1:8081:80` dan penyaji halaman statis `/static.html`.
  * `app` (`python:3.12-slim` + Gunicorn): API Flask (`/`, `/health`) berjalan dengan user non-root `appuser` (UID `10001`).
  * `db` (`postgres:16-alpine`): Basis data PostgreSQL terisolasi pada jaringan `backend` dengan `healthcheck` `pg_isready`.
* **Laporan Praktikum:** [LAPORAN_PRAKTIKUM_BAB03.md](reports/bab-03/LAPORAN_PRAKTIKUM_BAB03.md)
* **Cara Menjalankan:**
  ```bash
  cd bab-03
  docker compose config --services
  docker compose up -d --build
  curl http://localhost:8081/
  curl -i http://localhost:8081/health
  curl http://localhost:8081/static.html
  ```

---

### 3. Bab 04 — Web Service Container: Apache, Nginx, Reverse Proxy, dan TLS

Modul ini mengimplementasikan arsitektur reverse proxy **Nginx** dengan terminasi **TLSv1.2/TLSv1.3**, redirect HTTP→HTTPS (`301`), *security headers*, penyimpanan access log pada host, serta isolasi backend **Apache** (`httpd:2.4-alpine`) dan **Flask** (non-root `appuser`, `healthcheck`) tanpa port publik backend.

* **Komponen:**
  * `proxy` (`nginx:alpine`): Reverse proxy pada `127.0.0.1:8081:80` & `127.0.0.1:8443:443` dengan TLS termination dan security headers.
  * `apache-web` (`httpd:2.4-alpine`): Penyaji halaman statis internal untuk path `/`.
  * `flask-app` (`python:3.12-slim` + Gunicorn): API JSON (`/api/`, `/api/health`) berjalan dengan non-root `appuser` (UID `10001`).
* **Laporan Praktikum:** [LAPORAN_PRAKTIKUM_BAB04.md](reports/bab-04/LAPORAN_PRAKTIKUM_BAB04.md)
* **Cara Menjalankan:**
  ```bash
  cd bab-04
  mkdir -p certs logs/nginx
  openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
    -keyout certs/lab.key -out certs/lab.crt \
    -subj "/CN=localhost/O=DevSecOps Docker Lab" \
    -addext "subjectAltName=DNS:localhost,IP:127.0.0.1"
  chmod 600 certs/lab.key && chmod 644 certs/lab.crt
  docker compose up -d --build
  ```

---

### 4. Bab 05 — Database Service di Docker: PostgreSQL, pgAdmin, Volume, Backup, dan Restore

Modul ini mengimplementasikan layanan basis data **PostgreSQL 16** dan manajemen web **pgAdmin 4** dengan persistensi data menggunakan *named volume* (`pg-data`), inisialisasi skema otomatis (`init/01-schema.sql`), pembatasan port loopback (`127.0.0.1`), serta skrip otomatis *logical backup* (`pg_dump` + checksum **SHA-256**) dan uji *restore* terisolasi ke database `labdb_restore_test`.

* **Komponen:**
  * `postgres-db` (`postgres:16-alpine`): Basis data `labdb` pada `127.0.0.1:5432:5432` dengan `healthcheck` `pg_isready` dan volume `pg-data`.
  * `pgadmin` (`dpage/pgadmin4:latest`): Antarmuka web pada `127.0.0.1:5050:80` dengan server terdaftar via `pgadmin/servers.json` (`Host: postgres-db`).
  * `scripts/backup.sh` & `scripts/restore-test.sh`: Otomatisasi backup format custom, validasi SHA-256, dan uji pemulihan tanpa menimpa database sumber.
* **Laporan Praktikum:** [LAPORAN_PRAKTIKUM_BAB05.md](reports/bab-05/LAPORAN_PRAKTIKUM_BAB05.md)
* **Cara Menjalankan:**
  ```bash
  cd bab-05
  cp .env.example .env && chmod 600 .env
  chmod +x scripts/backup.sh scripts/restore-test.sh
  docker compose up -d
  ./scripts/backup.sh
  ./scripts/restore-test.sh "$(find backup -maxdepth 1 -name '*.dump' | sort | tail -n 1)"
  ```

---

### 5. Bab 06 — Centralized Logging dengan Fluent Bit & PostgreSQL

Modul ini mengimplementasikan pemisahan basis data transaksional dan basis data log, serta pengumpulan log otomatis (*log forwarding*) dari berbagai microservices secara *asynchronous* dan aman.

* **Komponen:**
  * `registration-api` & `auth-service`: Layanan aplikasi PMB berbasis Python/Flask.
  * `verification-worker`: Worker pemrosesan verifikasi berkas secara background.
  * `fluent-bit`: Forwarder log yang membaca log container dari Docker socket/JSON log dan meneruskannya ke PostgreSQL.
  * `app-db` & `log-db`: Dua instance PostgreSQL 16 terisolasi untuk memisahkan data transaksi dari data audit/log.
* **Laporan Praktikum:** [LAPORAN_PRAKTIKUM_BAB06.md](reports/bab-06/LAPORAN_PRAKTIKUM_BAB06.md)
* **Cara Menjalankan:**
  ```bash
  cd bab-06
  cp .env.example .env
  docker compose up -d
  ./scripts/verify.sh
  ```

---

### 6. Bab 07 — Resource Monitoring dengan Prometheus, cAdvisor, Node Exporter, dan Grafana

Modul ini mengimplementasikan observabilitas metrik host Linux dan container Docker secara real-time, evaluasi ambang batas (*alerting*), serta dashboard visualisasi interaktif.

* **Komponen:**
  * `prometheus`: Time-series database penarik (*pull*) metrik dengan interval scrape 15s.
  * `node-exporter`: Kolektor metrik resource host sistem operasi Linux.
  * `cadvisor`: Kolektor metrik konsumsi resource per kontainer (CPU, memory, throttled time).
  * `grafana`: Platform visualisasi analitik terpadu (dashboard metrik PromQL & log SQL).
  * `load-generator`: Kontainer simulasi beban komputasi CPU untuk menguji alerting threshold.
* **Laporan Praktikum:** [LAPORAN_PRAKTIKUM_BAB07.md](reports/bab-07/LAPORAN_PRAKTIKUM_BAB07.md)
* **Cara Menjalankan:**
  ```bash
  cd bab-07
  cp .env.example .env
  docker compose up -d
  ./scripts/verify-stack.sh
  ```
* **Integrasi dengan Bab 06:**
  Menghubungkan Grafana dengan database log Bab 6 menggunakan role *least privilege* (`grafana_reader`):
  ```bash
  ./scripts/connect-bab6.sh
  ```

---

### 7. Bab 08 — Docker Security: Hardening, Secrets, Trivy, dan Private Registry

Modul ini mengimplementasikan pertahanan berlapis (*defense-in-depth*) untuk container: multi-stage build non-root (`10001:10001`), *read-only rootfs*, `cap_drop: ALL`, `no-new-privileges`, seccomp, *resource limits*, injeksi secret `/run/secrets/app_secret`, pemindaian kerentanan & SBOM CycloneDX dengan **Trivy (`0.74.0`)** tanpa mount Docker socket, *security gate* otomatis, serta distribusi image ke **Private Registry (`registry:3.1.1`)** berproteksi **TLS + `htpasswd` bcrypt**.

* **Komponen:**
  * `app` (`pens-web:1.0`): Flask + Gunicorn non-root pada `127.0.0.1:8088` dengan 13 kontrol hardening terverifikasi.
  * `registry` (`registry:3.1.1`): Private Registry TLS (`127.0.0.1:5000`) dengan autentikasi bcrypt (`HTTP 401` anonim).
  * `trivy` (`aquasec/trivy:0.74.0`): Scanner vulnerability, misconfig, secret, SBOM CycloneDX, dan security gate berbasis arsip `.tar`.
* **Laporan Praktikum:** [LAPORAN_PRAKTIKUM_BAB08.md](reports/bab-08/LAPORAN_PRAKTIKUM_BAB08.md)
* **Cara Menjalankan:**
  ```bash
  cd bab-08
  cp .env.example .env && chmod 600 .env
  chmod 700 secrets && openssl rand -hex 32 > secrets/app_secret.txt && chmod 444 secrets/app_secret.txt
  ./scripts/generate-registry-assets.sh
  docker compose build --pull app && docker compose up -d app registry
  ./scripts/verify-hardening.sh
  ./scripts/scan-image.sh
  ./scripts/push-registry.sh
  ```

---

### 8. Bab 09 — Identity and Access Management (IAM), OIDC, PKCE, dan RBAC dengan Keycloak

Modul ini mengimplementasikan layanan **Keycloak 26.7.2** dan **PostgreSQL 17.11** (tanpa port host) sebagai Identity Provider, terintegrasi dengan aplikasi **Flask + Authlib** melalui OIDC Authorization Code Flow + **PKCE `S256`**, validasi JWKS Access Token untuk penegakan RBAC (`viewer` / `admin`), pengujian negatif otomatis, serta RP-Initiated Logout SSO.

* **Komponen:**
  * `db` (`postgres:17.11-alpine3.24`): Penyimpanan state Keycloak terisolasi pada `iam-net` (tanpa port publik).
  * `keycloak` (`quay.io/keycloak/keycloak:26.7.2`): Identity Provider dengan Realm-as-Code (`devsecops-lab`) pada `127.0.0.1:8081` & `:9000`.
  * `app` (`devsecops-bab09-flask:1.0`): Relying Party Flask non-root (`UID 10001`, `read_only`, `cap_drop: ALL`) pada `127.0.0.1:5000`.
* **Laporan Praktikum:** [LAPORAN_PRAKTIKUM_BAB09.md](reports/bab-09/LAPORAN_PRAKTIKUM_BAB09.md)
* **Cara Menjalankan:**
  ```bash
  cd bab-09
  ./scripts/generate-env.sh
  ./scripts/validate-lab.sh
  docker compose build --pull app && docker compose up -d
  ./scripts/negative-tests.sh
  ./scripts/collect-evidence.sh
  ```

---

## Penerapan Prinsip DevSecOps

1. **Principle of Least Privilege (PoLP):**
   * Integrasi monitoring dengan log database menggunakan akun basis data read-only (`grafana_reader`) dengan hak akses terbatas hanya pada `SELECT` skema `logs`.
   * Layanan Grafana dan Node Exporter dijalankan dengan `security_opt: no-new-privileges:true`.
2. **Network Segregation (Segmentasi Jaringan):**
   * Exporter internal (`cadvisor:8080`, `node-exporter:9100`) tidak dipublikasikan ke host port publik; hanya Prometheus yang dapat mengakses melalui jaringan bridge internal.
3. **Secret & Credential Management:**
   * Seluruh rahasia, password database, dan admin credential didelegasikan ke file `.env` lokal yang diproteksi oleh `.gitignore`. File yang dipublikasikan ke repositori hanya berupa template `.env.example`.
4. **Data Redaction & Sanitization:**
   * Filter redaksi otomatis menyamarkan token rahasia, credential, dan password menjadi `[REDACTED]` pada layer aplikasi sebelum dipancarkan ke log stream.
5. **Reproducibility & Immutable Infrastructure:**
   * Seluruh container image dipin (*pinned tags*) untuk menjamin konsistensi build dan deployment antar lingkungan.
   * Dashboard dan Data Source Grafana diprovisi secara deklaratif (*Infrastructure as Code*) melalui YAML.

---

## Lisensi & Hak Cipta

Proyek ini dikembangkan untuk keperluan akademik praktikum DevSecOps 2026. Seluruh hak cipta materi praktikum mengacu pada silabus perkuliahan.
