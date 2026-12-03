# LAPORAN PRAKTIKUM DEVSECOPS
## BAB 7: MONITORING RESOURCE DENGAN PROMETHEUS, CADVISOR, NODE EXPORTER, DAN GRAFANA

**Topik:** Resource & Container Monitoring (Prometheus, Node Exporter, cAdvisor), Recording & Alerting Rules (`promtool`), Load Testing (`load-generator`), Negative Test Alert `TargetDown`, Dashboard Provisioning Grafana, dan Integrasi Log Bab 6 (*Least-Privilege* `grafana_reader`)

## 1. TUJUAN PRAKTIKUM

1. Membangun stack observabilitas metrik host dan container berbasis Docker Compose menggunakan **Prometheus**, **Node Exporter**, **cAdvisor**, dan **Grafana** dengan provisioning deklaratif (*Infrastructure as Code*) serta pembatasan eksposur jaringan.
2. Memvalidasi konfigurasi, *recording rules*, dan *alerting rules* secara otomatis menggunakan `promtool check config`, `promtool check rules`, dan unit test deklaratif `promtool test rules`.
3. Menganalisis metrik host (CPU, memori, kapasitas filesystem) dan metrik container melalui PromQL, menguji lonjakan beban komputasi menggunakan `load-generator`, serta memverifikasi siklus deteksi dan pemulihan alert `TargetDown`.
4. Mengintegrasikan sumber data log transaksi Bab 6 (`PostgreSQL Logs Bab 6`) ke Grafana melalui jaringan lintas-stack menggunakan peran *least-privilege* read-only (`grafana_reader`).

---

## 2. ARSITEKTUR & TOPOLOGI SISTEM

Stack monitoring Bab 7 memisahkan jalur pengambilan metrik internal (`bab7-monitoring-net`) dari antarmuka akses operator (`127.0.0.1:9090` dan `127.0.0.1:3000`), sekaligus terhubung secara read-only ke database log Bab 6:

```mermaid
flowchart TD
    HOST_UI["Operator Host (Browser / curl)"] -->|"127.0.0.1:9090"| PROM["prometheus (v3.14.0)"]
    HOST_UI -->|"127.0.0.1:3000"| GRAF["grafana (13.1.4)"]

    subgraph NET_MON ["Network: bab7-monitoring-net (bridge internal)"]
        PROM -->|"Pull Scrape 15s (:9100)"| NE["node-exporter (v1.12.1)"]
        PROM -->|"Pull Scrape 15s (:8080)"| CAD["cadvisor (v0.60.5)"]
        GRAF -->|"PromQL Query"| PROM
        LOAD["load-generator (profile: load, 0.5 CPU / 64m)"] -.->|"CPU Stress"| CAD
    end

    HOST_OS["Host Linux OS (/host:ro, pid:host)"] -.-> NE
    DOCKER["Docker Engine & Cgroups (/sys, /var/lib/docker:ro)"] -.-> CAD
    GRAF -->|"SQL Read-Only (role: grafana_reader)"| LOGDB[("log-db Bab 6 (alias: postgres-db:5432)")]
```

### 2.1. Tabel Komponen Layanan

| Service | Image | Peran & Tanggung Jawab | Eksposur Jaringan | Kontrol Hardening |
|---|---|---|---|---|
| `prometheus` | `prom/prometheus:v3.14.0` | Time-series database (retensi 7 hari), scrape target 15s, evaluasi recording & alert rules | `127.0.0.1:9090->9090/tcp` | `no-new-privileges:true`, config `:ro` |
| `grafana` | `grafana/grafana:13.1.4` | Visualisasi dashboard terprovisi & korelasi log SQL | `127.0.0.1:3000->3000/tcp` | `GF_AUTH_ANONYMOUS_ENABLED=false`, `GF_USERS_ALLOW_SIGN_UP=false`, `no-new-privileges:true` |
| `node-exporter` | `prom/node-exporter:v1.12.1` | Eksposur metrik host Linux (CPU, memori, filesystem) | Internal `9100/tcp` (tanpa port host) | `read_only: true`, `/:/host:ro,rslave`, `no-new-privileges:true` |
| `cadvisor` | `ghcr.io/google/cadvisor:v0.60.5` | Eksposur metrik isolasi resource per container | Internal `8080/tcp` (tanpa port host) | Mount host `:ro`, hanya internal network |
| `load-generator` | `alpine:3.20` | Generator beban CPU terkendali (`profiles: [load]`) | Internal `monitoring-net` | `cpus: 0.50`, `mem_limit: 64m`, `read_only: true`, `no-new-privileges:true` |

