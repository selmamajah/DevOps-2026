# LAPORAN PRAKTIKUM DEVSECOPS
## BAB 3: DOCKER NETWORK, VOLUME, BIND MOUNT, TMPFS, DAN COMPOSE

* **Penulis:** Selma Humayra ([@selmamajah](https://github.com/selmamajah))
* **Institusi:** Program Studi D4 Teknik Informatika — Politeknik Elektronika Negeri Surabaya (PENS)
* **Mata Kuliah:** DevOps (DevSecOps Terintegrasi)
* **Topik:** User-Defined Bridge Network, Named Volume, Bind Mount (`:ro`), `tmpfs`, dan Orkestrasi Multi-Container Docker Compose (Nginx–Flask–PostgreSQL)
* **Tanggal Pelaksanaan:** 1 Desember 2026
* **Status Pengujian:** **SELURUH PENGUJIAN LULUS (PASS)**

---

## 1. TUJUAN PRAKTIKUM

1. Menerapkan segmentasi jaringan menggunakan *user-defined bridge network* (`frontend` dan `backend`) serta membuktikan resolusi DNS internal antar-container menggunakan nama service.
2. Membedakan karakteristik persistensi, portabilitas, dan keamanan antara *named volume* (`pg-data`), *read-only bind mount* (`./html`, `./nginx.conf`), dan `tmpfs`.
3. Membangun dan memvalidasi berkas deklaratif `compose.yaml` untuk stack aplikasi tiga lapis (Nginx reverse proxy, Flask + Gunicorn non-root, dan PostgreSQL 16) dengan `healthcheck` dan `depends_on` berbasis `condition: service_healthy`.
4. Mengelola siklus hidup aplikasi multi-container menggunakan `docker compose config`, `up -d --build`, `ps`, `logs`, dan `down`, serta mendiagnosis permasalahan operasional secara sistematis.

---

## 2. ARSITEKTUR & TOPOLOGI SISTEM

Stack praktikum Bab 3 terdiri dari tiga layanan utama yang dipisahkan ke dalam dua zona jaringan (*network segmentation*) sehingga database tidak dapat diakses langsung dari host maupun dari reverse proxy:

```mermaid
flowchart TD
    HOST["Host Lokal (127.0.0.1:8081)"] -->|"HTTP :8081 -> :80"| WEB["web (nginx:alpine)"]

    subgraph NET_FE ["Network: bab-3_frontend (bridge)"]
        WEB -->|"proxy_pass http://app:5000"| APP["app (Flask + Gunicorn, UID 10001)"]
    end

    subgraph NET_BE ["Network: bab-3_backend (bridge)"]
        APP -->|"TCP db:5432 (psycopg)"| DB["db (postgres:16-alpine)"]
    end

    BM_HTML["Host ./html (Bind Mount :ro)"] -.-> WEB
    BM_NGINX["Host ./nginx.conf (Bind Mount :ro)"] -.-> WEB
    VOL_PG[("Named Volume: bab-3_pg-data")] -.-> DB
```

### 2.1. Tabel Komponen Layanan

| Service | Image / Build | Peran & Tanggung Jawab | User Runtime | Eksposur Jaringan |
|---|---|---|---|---|
| `web` | `nginx:alpine` | Reverse proxy ke `app:5000` dan penyaji halaman statis `/static.html` | Default Nginx worker | `127.0.0.1:8081 -> 80/tcp` (loopback host), `frontend` |
| `app` | Build `./app/Dockerfile` (`python:3.12-slim`) | Aplikasi API Flask (`/`, `/health`) dijalankan oleh Gunicorn (2 workers) | Non-root `appuser` (UID `10001`) | Internal `5000/tcp` pada `frontend` & `backend` |
| `db` | `postgres:16-alpine` | Basis data relasional `labdb` dengan `healthcheck` (`pg_isready`) | `postgres` | Internal `5432/tcp` hanya pada `backend` |

### 2.2. Tabel Konfigurasi Network & Storage

| Resource | Tipe | Tujuan & Batasan Keamanan |
|---|---|---|
| `bab-3_frontend` | User-defined bridge network | Jalur komunikasi `web` ↔ `app` dengan DNS internal (`app:5000`) |
| `bab-3_backend` | User-defined bridge network | Jalur terisolasi `app` ↔ `db` (`db:5432`); `web` tidak memiliki akses ke database |
| `bab-3_pg-data` | Named Volume | Penyimpanan persisten `/var/lib/postgresql/data` yang tetap aman saat `docker compose down` |
| `./html` & `./nginx.conf` | Bind Mount (`:ro`) | Memetakan file statis dan konfigurasi Nginx dari host secara *read-only* agar container tidak dapat memodifikasi file host |

---

## 3. HASIL PENGUJIAN DAN BUKTI EKSEKUSI

### 3.1. Validasi Struktur Direktori dan Konfigurasi Compose

Sebelum membangun container, seluruh struktur file praktikum dan validitas sintaks `compose.yaml` diperiksa menggunakan `find` dan `docker compose config --services`.

```bash
find . -maxdepth 2 -type f | sort
docker compose config --services
```

* **Hasil:** Seluruh 6 file utama (`app/app.py`, `app/Dockerfile`, `app/requirements.txt`, `compose.yaml`, `html/index.html`, `nginx.conf`) tersedia dan Compose mengenali ketiga service (`db`, `app`, `web`) tanpa galat YAML.

![Gambar 1: Validasi Struktur Direktori dan Daftar Service Compose](./screenshots/bab3-01-validasi.png)  
*Gambar 1: Verifikasi struktur direktori proyek `bab-3` dan validasi daftar service pada `compose.yaml`.*

---

### 3.2. Build Image Aplikasi dan Deteksi Konflik Port Awal

Stack dijalankan pertama kali dengan `docker compose up -d --build`. Proses build image Flask berjalan sukses mencakup instalasi dependensi (`Flask==3.1.2`, `psycopg[binary]==3.2.9`, `gunicorn==23.0.0`) serta pembuatan user non-root `appuser` (`UID 10001`).

![Gambar 2: Pull Image dan Proses Build Dockerfile Flask](./screenshots/bab3-02-compose-ps.png)  
*Gambar 2: Proses pull image base dan build container `bab-3-app` menggunakan user non-root `appuser`.*

Pada tahap startup awal, `bab-3-db-1` mencapai status `Healthy` dalam 6,1 detik dan `bab-3-app-1` berhasil `Started` setelah healthcheck database lulus (`condition: service_healthy`). Namun, `bab-3-web-1` mengalami error `Bind for 127.0.0.1:8080 failed: port is already allocated` karena port `8080` pada host sedang digunakan oleh container lab sebelumnya (Bab 6).

![Gambar 3: Deteksi Konflik Port 8080 saat Startup Awal](./screenshots/bab3-02-compose-ps-Lanjut.png)  
*Gambar 3: Bukti kegagalan bind port `127.0.0.1:8080` pada `bab-3-web-1` sementara `bab-3-db-1` (`healthy`) dan `bab-3-app-1` sudah berjalan.*

---

### 3.3. Resolusi Konflik Port, Status Service (`docker compose ps`), dan Pengujian Endpoint (`curl`)

Setelah pemetaan port pada `compose.yaml` disesuaikan menjadi `127.0.0.1:8081:80` (sesuai panduan troubleshooting Bab 3), stack dijalankan kembali dan diuji pada seluruh endpoint target:

```bash
docker compose up -d
docker compose ps
curl http://localhost:8081/
curl -i http://localhost:8081/health
curl http://localhost:8081/static.html
```

* **Status Container (`docker compose ps`):**
  * `bab-3-app-1`: `Up` (`5000/tcp`)
  * `bab-3-db-1`: `Up (healthy)` (`5432/tcp`)
  * `bab-3-web-1`: `Up` (`127.0.0.1:8081->80/tcp`)
* **Hasil Pengujian Endpoint:**
  * `GET /`: Mengembalikan JSON `"status": "ok"`, `"message": "Nginx, Flask, dan PostgreSQL berhasil terhubung"`, dan versi aktif `"PostgreSQL 16.15 on x86_64-pc-linux-musl, compiled by gcc (Alpine 15.2.0) 15.2.0, 64-bit"`.
  * `GET /health`: Mengembalikan `HTTP/1.1 200 OK` (header `Server: nginx/1.31.10`) dengan body `{"status":"healthy"}` setelah mengeksekusi query `SELECT 1;` ke PostgreSQL.
  * `GET /static.html`: Mengembalikan halaman HTML `Docker Compose Bab 3` yang membuktikan bind mount `:ro` Nginx berfungsi dengan benar.

![Gambar 4: Status Container Sehat dan Pengujian Endpoint curl](./screenshots/bab3-03-uji-curl.png)  
*Gambar 4: Output `docker compose ps` (ketiga container aktif, `db` berstatus `healthy`) dan hasil uji `curl` pada endpoint `/`, `/health`, serta `/static.html`.*

---

### 3.4. Verifikasi Log Sistem (`docker compose logs`)

Pemeriksaan log dilakukan untuk memverifikasi proses inisialisasi dan kesiapan layanan:

```bash
docker compose logs --tail 30
```

* **Hasil:** Log `db-1` mencatat proses inisialisasi database `labdb` selesai (`PostgreSQL init process complete; ready for start up`), PostgreSQL 16.15 mendengarkan koneksi internal pada port `5432`, dan berstatus `database system is ready to accept connections`.

![Gambar 5: Log PostgreSQL pada Service db-1](./screenshots/bab3-04-logs.png)  
*Gambar 5: Cuplikan log `docker compose logs --tail 30` yang membuktikan inisialisasi dan kesiapan PostgreSQL 16.15.*

---

### 3.5. Verifikasi Isolasi Network dan Named Volume

Pemeriksaan resource Docker memastikan isolasi jaringan dan penyimpanan persisten tercipta dengan prefix project `bab-3`:

```bash
docker network ls && docker volume ls
```

* **Network:** Terbentuk dua bridge network terpisah, yaitu `bab-3_frontend` dan `bab-3_backend`.
* **Volume:** Terbentuk named volume `bab-3_pg-data` untuk persistensi data PostgreSQL.

![Gambar 6: Daftar Docker Network dan Volume](./screenshots/bab3-05-network-volume.png)  
*Gambar 6: Verifikasi `bab-3_frontend`, `bab-3_backend`, dan named volume `bab-3_pg-data`.*

---

### 3.6. Penghentian Lingkungan (`docker compose down`)

Setelah seluruh pengujian selesai, stack dihentikan dengan perintah `docker compose down` (tanpa flag `-v`):

```bash
docker compose down
```

* **Hasil:** Ketiga container (`bab-3-web-1`, `bab-3-app-1`, `bab-3-db-1`) dan kedua network (`bab-3_backend`, `bab-3_frontend`) berhasil dihapus secara bersih, sedangkan named volume `bab-3_pg-data` tetap dipertahankan.

![Gambar 7: Penghentian Stack dengan docker compose down](./screenshots/bab3-06-compose-down.png)  
*Gambar 7: Cleanup container dan network menggunakan `docker compose down` tanpa menghapus volume data.*

---

## 4. ANALISIS WAJIB

### 4.1. Masalah yang Muncul dan Proses Diagnosis

Selama pelaksanaan praktikum, ditemukan tiga permasalahan nyata yang berhasil didiagnosis dan diselesaikan:

1. **Konflik Port Host (`127.0.0.1:8080` already allocated):**
   * **Gejala:** Pada percobaan awal (Gambar 3), container `bab-3-web-1` gagal berjalan dengan pesan `Bind for 127.0.0.1:8080 failed: port is already allocated`, dan pengujian `curl http://localhost:8080/` menghasilkan respons redirect ke `/login` milik aplikasi lain.
   * **Diagnosis:** Pemeriksaan port dan proses host (`ss -tlnp` dan `ps -ef`) mengonfirmasi bahwa `127.0.0.1:8080` sedang digunakan oleh container `registration-api` dari praktikum Bab 6 yang masih aktif.
   * **Tindakan Korektif:** Memindahkan port host pada `bab-03/compose.yaml` ke `127.0.0.1:8081:80` setelah memastikan port `8081` kosong di host, lalu menjalankan `docker compose up -d`. Seluruh endpoint kemudian merespons sesuai target tanpa mengganggu layanan Bab 6.

2. **Kegagalan Sub-command `docker compose` saat Dijalankan dengan `sudo`:**
   * **Gejala:** Menjalankan `sudo docker compose up -d --build` menghasilkan galat `unknown shorthand flag: 'd' in -d`.
   * **Diagnosis:** Plugin `docker-compose` terpasang pada direktori home user (`~/.docker/cli-plugins/docker-compose`), bukan pada direktori global sistem (`/usr/libexec/docker/cli-plugins/`). Ketika dijalankan dengan `sudo`, environment `$HOME` berganti ke `/root` sehingga Docker CLI tidak mendeteksi plugin `compose`.
   * **Tindakan Korektif:** Menambahkan user ke grup `docker` (`sudo usermod -aG docker $USER && newgrp docker`) sehingga perintah `docker compose` dapat dijalankan secara langsung tanpa `sudo`.

3. **Ketidaksesuaian Path Routing Nginx untuk `/static.html`:**
   * **Gejala:** Pada konfigurasi referensi awal, blok `location = /static.html` menggunakan direktif `root /usr/share/nginx/html;`, padahal file statis yang dibuat bernama `html/index.html`. Direktif `root` menggabungkan URI ke path sehingga Nginx akan mencari `/usr/share/nginx/html/static.html` dan berpotensi mengembalikan `404 Not Found`.
   * **Diagnosis & Tindakan Korektif:** Mengubah direktif di `nginx.conf` menjadi `alias /usr/share/nginx/html/index.html;` pada `location = /static.html` sehingga permintaan `curl http://localhost:8081/static.html` berhasil menyajikan `index.html` dengan status `200 OK`.

### 4.2. Risiko Keamanan dan Operasional yang Relevan

1. **Kredensial Plaintext pada `compose.yaml`:** Nilai `POSTGRES_PASSWORD` dan `DB_PASS` (`labpass123`) masih dituliskan secara langsung di dalam file Compose sebagai environment variable. Data pada environment variable dapat terbaca melalui `docker inspect`, log crash, atau repositori Git bila diterapkan pada sistem nyata.
2. **Lalu Lintas Tanpa Enkripsi (Plain HTTP & Non-TLS DB):** Komunikasi antara klien ke Nginx (`:8081`), Nginx ke Flask (`app:5000`), dan Flask ke PostgreSQL (`db:5432`) belum menggunakan TLS/HTTPS sehingga rentan terhadap intersepsi pada jaringan bersama.
3. **Ketiadaan Batasan Resource dan Restart Policy:** Belum ada konfigurasi `mem_limit`, `cpus`, maupun `restart: unless-stopped`. Jika terjadi kebocoran memori atau lonjakan trafik, container dapat mengganggu stabilitas host.
4. **Risiko Penghapusan Data Volume & Ketiadaan Backup Otomatis:** Penggunaan `docker compose down -v` secara tidak sengaja akan menghapus volume `pg-data` secara permanen karena belum ada mekanisme backup terjadwal.
5. **Kontrol Keamanan yang Sudah Diterapkan pada Lab Ini:**
   * Binding port dibatasi hanya ke loopback lokal (`127.0.0.1:8081:80`), bukan seluruh interface host (`0.0.0.0`).
   * Segmentasi network memisahkan `frontend` dan `backend` sehingga database tidak terpapar ke host maupun ke container `web`.
   * Container aplikasi Flask dijalankan sebagai non-root (`USER appuser`, UID `10001`).
   * Bind mount konfigurasi dan konten statis Nginx dipasang dalam mode *read-only* (`:ro`).

### 4.3. Rekomendasi Perbaikan untuk Lingkungan Production-Like

1. **Manajemen Secret yang Aman:** Pindahkan seluruh kredensial database dari `environment` ke **Docker Secrets** (`/run/secrets/db_password`) atau secret manager eksternal (seperti HashiCorp Vault / KMS), serta pastikan file `.env` lokal tidak pernah di-commit ke Git.
2. **Enkripsi In-Transit (TLS/HTTPS):** Aktifkan terminasi HTTPS/TLS di Nginx dengan header keamanan (`HSTS`, `X-Content-Type-Options`, `X-Frame-Options`) dan aktifkan `sslmode=require` pada koneksi `psycopg` ke PostgreSQL.
3. **Container Hardening:** Tambahkan `read_only: true` untuk root filesystem container disertai `tmpfs` pada direktori sementara (`/tmp`, `/var/cache/nginx`), `cap_drop: [ALL]`, serta `security_opt: ["no-new-privileges:true"]`.
4. **Reliabilitas, Healthcheck Lengkap, dan Resource Governance:** Tambahkan `healthcheck` pada service `app` (`/health`) dan `web`, tentukan batas CPU/RAM (`deploy.resources.limits`), konfigurasi `restart: unless-stopped`, serta gunakan *image digest pinning* (`@sha256:...`).
5. **Strategi Backup dan Observabilitas:** Implementasikan backup logis terjadwal (`pg_dump` terenkripsi) ke penyimpanan *off-host* dengan uji restore berkala, serta alirkan log seluruh container ke sistem centralized logging.

---

## 5. JAWABAN EVALUASI DAN LATIHAN MANDIRI

### 1. Mengapa user-defined bridge lebih baik daripada default bridge untuk multi-container app?
User-defined bridge menyediakan **resolusi DNS internal otomatis** berbasis nama container atau nama service (misalnya `app:5000` dan `db:5432`), sedangkan default bridge hanya mendukung komunikasi via alamat IP (kecuali memakai opsi `--link` yang sudah deprecated). Selain itu, user-defined bridge menawarkan **isolasi jaringan per-zona** (seperti pemisahan `frontend` dan `backend`), memungkinkan attach/detach container secara dinamis tanpa restart, dan membatasi permukaan serangan (*attack surface*).

### 2. Apa risiko bind mount terhadap keamanan host?
Bind mount memetakan file atau direktori host secara langsung ke dalam container dengan **izin baca-tulis secara default**. Apabila proses di dalam container berhasil dikompromikan (terlebih jika berjalan sebagai `root`), penyerang dapat membaca, mengubah, merusak, atau menghapus file penting pada host, maupun menyisipkan skrip berbahaya. Risiko ini juga mencakup ketergantungan path dan permission host yang rendah portabilitasnya. Mitigasi wajibnya adalah menggunakan opsi `:ro` (*read-only*) bila container tidak perlu menulis, serta menjalankan proses container sebagai non-root user.

### 3. Apa perbedaan `docker compose down` dan `docker compose down -v`?
* **`docker compose down`** menghentikan dan menghapus seluruh **container** dan **network** yang dibuat oleh project Compose, tetapi **mempertahankan named volume** (seperti `bab-3_pg-data`) sehingga data database tetap aman ketika stack dijalankan ulang.
* **`docker compose down -v`** menghapus container, network, **sekaligus seluruh named volume** yang dideklarasikan pada bagian `volumes` di `compose.yaml`. Perintah ini bersifat destruktif karena menghapus seluruh data persisten secara permanen.

### 4. Kapan `depends_on` dengan healthcheck lebih tepat daripada `depends_on` biasa?
`depends_on` biasa hanya menunggu container dependensi berstatus **running (started)**, bukan berarti layanan di dalamnya sudah siap menerima koneksi. Hal ini sering menyebabkan aplikasi gagal konek (*connection refused*) saat database masih melakukan inisialisasi atau recovery. Oleh karena itu, `depends_on` dengan **`condition: service_healthy`** jauh lebih tepat digunakan pada layanan yang memiliki waktu startup/inisialisasi (seperti PostgreSQL, MySQL, Redis, atau broker pesan) agar service konsumen (`app`) baru dimulai setelah pemeriksaan kesiapan (`pg_isready`) benar-benar lulus.

### 5. Bagaimana strategi backup volume untuk database produksi?
Menyalin file mentah direktori data (`/var/lib/postgresql/data`) saat database sedang aktif berisiko menghasilkan backup korup (*inconsistent state*). Strategi yang tepat untuk produksi meliputi:
1. **Logical Backup Terjadwal:** Menjalankan `pg_dump` atau `pg_dumpall` (dengan kompresi dan enkripsi) untuk menghasilkan dump yang konsisten secara transaksional tanpa mematikan layanan.
2. **Physical Backup & Point-in-Time Recovery (PITR):** Menggunakan `pg_basebackup` dikombinasikan dengan WAL archiving (*Write-Ahead Logging*) untuk pemulihan ke titik waktu spesifik.
3. **Penyimpanan Off-Host & Kebijakan Retensi:** Mengirim salinan backup ke storage terpisah (S3/object storage dengan enkripsi dan immutability) menggunakan prinsip 3-2-1.
4. **Uji Restore Berkala (Recovery Drill):** Memverifikasi integritas backup secara rutin pada lingkungan staging terpisah agar waktu pemulihan (*RTO/RPO*) terjamin saat insiden terjadi.

---

## 6. KESIMPULAN

Praktikum Bab 3 berhasil membangun dan memverifikasi arsitektur aplikasi tiga lapis (`Nginx` – `Flask` – `PostgreSQL 16`) berbasis Docker Compose dengan segmentasi jaringan (`frontend` dan `backend`), persistensi data menggunakan named volume (`pg-data`), penyajian file statis melalui bind mount read-only (`:ro`), serta pengendalian urutan startup berbasis `healthcheck`. Seluruh pengujian fungsional (`docker compose config`, `ps`, `curl /`, `/health`, `/static.html`, `logs`, `network ls`, `volume ls`, dan `down`) berjalan lulus (PASS), sekaligus menghasilkan pembelajaran nyata dalam mendiagnosis konflik port host, izin grup Docker, dan konfigurasi routing Nginx.
