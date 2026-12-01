# LAPORAN PRAKTIKUM DEVSECOPS
## BAB 4: WEB SERVICE CONTAINER — APACHE, NGINX, REVERSE PROXY, DAN TLS

**Topik:** Nginx Reverse Proxy, TLS Termination (TLSv1.2/TLSv1.3 Self-Signed), HTTP-to-HTTPS Redirect, Isolasi Backend Apache & Flask Non-Root, Security Headers, dan Logging Terpisah

## 1. TUJUAN PRAKTIKUM

1. Membangun arsitektur web multi-service dengan **Nginx** sebagai *reverse proxy* tunggal yang meneruskan trafik berdasarkan path URL (`/` ke Apache dan `/api/` ke Flask).
2. Menerapkan **TLS termination** menggunakan sertifikat self-signed (`RSA 2048-bit`, SAN `DNS:localhost,IP:127.0.0.1`), protokol `TLSv1.2`/`TLSv1.3`, pengalihan otomatis HTTP ke HTTPS (`301 Moved Permanently`), serta *HTTP security headers*.
3. Mengisolasi seluruh backend (`apache-web` dan `flask-app`) pada jaringan bridge internal (`bab-4_web-net`) tanpa memublikasikan port backend ke host (*least exposure*).
4. Memverifikasi alur request *client → reverse proxy → backend*, *healthcheck* aplikasi Flask, serta penyimpanan *access log* Nginx di direktori host untuk kebutuhan audit dan debugging.

---

## 2. ARSITEKTUR & TOPOLOGI SISTEM

Seluruh permintaan eksternal dari host lokal hanya masuk melalui satu pintu ingress (`proxy` Nginx pada `127.0.0.1:8081` dan `127.0.0.1:8443`), sedangkan container backend tidak memiliki port publik ke host:

```mermaid
flowchart TD
    HOST_HTTP["Client Host (HTTP 127.0.0.1:8081)"] -->|"301 Redirect ke HTTPS :8443"| PROXY["proxy (nginx:alpine)"]
    HOST_HTTPS["Client Host (HTTPS 127.0.0.1:8443)"] -->|"TLSv1.3 Termination + Security Headers"| PROXY

    subgraph NET_WEB ["Network: bab-4_web-net (bridge internal)"]
        PROXY -->|"location / -> http://apache-web:80"| APACHE["apache-web (httpd:2.4-alpine)"]
        PROXY -->|"location /api/ -> http://flask-app:5000/"| FLASK["flask-app (Flask + Gunicorn, UID 10001)"]
    end

    CERTS["Host ./certs (Bind Mount :ro)"] -.-> PROXY
    CONF["Host ./nginx/conf (Bind Mount :ro)"] -.-> PROXY
    LOGS["Host ./logs/nginx (Bind Mount RW)"] -.-> PROXY
    SITES["Host ./apache/sites (Bind Mount :ro)"] -.-> APACHE
```

### 2.1. Tabel Komponen Layanan

| Service | Image / Build | Peran & Tanggung Jawab | User Runtime | Eksposur Jaringan |
|---|---|---|---|---|
| `proxy` | `nginx:alpine` (`nginx/1.31.10`) | Reverse proxy, redirect HTTP→HTTPS, TLS termination, injeksi *security headers* | Nginx worker | `127.0.0.1:8081->80/tcp`, `127.0.0.1:8443->443/tcp` |
| `apache-web` | `httpd:2.4-alpine` (`Apache/2.4.71`) | Menyajikan konten web statis (`index.html`) untuk path `/` | Default `httpd` | Internal `80/tcp` pada `web-net` (tanpa port host) |
| `flask-app` | Build `./app/Dockerfile` (`python:3.12-slim`) | Layanan API JSON (`/`, `/health`) melalui Gunicorn (2 workers) + `healthcheck` | Non-root `appuser` (UID `10001`) | Internal `5000/tcp` pada `web-net` (tanpa port host) |

### 2.2. Tabel Routing & Header Reverse Proxy