---

## 3. HASIL PENGUJIAN DAN BUKTI EKSEKUSI

### 3.1. Validasi Compose, Status Container, `verify-stack.sh`, dan Unit Test `promtool`

Validasi menyeluruh dijalankan untuk memastikan berkas `compose.yaml`, 4 container utama, 3 target scrape, validitas PromQL, 5 recording rules, 5 alerting rules, serta unit test `rules.test.yml` seluruhnya lulus:

```bash
docker compose config --quiet && echo "[PASS] YAML valid"
docker compose ps
./scripts/verify-stack.sh
docker compose exec -T prometheus promtool test rules /etc/prometheus/tests/rules.test.yml
```

* **Hasil:**
  * `[PASS] YAML valid`; keempat container aktif (`bab-7-cadvisor-1` `Up (healthy)`, `bab-7-grafana-1`, `bab-7-node-exporter-1`, `bab-7-prometheus-1`), dengan **hanya `prometheus` dan `grafana`** yang membuka port loopback ke host.
  * `./scripts/verify-stack.sh` lulus penuh (`Prometheus siap`, `Grafana siap`, `Sedikitnya tiga target berstatus up`, 4 ekspresi PromQL valid, `recording-rules.yml: 5 rules found`, `alert-rules.yml: 5 rules found`).
  * `promtool test rules /etc/prometheus/tests/rules.test.yml` mengembalikan **`SUCCESS`**.

![Gambar 1: Validasi Compose, Status Container, Verify Stack, dan Unit Test Promtool](./screenshots/bab7-01-compose-verify.png)  
*Gambar 1: Hasil verifikasi menyeluruh stack Bab 7 (`docker compose ps`, `./scripts/verify-stack.sh`, dan `promtool test rules` berstatus `SUCCESS`).*

---

### 3.2. Verifikasi Target Scrape Prometheus (Browser)

Halaman **Status → Target health** pada `http://localhost:9090/targets` diperiksa untuk memastikan mekanisme *pull scraping* berjalan normal:

* **Hasil:** Seluruh 3 target aktif berstatus hijau **`UP` (`1/1 up`)**:
  * `cadvisor` (`http://cadvisor:8080/metrics`, durasi scrape ~366ms)
  * `node-exporter` (`http://node-exporter:9100/metrics`, durasi scrape ~48ms)
  * `prometheus` (`http://prometheus:9090/metrics`, durasi scrape ~10ms)

![Gambar 2: Target Scrape Prometheus Berstatus UP](./screenshots/bab7-02-prometheus-targets.png)  
*Gambar 2: Tampilan halaman Target Health Prometheus (`http://localhost:9090/targets`) menampilkan ketiga target dalam status `UP`.*

---

### 3.3. Pengujian Query PromQL Metrik Host dan Container

Query PromQL diuji melalui HTTP API Prometheus (`up`, *recording rules* CPU & memori host) serta Prometheus Web UI (`rate(container_cpu_usage_seconds_total[5m])`):

```bash
curl -fsS --get --data-urlencode 'query=up' http://127.0.0.1:9090/api/v1/query
curl -fsS --get --data-urlencode 'query=instance:node_cpu_utilisation:ratio_rate5m' http://127.0.0.1:9090/api/v1/query
curl -fsS --get --data-urlencode 'query=instance:node_memory_utilisation:ratio' http://127.0.0.1:9090/api/v1/query
```

* **Hasil:**
  * `up`: ketiga job (`prometheus`, `node-exporter`, `cadvisor`) mengembalikan nilai `"1"`.
  * `instance:node_cpu_utilisation:ratio_rate5m`: mengembalikan rasio utilisasi CPU host `0.13488` (~13,5%).
  * `instance:node_memory_utilisation:ratio`: mengembalikan rasio utilisasi memori host `0.43405` (~43,4%).
  * `rate(container_cpu_usage_seconds_total[5m])` di Prometheus UI menghasilkan **`126` result series** dalam `14ms`.

![Gambar 3a: Query PromQL Host Metrics via API](./screenshots/bab7-03-prometheus-query.png)  
*Gambar 3a: Hasil query PromQL `up` dan recording rules CPU serta memori host melalui API Prometheus.*

