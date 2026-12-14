# LAPORAN PRAKTIKUM DEVSECOPS

## BAB 10: STUDI KASUS INTEGRASI END-TO-END — AXON SALES DEVOPS PLATFORM

**Topik:** Implementasi Siklus Hidup DevSecOps Terintegrasi (*Containerization*, *Network Segmentation*, *Observability* Prometheus–Grafana–Loki–Fluent Bit, *Backup/Restore Verification*, serta *Security Gate* Gitleaks & Semgrep)

---

## 1. Pendahuluan dan Latar Belakang

Praktikum Bab 10 merupakan integrasi menyeluruh (*end-to-end*) dari seluruh fondasi DevSecOps yang telah dipelajari pada Bab 1 hingga Bab 9 ke dalam satu studi kasus nyata: **Axon Sales DevOps Platform** (dataset *classicmodels* tahun 2003–2005).

Pada studi kasus *Business Intelligence* (BI) konvensional, dashboard penjualan Axon Sales umumnya dibuat menggunakan berkas desktop seperti Power BI (`.pbix`). Namun, aplikasi desktop tidak dapat di-host sebagai layanan (*service*) pada server Linux, tidak mendukung orkestrasi kontainer, serta tidak dapat diinstrumentasi secara otomatis untuk pemantauan metrik, pengumpulan log terpusat, maupun pemindaian keamanan dalam pipeline CI/CD.

Oleh karena itu, pada praktikum ini studi kasus Axon Sales ditransformasikan menjadi **layanan web terkontainerisasi** berbasis **Streamlit + MySQL 8.0** di belakang reverse proxy **Nginx Unprivileged**, dilengkapi:
1. **Isolasi jaringan dan *container hardening*** (pemisahan 4 jaringan Docker, *loopback binding* `127.0.0.1`, user non-root `UID 10001`, *read-only filesystem*, `cap_drop: ALL`, serta akun basis data *read-only* khusus aplikasi).
2. **Observability terintegrasi** (*metrics* via Prometheus, cAdvisor, Node Exporter, dan Nginx Exporter; *centralized logging* via Fluent Bit → Loki; serta visualisasi pada Grafana 11.4.0).
3. **Verifikasi keandalan data** melalui *logical backup* (`mysqldump`), validasi integritas SHA-256, dan uji *restore* otomatis ke basis data sementara (`restore_test`).
4. **Security Gate & Evidence Management** melalui pemindaian rahasia (**Gitleaks**), *Static Application Security Testing* / SAST (**Semgrep**), dan pembuatan manifest artefak terverifikasi (`evidence/manifest.md`).

---

## 2. Arsitektur Sistem dan Segmentasi Jaringan

Sistem terdiri atas **10 kontainer aktif** yang dipisahkan ke dalam **4 jaringan Docker terisolasi** (`axon_edge`, `axon_app-net`, `axon_db-net`, dan `axon_obs-net`) untuk meminimalkan *blast radius* (prinsip *defense-in-depth*). Seluruh port yang dipublikasikan ke host diikat secara ketat pada antarmuka *loopback* (`127.0.0.1`) sehingga tidak terekspos ke jaringan eksternal.

```mermaid
flowchart TB
    User["Browser / Client (127.0.0.1)"]

    subgraph EdgeNet["Network: axon_edge"]
        Nginx["axon-proxy (Nginx Unprivileged 1.27)<br/>127.0.0.1:8080 -> 8080"]
    end

    subgraph AppNet["Network: axon_app-net"]
        App["axon-app (Streamlit + Exporter)<br/>:8501 (UI) | :9102 (/metrics, /healthz)"]
    end

    subgraph DbNet["Network: axon_db-net"]
        DB[("axon-db (MySQL 8.0)<br/>:3306 (classicmodels, RO user)")]
    end

    subgraph ObsNet["Network: axon_obs-net"]
        Prom["axon-prometheus (v2.55.1)<br/>127.0.0.1:9090"]
        Grafana["axon-grafana (v11.4.0)<br/>127.0.0.1:3000"]
        Loki["axon-loki (v3.3.2)<br/>127.0.0.1:3100"]
        FB["axon-fluent-bit (v3.2.2)<br/>Docker JSON Logs"]
        Cad["axon-cadvisor (v0.49.1)"]
        Node["axon-node-exporter (v1.8.2)"]
        NginxExp["axon-nginx-exporter (v1.3.0)"]
    end

    User --> Nginx
    Nginx --> App
    App --> DB
    FB --> Loki
    Prom --> App
    Prom --> Cad
    Prom --> Node
    Prom --> NginxExp
    Grafana --> Prom
    Grafana --> Loki
    User --> Grafana
    User --> Prom
```