| Path Masuk (Nginx) | Upstream Tujuan | Transformasi & Header Diteruskan |
|---|---|---|
| `http://localhost:8081/*` | Redirect `301` | Dialihkan permanen ke `https://localhost:8443$request_uri` |
| `https://localhost:8443/` | `http://apache-web:80` | `Host`, `X-Real-IP`, `X-Forwarded-For`, `X-Forwarded-Proto` + response headers `nosniff`, `DENY`, `no-referrer` |
| `https://localhost:8443/api/` | `http://flask-app:5000/` | Strip prefix `/api/` menjadi `/` (dan `/api/health` menjadi `/health`), meneruskan `X-Forwarded-Proto: https` |

---

## 3. HASIL PENGUJIAN DAN BUKTI EKSEKUSI

### 3.1. Validasi Struktur File, Permission Sertifikat, dan Compose YAML

Sertifikat TLS laboratorium dibuat dengan OpenSSL (`RSA 2048-bit`, `SAN=DNS:localhost,IP:127.0.0.1`), izin berkas kunci privat diperketat (`chmod 600 certs/lab.key`), dan struktur Compose divalidasi:

```bash
find . -maxdepth 3 -type f | sort
ls -la certs/
docker compose config --services
```

* **Hasil:** Seluruh 8 file konfigurasi/aplikasi/sertifikat lengkap, `lab.key` memiliki izin minimum `-rw-------` (`600`), `lab.crt` berizin `-rw-r--r--` (`644`), dan Compose mengenali tiga service (`apache-web`, `flask-app`, `proxy`) tanpa galat.

![Gambar 1: Validasi Struktur Direktori, Permission Sertifikat, dan Daftar Service](./screenshots/bab4-01-validasi.png)  
*Gambar 1: Verifikasi struktur direktori `bab-4`, izin berkas sertifikat (`lab.key` 600 & `lab.crt` 644), serta hasil `docker compose config --services`.*

---

### 3.2. Build Image dan Status Container (`docker compose up -d --build` & `ps`)

Stack dibangun dan dijalankan di background. Nginx menunggu `flask-app` lulus `healthcheck` (`condition: service_healthy`) sebelum aktif melayani trafik:

```bash
docker compose up -d --build
docker compose ps
```

* **Hasil:**
  * Image `bab-4-flask-app` berhasil dibangun dengan user non-root `appuser` (`UID 10001`).
  * `bab-4-apache-web-1`: `Up`, hanya `80/tcp` internal (tidak dipublikasikan ke host).
  * `bab-4-flask-app-1`: `Up (healthy)` dalam 6,1 detik, hanya `5000/tcp` internal (tidak dipublikasikan ke host).
  * `bab-4-proxy-1`: `Up`, satu-satunya service dengan published port (`127.0.0.1:8081->80/tcp, 127.0.0.1:8443->443/tcp`).

![Gambar 2a: Proses Pull Image Apache dan Build Dockerfile Flask](./screenshots/bab4-02-compose-ps-1.png)  
*Gambar 2a: Proses pull `httpd:2.4-alpine`, build image `bab-4-flask-app` dengan user non-root `appuser`, dan startup stack.*

![Gambar 2b: Status Container pada docker compose ps](./screenshots/bab4-02-compose-ps-2.png)  
*Gambar 2b: Output `docker compose ps` membuktikan `flask-app` berstatus `healthy` dan hanya `proxy` yang memublikasikan port ke host.*

---

### 3.3. Pengujian Redirect HTTP, Halaman Apache HTTPS, Flask API, dan Health Endpoint

Pengujian endpoint dilakukan dari sisi host menggunakan `curl`:

```bash
curl -I http://localhost:8081/
curl -k -i https://localhost:8443/
curl -k https://localhost:8443/api/
curl -k -i https://localhost:8443/api/health
```