![Gambar 3b: Query PromQL Container CPU Rate di Prometheus Web UI](./screenshots/bab7-03-prometheus-query-2.png)  
*Gambar 3b: Eksekusi `rate(container_cpu_usage_seconds_total[5m])` pada Prometheus Web UI menghasilkan 126 series aktif.*

---

### 3.4. Pengujian Beban CPU Terkendali (`load-generator`)

Container `bab-7-load-generator-1` (dibatasi `cpus: 0.50` dan `mem_limit: 64m`) diaktifkan sementara menggunakan profil `load`:

```bash
docker compose --profile load up -d load-generator
docker compose --profile load ps
sleep 25
curl -fsS --get --data-urlencode 'query=sum by (name) (rate(container_cpu_usage_seconds_total{name=~".*load-generator.*"}[1m]))' http://127.0.0.1:9090/api/v1/query
docker compose --profile load stop load-generator
```

* **Hasil:** Container `bab-7-load-generator-1` berjalan terkendali dalam batas limit resource dan berhasil dihentikan kembali. Query instan tepat setelah 25 detik mengembalikan vektor kosong (`"result":[]`) karena `rate()` membutuhkan minimal dua titik sampel scrape untuk series baru; namun kenaikan beban CPU container `bab-7-load-generator-1` tercatat jelas pada grafik historis *Container CPU Usage - Rate (cAdvisor)* di dashboard Grafana (terlihat pada Gambar 6 di rentang `17:45–17:50`).

![Gambar 4: Uji Beban CPU dengan Profile load-generator](./screenshots/bab7-04-load-test.png)  
*Gambar 4: Aktivasi, verifikasi status, dan penghentian `bab-7-load-generator-1` melalui `--profile load`.*

---

### 3.5. Negative Test Alert `TargetDown` dan Pemulihan (`node-exporter`)

Ketahanan deteksi insiden diuji dengan menghentikan `node-exporter` sementara lalu menyalakannya kembali:

```bash
docker compose stop node-exporter
sleep 40
curl -fsS --get --data-urlencode 'query=up{job="node-exporter"}' http://127.0.0.1:9090/api/v1/query
curl -fsS http://127.0.0.1:9090/api/v1/alerts
docker compose start node-exporter
sleep 20
curl -fsS --get --data-urlencode 'query=up{job="node-exporter"}' http://127.0.0.1:9090/api/v1/query
```

* **Hasil:**
  * **Saat `node-exporter` dihentikan:** `up{job="node-exporter"}` turun menjadi **`"0"`**, dan `/api/v1/alerts` mengaktifkan alert **`TargetDown`** (`severity="warning"`, `category="availability"`, `state="pending"`, pesan `"Job node-exporter gagal discrape selama sedikitnya satu menit."`).
  * **Setelah `node-exporter` dinyalakan kembali:** `up{job="node-exporter"}` pulih kembali ke **`"1"`** dalam satu siklus scrape.

![Gambar 5: Negative Test Alert TargetDown dan Pemulihan Target](./screenshots/bab7-05-alert-recovery.png)  
*Gambar 5: Bukti transisi `up=0` + aktivasi alert `TargetDown` saat `node-exporter` berhenti, lalu pemulihan ke `up=1` setelah dinyalakan kembali.*

---

### 3.6. Dashboard Visualisasi Terpadu di Grafana (Browser)

Dashboard terprovisi **Bab 7 - Monitoring Resource & Centralized Log** diakses pada `http://localhost:3000`:

* **Hasil:** Seluruh panel metrik terisi data real-time secara akurat:
  * **Host CPU Usage (%):** `6.81%`
  * **Host Memory Usage (%):** `43.6%`
  * **Root Filesystem Available:** `226 GiB`
  * **Prometheus Target Status:** `3` (terlihat jelas penurunan sesaat ke `2` dan pemulihan ke `3` hasil *negative test* `node-exporter`!)
  * **Container CPU Usage - Rate (cAdvisor)** & **Container Memory Usage (cAdvisor):** menampilkan seri metrik seluruh container Bab 6 (`pmb-lab-*`) dan Bab 7 (`bab-7-*`), termasuk lonjakan beban `bab-7-load-generator-1`.

![Gambar 6: Dashboard Grafana Bab 7 Terisi Metrik Real-Time](./screenshots/bab7-06-grafana-dashboard.png)  
*Gambar 6: Dashboard Grafana `Bab 7 - Monitoring Resource & Centralized Log` menampilkan metrik host, container cAdvisor, jejak `load-generator`, dan penurunan sesaat target status.*