### Inventaris Kontainer dan Eksposur Port

| Nama Kontainer | Image | Peran Utama | Eksposur Port |
| --- | --- | --- | --- |
| `axon-proxy` | `nginxinc/nginx-unprivileged:1.27-alpine` | Reverse proxy HTTP, *healthcheck*, dan pemutus akses langsung ke backend | `127.0.0.1:8080->8080/tcp` |
| `axon-app` | `axon-sales:local` (multi-stage `python:3.12-slim`) | Aplikasi dashboard Streamlit (3 halaman) & exporter `/metrics`, `/healthz` | Internal `8501/tcp`, `9102/tcp` |
| `axon-db` | `mysql:8.0` | Basis data relasional `classicmodels` (8 tabel, akun aplikasi `SELECT`-only) | Internal `3306/tcp` |
| `axon-prometheus` | `prom/prometheus:v2.55.1` | Pengumpul metrik *time-series* dan evaluator aturan *alerting* | `127.0.0.1:9090->9090/tcp` |
| `axon-grafana` | `grafana/grafana:11.4.0` | Visualisasi dashboard metrik (*Provisioned*) dan eksplorasi log Loki | `127.0.0.1:3000->3000/tcp` |
| `axon-loki` | `grafana/loki:3.3.2` | Penyimpanan & pengindeksan log terpusat (retensi 7 hari) | `127.0.0.1:3100->3100/tcp` |
| `axon-fluent-bit` | `fluent/fluent-bit:3.2.2` | Pengumpul log JSON seluruh kontainer Docker (`job="fluent-bit"`) | Internal `2020/tcp` |
| `axon-cadvisor` | `gcr.io/cadvisor/cadvisor:v0.49.1` | Exporter metrik CPU, memori, dan I/O per kontainer | Internal `8080/tcp` |
| `axon-node-exporter` | `prom/node-exporter:v1.8.2` | Exporter metrik sistem operasi dan kapasitas disk host | Internal `9100/tcp` |
| `axon-nginx-exporter` | `nginx/nginx-prometheus-exporter:1.3.0` | Exporter metrik koneksi dan trafik reverse proxy Nginx | Internal `9113/tcp` |

---

## 3. Implementasi dan Hasil Pengujian

### 3.1 Inisialisasi, Orkestrasi Stack, dan Verifikasi Otomatis

Proses inisialisasi dimulai dengan menjalankan `make init` (`./scripts/bootstrap.sh`) yang secara otomatis membangkitkan berkas `.env` berizin `chmod 600` beserta kredensial acak untuk MySQL dan Grafana (berkas `.env` dikecualikan dari Git melalui `.gitignore`). Selanjutnya seluruh layanan inti, observability, dan logging dijalankan serentak menggunakan `make full` (`./scripts/compose.sh --all up -d --build`).

Untuk memastikan seluruh kontainer beroperasi sehat tanpa kebocoran port publik, dijalankan `./scripts/compose.sh --all ps` dan skrip verifikasi otomatis `./scripts/verify-stack.sh`.

![Status 10 Kontainer dan Hasil Verifikasi Stack](./screenshots/bab10-01-compose-verify.png)

**Analisis Hasil:**
- Seluruh **10 kontainer** berada dalam status `Up`, dengan 4 layanan ber-healthcheck (`axon-app`, `axon-cadvisor`, `axon-db`, `axon-proxy`) berstatus **`(healthy)`**.
- Verifikasi `./scripts/verify-stack.sh` mengembalikan status akhir **`OK`** pada seluruh parameter:
  - `dashboard health` (HTTP 200 melalui Nginx reverse proxy),
  - `prometheus ready` dan `grafana health`,
  - `targets=5 down=[]` (seluruh 5 target scrape aktif),
  - `streams=1` (aliran log Fluent Bit masuk ke Loki),
  - `semua port loopback` (tidak ada port yang terikat pada `0.0.0.0`).

---

### 3.2 Verifikasi Fungsional Aplikasi Dashboard (Axon Classic Cars)

Aplikasi dashboard diakses melalui reverse proxy pada `http://127.0.0.1:8080`. Aplikasi membaca dataset `classicmodels` (8 tabel: `customers`, `orders`, `orderdetails`, `products`, `payments`, `employees`, `offices`, `productlines`) menggunakan akun MySQL berhak akses terbatas (*least privilege*, hanya `SELECT`).

#### A. Halaman Home — Ringkasan Penjualan

![Halaman Home Dashboard Axon Sales](./screenshots/bab10-02-dashboard-axon.png)