* **HTTP Redirect (`http://localhost:8081/`):** Mengembalikan `HTTP/1.1 301 Moved Permanently` dengan header `Location: https://localhost:8443/`.
* **Apache via HTTPS (`https://localhost:8443/`):** Mengembalikan `HTTP/1.1 200 OK`, menampilkan ketiga *security headers* (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`), dan HTML `<h1>Apache di Belakang Nginx</h1>`.
* **Flask API (`https://localhost:8443/api/`):** Mengembalikan JSON `{"forwarded_proto":"https","message":"API Bab 4 berhasil diakses melalui Nginx","service":"flask-app","status":"ok"}`, membuktikan header `X-Forwarded-Proto: https` diteruskan dengan benar dari Nginx ke Flask.
* **Flask Health (`https://localhost:8443/api/health`):** Mengembalikan `HTTP/1.1 200 OK`, lengkap dengan *security headers* Nginx, dan body `{"status":"healthy"}`.

![Gambar 3a: Uji Redirect 301 dan Halaman Apache HTTPS](./screenshots/bab4-03-uji-curl-1.png)  
*Gambar 3a: Bukti redirect `301 Moved Permanently` dari HTTP `:8081` ke HTTPS `:8443` serta respons `200 OK` halaman Apache dengan security headers.*

![Gambar 3b: Uji Endpoint Flask API dan Healthcheck via Nginx](./screenshots/bab4-03-uji-curl-2.png)  
*Gambar 3b: Respons JSON dari `/api/` (`forwarded_proto: https`) dan `/api/health` (`200 OK`, `{"status":"healthy"}`).*

---

### 3.4. Verifikasi Negosiasi TLS dan Isolasi Jaringan Internal

Handshake TLS diverifikasi menggunakan `openssl s_client`, dan konektivitas DNS internal diverifikasi langsung dari dalam container `proxy`:

```bash
openssl s_client -connect localhost:8443 -servername localhost -brief </dev/null
docker compose exec proxy wget -qO- http://apache-web/
docker compose exec proxy wget -qO- http://flask-app:5000/health
```

* **Hasil Handshake TLS:**
  * `CONNECTION ESTABLISHED`
  * `Protocol version: TLSv1.3`
  * `Ciphersuite: TLS_AES_256_GCM_SHA384`
  * `Peer certificate: CN=localhost, O=DevSecOps Docker Lab`
  * `Signature type: rsa_pss_rsae_sha256` | `Negotiated TLS1.3 group: X25519MLKEM768`
  * Pesan `verify error:num=18:self-signed certificate` muncul sesuai ekspektasi karena sertifikat ditandatangani sendiri untuk lingkungan lab.
* **Hasil Isolasi Internal:** Container `proxy` berhasil mengakses `http://apache-web/` dan `http://flask-app:5000/health` melalui resolusi DNS internal `bab-4_web-net`, sementara backend tetap tidak terekspos ke host.

![Gambar 4: Negosiasi TLSv1.3 dan Uji Koneksi Internal dari Proxy](./screenshots/bab4-04-tls-isolasi.png)  
*Gambar 4: Verifikasi protokol `TLSv1.3` (`TLS_AES_256_GCM_SHA384`) melalui `openssl s_client` dan akses internal `proxy` ke `apache-web` serta `flask-app`.*

---

### 3.5. Verifikasi Access Log di Host dan Log Container Backend

Pemeriksaan log dilakukan pada berkas host `logs/nginx/access.log` serta stdout container backend:

```bash
tail -n 20 logs/nginx/access.log
docker compose logs --tail 10 apache-web flask-app
```

* **Access Log Nginx (di Host):** Mencatat setiap request dari klien (`172.21.0.1`), termasuk `HEAD /` (`301`), `GET /` (`200`, 282 bytes), `GET /api/` (`200`, 117 bytes), `GET /api/health` (`200`, 21 bytes), serta satu request salah ketik `GET /api/health~` (`404`, 207 bytes) beserta *User-Agent* `curl/8.18.0`.
* **Log Container `flask-app-1`:** Menampilkan startup `gunicorn 23.0.0` pada `0.0.0.0:5000` dengan dua worker (`pid: 7` dan `pid: 8`).
* **Log Container `apache-web-1`:** Menampilkan `Apache/2.4.71 (Unix) configured`, peringatan `AH00558` (belum ada direktif `ServerName` global), serta log akses masuk dari IP internal container Nginx (`172.21.0.4`) untuk `GET / HTTP/1.1 200 282`.

![Gambar 5: Access Log Nginx di Host dan Log Container Backend](./screenshots/bab4-05-logs.png)  
*Gambar 5: Bukti `logs/nginx/access.log` tersimpan di direktori host beserta perbandingan log `flask-app-1` dan `apache-web-1`.*

---

### 3.6. Cleanup Lingkungan (`docker compose down`)

Setelah seluruh pengujian lulus, seluruh container dan network stack dibersihkan:

```bash
docker compose down
```

* **Hasil:** Container `bab-4-proxy-1`, `bab-4-apache-web-1`, `bab-4-flask-app-1`, dan network `bab-4_web-net` terhapus dengan bersih.

![Gambar 6: Pembersihan Stack dengan docker compose down](./screenshots/bab4-06-compose-down.png)  
*Gambar 6: Proses penghentian dan penghapusan container serta network Bab 4 melalui `docker compose down`.*

---

## 4. ANALISIS WAJIB

### 4.1. Masalah yang Muncul dan Proses Diagnosis

1. **Potensi Konflik Port Host `8080` dengan Stack Praktikum Sebelumnya:**
   * **Gejala & Diagnosis:** Sebelum menjalankan stack Bab 4, pemeriksaan port aktif pada host (`ss -tlnp`) menunjukkan `127.0.0.1:8080` masih ditempati oleh layanan `registration-api` dari praktikum Bab 6, sedangkan `127.0.0.1:8081` dan `127.0.0.1:8443` dalam keadaan kosong. Jika tetap memakai `"127.0.0.1:8080:80"`, container `proxy` akan gagal start (`port is already allocated`).
   * **Tindakan Korektif:** Memetakan port HTTP host di `compose.yaml` ke `"127.0.0.1:8081:80"` sambil mempertahankan HTTPS pada `"127.0.0.1:8443:443"`. Pengujian `curl -I http://localhost:8081/` langsung mengembalikan `301 Moved Permanently` ke `https://localhost:8443/` tanpa bentrok.

2. **Deteksi Request `404` (`/api/health~`) dan Peringatan `AH00558` pada Analisis Log:**
   * **Gejala & Diagnosis:** Pada `logs/nginx/access.log` (Gambar 5), terlihat satu permintaan `GET /api/health~` mengembalikan status `404` akibat karakter trailing `~` saat pengetikan perintah `curl`, lalu setelah diperbaiki menjadi `/api/health` langsung mengembalikan `200 OK`. Selain itu, log `apache-web-1` menampilkan peringatan `AH00558: Could not reliably determine the server's fully qualified domain name` karena konfigurasi bawaan `httpd:2.4-alpine` tidak menetapkan direktif `ServerName` secara eksplisit.
   * **Tindakan Korektif:** Pengujian ulang endpoint `/api/health` diverifikasi mengembalikan `200 OK`. Untuk menghilangkan peringatan `AH00558` pada produksi, konfigurasi `httpd.conf` dapat ditambahkan `ServerName apache-web`.

### 4.2. Risiko Keamanan dan Operasional yang Relevan

1. **Penggunaan Sertifikat Self-Signed dan `curl -k`:** Sertifikat self-signed tidak diverifikasi oleh *Certificate Authority* (CA) tepercaya. Membiasakan flag `-k` (`--insecure`) di luar lab dapat membuka celah serangan *Man-in-the-Middle* (MitM) karena validasi identitas server dinonaktifkan.
2. **Paparan Private Key TLS (`lab.key`) pada Host & Repositori:** Menyimpan private key di direktori bind mount berisiko bocor jika permission file terlalu longgar atau tidak sengaja ter-commit ke Git. Sebagai mitigasi DevSecOps pada repositori ini, izin `lab.key` diatur `600` di host dan pola `*.key` serta `*.pem` ditambahkan ke `.gitignore` agar kunci privat tidak pernah masuk ke version control.
3. **Ketiadaan Enkripsi Internal (TLS Termination Only):** Enkripsi berakhir di Nginx (`proxy`), sedangkan trafik internal `proxy → apache-web` (`:80`) dan `proxy → flask-app` (`:5000`) masih berupa plain HTTP. Jika satu container dalam `web-net` dikompromikan, lalu lintas internal dapat disadap.
4. **Kebocoran Versi Server (`Server: nginx/1.31.10`) dan Ketiadaan HSTS & Rate Limiting:** Header respons masih menampilkan versi spesifik Nginx (`server_tokens` default `on`), belum menyertakan `Strict-Transport-Security` (HSTS), dan belum memiliki proteksi *rate limiting* terhadap serangan *brute-force* atau *DoS* ringan.
5. **Pertumbuhan File Log pada Host (`logs/nginx`):** Bind mount direktori log ke host tanpa *log rotation* dapat menghabiskan kapasitas disk host secara perlahan.

### 4.3. Rekomendasi Perbaikan untuk Lingkungan Production-Like

1. **Sertifikat CA Tepercaya & Rotasi Otomatis:** Ganti sertifikat self-signed dengan sertifikat resmi dari Let's Encrypt (ACME/Certbot) atau internal PKI/Vault dengan perpanjangan otomatis.
2. **Manajemen Private Key via Docker Secrets / Secret Manager:** Pindahkan kunci privat TLS dari bind mount biasa ke **Docker Secrets** (`/run/secrets/tls_key`) atau KMS/Vault agar tidak tersimpan sebagai file biasa di direktori proyek.
3. **Hardening Nginx & Security Headers Lanjutan:**
   * Nonaktifkan eksposur versi server dengan `server_tokens off;`.
   * Tambahkan `Strict-Transport-Security "max-age=31536000; includeSubDomains" always;` dan `Content-Security-Policy`.
   * Terapkan *rate limiting* (`limit_req_zone`) dan batas ukuran body (`client_max_body_size`) pada endpoint `/api/`.
4. **End-to-End TLS / mTLS (Bila Diperlukan):** Pada jaringan multi-host atau beban kerja sensitif, aktifkan TLS/mTLS antara reverse proxy dan backend agar trafik internal tetap terenkripsi dan terautentikasi.
5. **Container Hardening & Operasional:** Terapkan `read_only: true` pada root filesystem container, `cap_drop: [ALL]`, `security_opt: ["no-new-privileges:true"]`, batasan CPU/RAM (`deploy.resources.limits`), `healthcheck` pada `proxy` & `apache-web`, serta rotasi log (*logrotate* atau pengaliran ke centralized logging).

---

## 5. JAWABAN EVALUASI DAN LATIHAN MANDIRI

### 1. Mengapa reverse proxy tidak seharusnya menjalankan semua logic aplikasi?
Reverse proxy (seperti Nginx) dirancang khusus untuk menangani *edge concerns*: terminasi TLS, *routing* URL, *load balancing*, caching statis, kompresi, *rate limiting*, dan *security headers* secara sangat cepat dengan arsitektur *event-driven*. Jika logika bisnis aplikasi dicampurkan ke reverse proxy:
* **Pelanggaran Separation of Concerns:** Sulit dikembangkan, diuji, dan di-scale secara independen.
* **Memperbesar Attack Surface:** Kerentanan pada kode bisnis langsung mengekspos lapisan gerbang utama (termasuk private key TLS).
* **Keterbatasan Skalabilitas & Maintenance:** Pembaruan logika bisnis akan memaksa restart gateway untuk seluruh layanan di belakangnya.

### 2. Apa perbedaan TLS termination dan end-to-end TLS?
* **TLS Termination (TLS Offloading):** Koneksi HTTPS didekripsi di lapisan *reverse proxy* (seperti pada praktikum ini: klien ↔ Nginx memakai TLSv1.3, lalu Nginx ↔ Apache/Flask memakai HTTP biasa di dalam network internal). Kelebihannya adalah manajemen sertifikat terpusat dan beban CPU enkripsi backend lebih ringan; kekurangannya, trafik internal tidak terenkripsi.
* **End-to-End TLS:** Lalu lintas tetap dienkripsi hingga ke backend — baik melalui *TLS passthrough* maupun *TLS re-encryption* (Nginx mendekripsi, memeriksa/menambahkan header, lalu mengenkripsi ulang ke backend dengan TLS/mTLS). Kelebihannya adalah keamanan *zero-trust* penuh di dalam jaringan internal; kekurangannya adalah kompleksitas distribusi dan rotasi sertifikat internal lebih tinggi.

### 3. Bagaimana cara mengisolasi backend agar tidak langsung diakses dari host?
1. **Jangan mendefinisikan blok `ports:`** pada service backend (`apache-web` dan `flask-app`) di `compose.yaml` — cukup gunakan komunikasi internal port container (`80`, `5000`).
2. **Tempatkan pada *user-defined bridge network* internal** (`web-net`, atau gunakan `internal: true` pada network khusus backend yang bahkan tidak butuh akses internet keluar).
3. **Batasi port ingress proxy** hanya pada interface yang diperlukan (misal `127.0.0.1:8081:80` dan `127.0.0.1:8443:443` untuk lab lokal).

### 4. Apa konsekuensi menyimpan private key TLS di bind mount?
* **Ketergantungan Permission & Kepemilikan Host:** Jika izin file terlalu longgar (misal `644`), user atau proses lain di host dapat membaca private key; sebaliknya jika terlalu ketat dan UID container non-root berbeda, Nginx bisa gagal start.
* **Risiko Kebocoran ke Version Control atau Backup:** Private key yang diletakkan di dalam folder proyek rawan tidak sengaja ter-commit ke Git (bila `.gitignore` keliru) atau tersalin saat mengarsipkan direktori kerja.
* **Sulit Dikelola pada Skala Multi-Host:** Distribusi manual file key ke setiap host menyulitkan rotasi sertifikat dan audit akses dibandingkan menggunakan Docker Secrets atau Secret Manager.

### 5. Bandingkan log Nginx dan log Apache dari sisi format dan kegunaan debugging.
Berdasarkan hasil praktikum pada Gambar 5 (`bab4-05-logs.png`):
* **Format Log:**
  * **Nginx (`logs/nginx/access.log`):** Secara default memakai *Combined Log Format* yang mencakup IP klien yang mengakses proxy (`172.21.0.1`), timestamp, method & URI (`GET /api/ HTTP/1.1`), status code (`200`, `301`, `404`), ukuran body, *Referer*, serta **User-Agent** (`curl/8.18.0`).
  * **Apache (`docker compose logs apache-web`):** Secara default pada `httpd:2.4-alpine` mencetak *Common Log Format* ke stdout (`172.21.0.4 - - [timestamp] "GET / HTTP/1.1" 200 282`) tanpa *Referer* dan *User-Agent*, disertai pesan startup/diagnostic error (seperti `AH00558`, `AH00489`, `AH00094`) pada stream yang sama.
* **Kegunaan Debugging:**
  * **Log Nginx** krusial untuk melacak seluruh trafik masuk dari sisi klien (*edge*), memverifikasi redirect `301`, mendeteksi *typo* URL/404 (`/api/health~`), melihat *User-Agent*, serta mendiagnosis kegagalan upstream (`502 Bad Gateway` / `504 Gateway Timeout`).
  * **Log Apache** krusial untuk memverifikasi bahwa request benar-benar sampai dari reverse proxy (terlihat dari IP sumber `172.21.0.4`, yakni IP internal container `proxy`), memeriksa apakah berkas statis sukses dilayani (`200 282`), serta mendeteksi masalah konfigurasi internal web server (`AH00558`).

---

## 6. KESIMPULAN

Praktikum Bab 4 berhasil mengimplementasikan stack web multi-container berbasis Docker Compose dengan **Nginx** sebagai *reverse proxy* tunggal berproteksi **TLSv1.3** (`TLS_AES_256_GCM_SHA384`), pengalihan otomatis HTTP→HTTPS (`301`), *security headers*, serta isolasi penuh backend **Apache** dan **Flask** (non-root `appuser`, status `healthy`) pada jaringan internal `bab-4_web-net`. Seluruh kriteria verifikasi — mulai dari validasi Compose, isolasi port backend, uji endpoint `/`, `/api/`, `/api/health`, handshake TLS, penyimpanan *access log* di host, hingga cleanup `docker compose down` — berhasil lulus (PASS).