---

### 3.7. Integrasi Cross-Network Log Bab 6 ke Grafana (*Read-Only Role*)

Integrasi lintas-stack antara Grafana Bab 7 dan `log-db` Bab 6 dijalankan menggunakan `./scripts/connect-bab6.sh`, lalu diverifikasi melalui **Grafana Explore** pada datasource **`PostgreSQL Logs Bab 6`**:

```bash
./scripts/connect-bab6.sh
```

```sql
SELECT
    time AS "time",
    tag,
    replace(data ->> 'container_name', '/', '') AS container_name,
    data ->> 'source' AS source,
    data ->> 'log' AS log_message
FROM logs.fluentbit
ORDER BY time DESC
LIMIT 20;
```

* **Hasil:**
  * `./scripts/connect-bab6.sh` menghubungkan `log-db` ke `bab7-monitoring-net` (alias `postgres-db`), memberikan hak akses terbatas (`GRANT CONNECT`, `GRANT USAGE ON SCHEMA logs`, `GRANT SELECT` untuk `grafana_reader`), dan merestart Grafana (`[PASS] PostgreSQL Bab 6 terhubung dengan role read-only.`).
  * Grafana Explore sukses menampilkan tabel rekaman log transaksi container Bab 6 (`pmb.pmb-lab-auth-service-1`, `pmb.pmb-lab-registration-api-1`) secara *real-time*.

![Gambar 7a: Eksekusi Skrip Integrasi connect-bab6.sh](./screenshots/bab7-07-integrasi-bab6-1.png)  
*Gambar 7a: Output `./scripts/connect-bab6.sh` yang mengonfirmasi provisioning role read-only `grafana_reader` berhasil (`[PASS]`).*

![Gambar 7b: Query SQL Log Bab 6 pada Grafana Explore](./screenshots/bab7-07-integrasi-bab6-2.png)  
*Gambar 7b: Tampilan Grafana Explore (`PostgreSQL Logs Bab 6`) berhasil mengeksekusi query SQL pada `logs.fluentbit` dengan hak akses read-only.*

---

## 4. ANALISIS WAJIB

### 4.1. Masalah yang Muncul dan Proses Diagnosis

1. **Vektor Kosong (`"result":[]`) pada Query Instan `rate()` saat Pengujian `load-generator`:**
   * **Gejala:** Pada Gambar 4 (`bab7-04-load-test.png`), setelah container `load-generator` dijalankan dan ditunggu 25 detik, query `rate(container_cpu_usage_seconds_total{name=~".*load-generator.*"}[1m])` mengembalikan `"result":[]`.
   * **Diagnosis:** Dengan `scrape_interval: 15s`, container baru belum tentu memiliki minimal dua sampel counter cAdvisor yang sudah terindeks saat query dieksekusi pada detik ke-25, padahal fungsi `rate()` secara matematis membutuhkan minimal 2 titik data dalam rentang waktu `[1m]` untuk menghitung turunan laju per detik. Verifikasi silang pada grafik time-series dashboard Grafana (Gambar 6, rentang `17:45–17:50`) membuktikan bahwa `bab-7-load-generator-1` memang terekam menaikkan konsumsi CPU begitu sampel berikutnya tersimpan.
   * **Tindakan Korektif:** Memastikan durasi pemanasan pengujian beban minimal 2–3 kali `scrape_interval` (≥ 45 detik) sebelum menjalankan query instan `rate()`, serta memverifikasi tren historis melalui grafik Grafana.

2. **Pemilihan Datasource dan Mode SQL pada Grafana v13.1.4:**
   * **Gejala:** Pada tampilan Grafana Explore versi 13.1.4, nama datasource `PostgreSQL Logs Bab 6` tidak langsung terlihat sebagai label teks panjang karena pemilih datasource diringkas menjadi ikon dropdown di sebelah `Outline`, serta editor default berada di mode `Builder`.
   * **Diagnosis & Tindakan Korektif:** Memeriksa `grafana/provisioning/datasources/datasources.yml` dan memastikan `POSTGRES_DB=logdb` pada `.env` Bab 7 selaras dengan `LOG_DB_NAME=logdb` pada Bab 6, lalu memilih `PostgreSQL Logs Bab 6` dari dropdown ikon datasource, beralih ke mode `Code` dengan format `Table`, sehingga tabel log `logs.fluentbit` langsung tampil lengkap (Gambar 7b).