**Analisis Data Aktual:**
- KPI utama untuk periode 2003–2005 tervalidasi akurat: **Total Sales `$9,604,190.61`**, **Orders `326`**, **Customers `122`**, dan **Units Sold `105,516`**.
- **Top 5 negara berdasarkan penjualan:** USA (`$3,273,280.05`), Spain (`$1,099,389.09`), France (`$1,007,374.02`), Australia (`$562,582.59`), dan New Zealand (`$476,847.01`).
- Distribusi pelanggan menurut benua didominasi oleh **Europe (`52.5%`)** dan **North America (`32%`)**, sementara penjualan tahunan memuncak pada tahun **2004 (`$4,515,905.51`)**.

#### B. Halaman Products — Analisis Lini Produk, Vendor, dan Top 20 Produk

![Halaman Products Bagian Atas — Lini Produk dan Vendor](./screenshots/bab10-02-dashboard-axon-2.png)

![Halaman Products Bagian Bawah — Top 20 Produk](./screenshots/bab10-02-dashboard-axon-3.png)

**Analisis Data Aktual:**
- Terdapat **7 lini produk** aktif dengan kontributor terbesar **Classic Cars (`$3,853,922.49`)**, diikuti *Vintage Cars* (`$1,797,559.63`) dan *Motorcycles* (`$1,121,426.12`).
- Vendor dengan kontribusi penjualan tertinggi adalah **Classic Metal Creations (`$934,554.42`)** dan **Unimax Art Galleries (`$884,167.33`)**.
- Grafik *Order per bulan* memperlihatkan pola musiman lonjakan pesanan setiap kuartal akhir (November 2003 dan November 2004).
- Pada tabel **Top 20 produk by sales**, produk terlaris adalah **`1992 Ferrari 360 Spider red`** dengan total penjualan **`$276,839.98`** (`1,808` unit), diikuti **`2001 Ferrari Enzo`** (`$190,755.86`, `1,019` unit).

#### C. Halaman Sales — Perbandingan Periode (YoY & MoM)

![Halaman Sales — Perbandingan Periode YoY dan MoM](./screenshots/bab10-02-dashboard-axon-4.png)

**Analisis Data Aktual:**
- Fitur perbandingan **Year over Year (YoY)** menampilkan pertumbuhan signifikan pada tahun 2004 sebesar **`+$1,198,557.12`** dibanding 2003 (`$3,317,348.39` → `$4,515,905.51`).
- Penurunan pada tahun 2005 (`$1,770,936.71`, selisih `-$2,744,968.80`) terjadi karena dataset *classicmodels* hanya mencatat transaksi hingga pertengahan tahun 2005 (Mei 2005).

---

### 3.3 Observability: Prometheus Targets, Grafana Metrics, dan Centralized Logging (Loki)

#### A. Verifikasi Target Scrape Prometheus

Pemeriksaan dilakukan melalui antarmuka Prometheus pada `http://127.0.0.1:9090/targets`.

![Prometheus Targets — Seluruh 5 Endpoint Berstatus UP](./screenshots/bab10-03-prometheus-targets.png)

**Analisis Hasil:**
Seluruh 5 *scrape pool* berstatus **`UP` (`1/1 up`)** tanpa galat:
1. `axon-app` (`http://app:9102/metrics`) — durasi scrape `8.791ms` (metrik aplikasi custom: page views, durasi query, error query, status DB).
2. `cadvisor` (`http://cadvisor:8080/metrics`) — durasi scrape `12.989ms` (utilisasi kontainer).
3. `nginx` (`http://nginx-exporter:9113/metrics`) — durasi scrape `2.558ms` (metrik reverse proxy).
4. `node` (`http://node-exporter:9100/metrics`) — durasi scrape `66.542ms` (metrik host Linux).
5. `prometheus` (`http://localhost:9090/metrics`) — durasi scrape `10.341ms` (*self-monitoring*).

#### B. Dashboard Metrik Aplikasi di Grafana (`Axon — Application`)

Grafana (`http://127.0.0.1:3000`) telah dikonfigurasi melalui *provisioning otomatis* untuk memuat datasource `Prometheus` dan `Loki` beserta dashboard `Axon — Application` dan `Axon — Infrastructure`.

![Grafana Dashboard Axon — Application](./screenshots/bab10-04-grafana-dashboard.png)