### 4.2. Risiko Keamanan dan Operasional yang Relevan

1. **Privilege Tinggi pada `cadvisor` (`privileged: true`) dan Akses Host `node-exporter` (`pid: host`):** `cadvisor` memiliki akses *privileged* dan mount `/var/lib/docker:ro` untuk membaca cgroup runtime; jika container `cadvisor` dikompromikan, penyerang memperoleh visibilitas luas atas seluruh container dan metadata host.
2. **Enkripsi In-Transit Belum Aktif:** Akses HTTP ke Prometheus (`:9090`), Grafana (`:3000`), scrape internal exporter, serta koneksi Grafana ke `postgres-db:5432` (`sslmode: disable`) belum menggunakan TLS.
3. **Ketiadaan Alertmanager & Risiko Kardinalitas Tinggi:** Alert `TargetDown` dan rule lainnya saat ini hanya dievaluasi di Prometheus tanpa kanal notifikasi aktif (Alertmanager). Selain itu, metrik cAdvisor menghasilkan ratusan series (`126` series pada satu metrik saja) yang dapat membengkakkan penggunaan disk TSDB bila container sering dibuat ulang.
4. **Kontrol Keamanan yang Sudah Diterapkan:**
   * Exporter (`node-exporter`, `cadvisor`) tidak dipublikasikan ke host dan hanya dapat diakses dari jaringan internal `bab7-monitoring-net`.
   * Port Prometheus dan Grafana dibatasi hanya pada `127.0.0.1`, login anonim & pendaftaran mandiri Grafana dinonaktifkan, dan integrasi log Bab 6 menerapkan **Principle of Least Privilege** melalui role khusus read-only `grafana_reader`.

### 4.3. Rekomendasi Perbaikan untuk Lingkungan Production-Like

1. **Reverse Proxy TLS, SSO/OIDC, dan RBAC:** Tempatkan Grafana dan Prometheus di belakang reverse proxy HTTPS dengan autentikasi terpusat (OIDC/Keycloak) dan pemisahan peran (*Viewer* vs *Editor* vs *Admin*).
2. **Integrasi Alertmanager & Runbook Operasional:** Tambahkan komponen **Alertmanager** dengan routing berbasis severity (Slack/Email/PagerDuty), mekanisme *grouping*, *inhibition*, dan tautan langsung ke *runbook* penanganan insiden.
3. **Hardening & Kontrol Kardinalitas Metrik:** Terapkan `metric_relabel_configs` pada Prometheus untuk membuang label berkardinalitas tinggi yang tidak relevan, aktifkan TLS (`sslmode=verify-full`) pada koneksi PostgreSQL, pindahkan kredensial `.env` ke secret manager/Docker Secrets, serta evaluasi pembatasan *capability* Linux seminimal mungkin pada agen monitoring.
4. **Retensi & Skalabilitas Jangka Panjang:** Gunakan *remote write* ke penyimpanan time-series jangka panjang (Thanos/Mimir/VictoriaMetrics) dan monitor kapasitas disk volume `prom-data` dengan alert khusus.

---

## 5. JAWABAN EVALUASI DAN LATIHAN MANDIRI

### 1. Mengapa Prometheus menggunakan scrape model dan bukan hanya push model?
Pada *pull/scrape model*, Prometheus secara aktif mengambil metrik dari endpoint `/metrics` tiap target sesuai jadwal terpusat (`scrape_interval`). Keunggulannya:
* **Deteksi Ketersediaan Otomatis (`up` metric):** Jika target mati atau tidak merespons scrape, Prometheus langsung mengetahui dan menetapkan `up = 0` (seperti terbukti pada pengujian `TargetDown`), sedangkan pada *push model* server tidak mudah membedakan antara target yang mati dengan target yang sekadar sedang tidak mengirim data.
* **Kontrol Beban Terpusat:** Prometheus menentukan sendiri laju pengambilan data sehingga terhindar dari banjir push (*thundering herd*) saat ribuan target mengirim metrik bersamaan.
* **Kemudahan Debugging & Service Discovery:** Operator dapat langsung menguji metrik target via `curl http://<target>/metrics`, dan target baru dapat ditemukan otomatis tanpa perlu menyimpan alamat server monitoring di setiap aplikasi. *(Pushgateway hanya dipakai sebagai pelengkap untuk short-lived batch jobs.)*

### 2. Apa dampak `scrape_interval` terlalu kecil terhadap storage dan network?
* **Lonjakan Beban Storage (TSDB):** Interval yang terlalu kecil (misal 1–2 detik dibandingkan 15 detik) melipatgandakan jumlah sampel yang ditulis per menit hingga 7–15 kali lipat, mempercepat pertumbuhan disk TSDB, meningkatkan tekanan *compaction*, serta memperbesar konsumsi RAM untuk blok *head* in-memory.
* **Overhead Jaringan & CPU:** Frekuensi HTTP scrape yang sangat rapat meningkatkan trafik jaringan internal serta membebani CPU target (terutama `cadvisor` yang memiliki banyak series per scrape, seperti terlihat pada Gambar 2 di mana satu scrape `cadvisor` saja memakan `366ms`). Jika durasi scrape melampaui `scrape_interval`, terjadi *scrape timeout* dan hilangnya sampel.

### 3. Mengapa `rate` diperlukan untuk counter seperti `node_cpu_seconds_total`?
Metrik bertipe **counter** (seperti `node_cpu_seconds_total` dan `container_cpu_usage_seconds_total`) adalah nilai akumulatif yang terus naik secara monoton sejak sistem atau container dinyalakan, dan hanya turun ke nol ketika terjadi restart (*counter reset*). Membaca nilai mentah counter tidak bermakna untuk mengetahui beban saat ini (karena hanya mencerminkan total detik sejak boot). Fungsi **`rate(metric[5m])`** menghitung laju perubahan rata-rata per detik dalam rentang waktu tertentu **sekaligus secara otomatis menangani counter reset** akibat container/host restart, sehingga menghasilkan ukuran utilisasi yang akurat dan dapat dibandingkan.

### 4. Apa indikator awal container mengalami memory pressure?
1. **`container_memory_working_set_bytes` mendekati `container_spec_memory_limit_bytes`** (misalnya rasio > 80–85% secara konsisten) — *working set* adalah metrik paling akurat karena mencerminkan memori aktif yang tidak mudah di-reclaim oleh kernel (berbeda dari *total usage* yang mencakup page cache).
2. **Peningkatan `container_memory_failures_total` (`pgmajfault`)** dan **aktivitas swap / reclaim memori tinggi**, yang menandakan kernel mulai kesulitan mengalokasikan halaman memori baru.
3. **Kenaikan latensi aplikasi / GC pause** sebelum akhirnya container dihentikan paksa oleh kernel melalui **OOMKilled (`Exit Code 137`)**.

### 5. Bagaimana menghubungkan alert metrics dengan pencarian log?
Metrik memberi tahu **"apa yang sedang bermasalah dan kapan mulainya"**, sedangkan log memberi tahu **"mengapa masalah itu terjadi secara rinci"**. Korelasi keduanya dilakukan melalui langkah sistematis:
1. **Identifikasi Konteks dari Alert Metrik:** Ambil *timestamp* (`activeAt`), nama *service/container* (`name` atau `job`), dan jenis gejala (misal lonjakan CPU, memory pressure, atau `TargetDown` pada `17:58`).
2. **Filter Log Berdasarkan Rentang Waktu dan Label Service yang Sama:** Buka **Grafana Explore** pada datasource **`PostgreSQL Logs Bab 6`** menggunakan rentang waktu identik (`$__timeFilter(time)`) dan filter `container_name` / `tag` yang sesuai dengan container yang memicu alert.
3. **Telusuri Event Error & `request_id`:** Cari event berlevel `WARN`/`ERROR` pada rentang tersebut lalu lacak `request_id` terkait untuk merekonstruksi akar penyebab insiden (*root cause analysis*) secara *end-to-end* tanpa mengandalkan asumsi korelasi semata.

---

## 6. KESIMPULAN

Praktikum Bab 7 berhasil memverifikasi sistem observabilitas terpadu berbasis **Prometheus v3.14.0**, **Node Exporter v1.12.1**, **cAdvisor v0.60.5**, dan **Grafana 13.1.4** secara deklaratif. Seluruh pengujian utama — validasi `compose.yaml`, unit test `promtool` (`SUCCESS`), status 3 target `UP`, query PromQL host & container (`126` series), simulasi beban `load-generator`, *negative test* aktivasi dan pemulihan alert `TargetDown`, visualisasi dashboard real-time Grafana, serta integrasi lintas-jaringan log Bab 6 menggunakan peran *read-only* `grafana_reader` — terbukti berjalan dengan baik (PASS).