**Analisis Hasil:**
- Panel **`Database up`** berstatus **`UP`** (hijau), menandakan konektivitas aplikasi ke MySQL sehat.
- Panel **`Targets up`** menunjukkan angka **`5`** sesuai dengan target aktif di Prometheus.
- Aktivitas navigasi halaman dashboard terekam langsung pada **`Page views (1h): 3.07`**, grafik **`Page views per menit`** (memisahkan halaman *Home*, *Products*, dan *Sales*), serta **`Query per jenis`** (`sales_by_country`, `product_sales`, `top_vendors`, `yoy`, `mom`, `qoq`, dsb.).
- Panel **`p95 durasi query`** berada di kisaran cepat (**10–21 ms**) dan **`Query error rate (5m)`** tidak mencatat kegagalan kueri (`No data` / 0 error).

#### C. Centralized Logging — Eksplorasi Log Fluent Bit di Grafana Loki

Seluruh log JSON kontainer Docker dikumpulkan oleh `axon-fluent-bit`, diberi label `job="fluent-bit"`, dan dikirim ke `axon-loki`. Verifikasi dilakukan pada menu **Grafana Explore** menggunakan datasource **Loki** dengan kueri LogQL `{job="fluent-bit"}`.

![Grafana Explore — Loki Log Stream Fluent Bit](./screenshots/bab10-04-grafana-dashboard-2.png)

**Analisis Hasil:**
- Kueri `{job="fluent-bit"}` berhasil menampilkan histogram volume log (*Logs volume*) dengan total **1.68 K entri `info`**, **351 entri `unknown`**, dan **5 entri `error`** (total data diproses `617 kB`).
- Entri log terstruktur berformat JSON dari kontainer dapat ditelusuri secara *real-time* berdasarkan label `job="fluent-bit"` dan `service_name="fluent-bit"`, sehingga memudahkan proses investigasi insiden tanpa perlu masuk ke masing-masing kontainer secara manual.

---

### 3.4 Backup Basis Data, Validasi SHA-256, dan Uji Restore Otomatis

Keandalan data diuji dengan menjalankan `./scripts/backup.sh` (mengekspor database `classicmodels` menggunakan `mysqldump` dan menghasilkan checksum SHA-256) dilanjutkan `./scripts/restore-test.sh` (memvalidasi integritas checksum dan memulihkan dump ke database sementara `restore_test`).

![Hasil Backup MySQL, SHA-256 Checksum, dan Restore Test PASS](./screenshots/bab10-05-backup-restore.png)

**Analisis Hasil:**
- Berkas backup berhasil dibuat: `backups/classicmodels-20261214-134442.sql`.
- Checksum integritas SHA-256 tercatat:
  `3bbdd6d74ee85f64c67322d9cadf021ce1c9caebfa0f060d0044f2a8684a5138`.
- Proses pemulihan ke database sementara `restore_test` mengembalikan tepat **`122` baris pada tabel `customers`** (identik dengan data produksi), sehingga pengujian berakhir dengan status **`restore test: PASS`**.
- Seluruh berkas `.sql` hasil backup dan `.sha256` dikecualikan dari repositori Git untuk mencegah kebocoran data mentah.

---

### 3.5 Security Gate: Secret Scanning (Gitleaks) dan SAST (Semgrep)

Pemindaian keamanan otomatis dijalankan melalui perintah `make scan` (`./scripts/ci.sh --scan-only`) menggunakan kontainer pemindai terisolasi untuk memastikan tidak ada kredensial tertanam (*hardcoded secrets*) maupun pola kerentanan kode sumber.

![Security Gate Bagian 1 — Gitleaks PASS](./screenshots/bab10-06-security-scan.png)

![Security Gate Bagian 2 — Semgrep SAST PASS](./screenshots/bab10-06-security-scan-2.png)

**Analisis Hasil:**
1. **Gitleaks (`zricethezav/gitleaks:v8.21.2`):** Memindai seluruh 7 commit riwayat Git dalam waktu **`63.4ms`** dengan hasil **`no leaks found`** → **`gitleaks: PASS`**.
2. **Semgrep (`returntocorp/semgrep:1.96.0`):** Memindai berkas kode sumber terlacak Git (8 file dianalisis, 4 file dilewati sesuai `.semgrepignore`) dengan aturan keamanan proyek, menghasilkan **`0 findings`** → **`semgrep: PASS`**.
3. Laporan hasil pemindaian tersimpan otomatis sebagai artefak terstruktur (`gitleaks.json`, `semgrep.sarif`, dan `pipeline.log`) pada direktori `evidence/ci/4311c17`.

---

### 3.6 Pengumpulan Evidence Manifest dan Pembersihan Stack (*Cleanup*)

Sebagai tahap akhir dokumentasi audit (*traceability*), dijalankan `make evidence` (`./scripts/collect-evidence.sh`) untuk menyusun manifest status sistem (`evidence/manifest.md`), kemudian seluruh layanan dihentikan secara tertib dengan `make down` (`./scripts/compose.sh --all down`).

![Pengumpulan Evidence dan Manifest Artefak](./screenshots/bab10-07-evidence.png)

![Pembersihan Stack dengan make down](./screenshots/bab10-08-cleanup.png)

**Analisis Hasil:**
- **`evidence/manifest.md`** merekam metadata audit secara lengkap: Commit `4311c17`, Image `axon-sales:local` (`sha256:e08d11ad8d5ec022aa942a20e58bd1bde0394f0c53a7e89c25d5212de275063c`), `Health dashboard: 200`, `Target down: 0`, `Log streams: 1`, dan `Non-loopback port: 0`.
- Perintah `make down` menghentikan dan menghapus seluruh **10 kontainer** beserta **4 bridge network** (`axon_obs-net`, `axon_db-net`, `axon_app-net`, `axon_edge`) secara bersih (`14/14 Removed`) tanpa meninggalkan proses menggantung maupun konflik port pada host.

---

## 4. Evaluasi Keamanan, Risiko, dan Rekomendasi Produksi

| Aspek | Implementasi pada Praktikum | Risiko Tersisa / Kesenjangan | Rekomendasi untuk Lingkungan Produksi |
| --- | --- | --- | --- |
| **Transport Security** | Reverse proxy Nginx unprivileged pada `127.0.0.1:8080` (HTTP lokal) | Trafik belum terenkripsi TLS jika dibuka di luar loopback | Terapkan terminasi TLSv1.3 dengan sertifikat terkelola (Let's Encrypt / internal PKI) dan header HSTS di Nginx |
| **Autentikasi & Otorisasi** | Dashboard dapat diakses langsung di localhost tanpa login | Belum ada kontrol akses pengguna (*RBAC*) pada aplikasi BI | Integrasikan reverse proxy dengan Identity Provider OIDC/Keycloak (seperti pola Bab 9) melalui *oauth2-proxy* |
| **Manajemen Rahasia** | Kredensial acak disimpan di `.env` (`chmod 600`) dan diabaikan `.gitignore` | Rahasia masih berupa berkas teks datar pada disk host | Gunakan *secret manager* (HashiCorp Vault / Docker Secrets / KMS) dengan rotasi kredensial berkala |
| **Supply Chain & CI/CD** | Gitleaks dan Semgrep berhasil dijalankan sebagai *security gate* | Pemindaian lokal bergantung pada disiplin eksekusi manual | Wajibkan *branch protection* dengan eksekusi otomatis Gitleaks, Semgrep, Trivy CVE gate, dan penandatanganan image (Cosign) pada setiap *Pull Request* |
| **Retensi & Backup Offsite** | Backup `mysqldump` + SHA-256 + uji restore otomatis ke `restore_test` | Berkas backup masih tersimpan di host yang sama dengan database | Sinkronkan backup terenkripsi ke penyimpanan *offsite* (S3/Object Storage berfitur *Object Lock*) dan jadwalkan uji restore berkala |

---

## 5. Kesimpulan

Seluruh tahapan implementasi dan verifikasi pada **Bab 10 — Axon Sales DevOps Platform** telah berhasil dilaksanakan dan lulus seluruh kriteria pengujian:
1. Transformasi studi kasus BI menjadi layanan web **Streamlit + MySQL 8.0 + Nginx Unprivileged** berjalan stabil bersama stack observability dan logging (**10 kontainer aktif**, seluruh healthcheck **`healthy`**, dan verifikasi `./scripts/verify-stack.sh` berstatus **`OK`**).
2. Seluruh data bisnis pada 3 halaman dashboard (*Home*, *Products*, *Sales*) tervalidasi akurat (`$9,604,190.61`, `326` orders, `122` customers, `105,516` units) menggunakan akun basis data *read-only*.
3. Pilar **observability** berjalan menyeluruh: **5/5 target Prometheus `UP`**, dashboard **Grafana `Axon — Application`** menampilkan metrik aplikasi *real-time* (p95 query `10–21 ms`, 0 error), dan log terpusat **Fluent Bit → Loki** dapat ditelusuri melalui LogQL `{job="fluent-bit"}`.
4. Pilar **keandalan data dan keamanan** terverifikasi tuntas: *logical backup* dengan validasi SHA-256 lulus uji pemulihan (`restore test: PASS`, `122` customers), *security gate* **Gitleaks** (`no leaks found`) dan **Semgrep** (`0 findings`) lulus penuh, serta manifest audit terekam sebelum stack dibersihkan secara tertib melalui `make down`.
