# LAPORAN PRAKTIKUM DEVSECOPS
## BAB 9: IDENTITY AND ACCESS MANAGEMENT DENGAN KEYCLOAK DI DOCKER

**Topik:** Identity and Access Management (IAM), OpenID Connect (OIDC) Authorization Code Flow + PKCE `S256`, Role-Based Access Control (RBAC), Realm-as-Code pada Keycloak 26.7.2 & PostgreSQL 17.11, Negative Security Testing, RP-Initiated Logout SSO, dan Hardening Relying Party Flask

## 1. TUJUAN PRAKTIKUM

1. Menjalankan stack **Keycloak 26.7.2** dan **PostgreSQL 17.11** berbasis Docker Compose dengan isolasi port database (`db` tanpa published port), pembatasan loopback (`127.0.0.1`), serta persistensi state realm pada *named volume*.
2. Mendeklarasikan realm `devsecops-lab`, confidential client `flask-app` (Standard Flow, wajib **PKCE `S256`**, redirect URI eksak, `directAccessGrantsEnabled: false`, `fullScopeAllowed: false`, `bruteForceProtected: true`), role (`viewer`, `admin`), dan pengguna (`mahasiswa1`, `adminlab`) sebagai kode (*Realm-as-Code*).
3. Menghubungkan aplikasi relying party **Flask + Authlib** melalui OIDC Authorization Code Flow + PKCE `S256` dengan validasi signature JWKS dan penegakan RBAC di sisi server (`@require_role`), disertai pengujian positif, negatif, serta RP-Initiated Logout SSO.
4. Memverifikasi hardening container aplikasi (`UID 10001`, `read_only`, `cap_drop: ALL`, `pids_limit: 100`, `mem_limit: 256m`) dan mengumpulkan evidence tanpa kebocoran password, client secret, maupun token utuh.

---

## 2. ARSITEKTUR & TOPOLOGI SISTEM

Browser pengguna berinteraksi dengan aplikasi Flask (`127.0.0.1:5000`) dan Keycloak (`http://keycloak.localhost:8081`), sementara pertukaran *authorization code* ke token, pengambilan JWKS, dan koneksi JDBC ke PostgreSQL berlangsung di dalam jaringan `iam-net`:

```mermaid
flowchart TD
    BROWSER["Browser Pengguna (Host Loopback)"] -->|"HTTP :5000 (OIDC RP + RBAC)"| APP["app (Flask + Authlib, UID 10001)"]
    BROWSER -->|"HTTP :8081 (Login, PKCE S256, Logout SSO)"| KC["keycloak 26.7.2 (alias: keycloak.localhost)"]

    subgraph NET_IAM ["Network: devsecops-bab09_iam-net (bridge)"]
        APP -->|"Token Exchange + JWKS Verify (:8081)"| KC
        KC -->|"JDBC internal db:5432"| DB["db (postgres:17.11-alpine3.24)"]
    end

    REALM["Host ./realm/devsecops-lab-realm.json (:ro)"] -.->|"--import-realm"| KC
    VOL[("Named Volume: keycloak-db-data")] -.-> DB
    MGMT["Host Loopback :9000 (/health/ready)"] -.-> KC
```

### 2.1. Tabel Komponen Layanan

| Service | Image / Build | Eksposur Jaringan | Kontrol Keamanan & Hardening |
|---|---|---|---|
| `db` | `postgres:17.11-alpine3.24` | Internal `5432/tcp` (**tanpa port host**) | Volume `keycloak-db-data`, `no-new-privileges`, `cap_drop: ALL` + `cap_add` minimum entrypoint, `pids_limit: 200`, `mem_limit: 512m` |
| `keycloak` | `quay.io/keycloak/keycloak:26.7.2` | `127.0.0.1:8081->8081/tcp`, `127.0.0.1:9000->9000/tcp` | `KC_HOSTNAME=http://keycloak.localhost:8081`, `--import-realm` (`:ro`), `no-new-privileges`, `pids_limit: 400`, `mem_limit: 1024m` |
| `app` | Build `./app` (`python:3.11.16-slim` → `devsecops-bab09-flask:1.0`) | `127.0.0.1:5000->5000/tcp` | `USER 10001:10001`, `read_only: true`, `tmpfs /tmp (noexec,nosuid,32m)`, `cap_drop: ALL`, `no-new-privileges`, `pids_limit: 100`, `mem_limit: 256m` |

### 2.2. Ringkasan Kebijakan Realm & RBAC (`devsecops-lab`)

| Elemen | Konfigurasi | Tujuan Keamanan |
|---|---|---|
| Confidential Client (`flask-app`) | `publicClient: false`, `standardFlowEnabled: true`, `implicitFlowEnabled: false`, `directAccessGrantsEnabled: false` | Memaksa Authorization Code Flow; menolak pengiriman password langsung ke aplikasi |
| PKCE & Redirect URI | `pkce.code.challenge.method: S256`, `redirectUris: ["http://localhost:5000/callback"]` (eksak, tanpa wildcard) | Mencegah *code interception* dan *open redirect* |
| Brute Force & Scope | `bruteForceProtected: true`, `fullScopeAllowed: false`, `scopeMappings: ["viewer", "admin"]` | Membatasi tebakan password dan menerapkan *least-privilege scope* |
| Akun Uji | `mahasiswa1` (`["viewer"]`), `adminlab` (`["viewer", "admin"]`), terpisah dari `kcadmin` | Memisahkan otorisasi aplikasi dari administrasi server Keycloak |

---

## 3. HASIL PENGUJIAN DAN BUKTI EKSEKUSI

### 3.1. Validasi Statis Realm JSON, `.env` Teredaksi, dan Compose

Konfigurasi `.env` dibuat secara acak (`chmod 600`) oleh `./scripts/generate-env.sh`, kemudian seluruh kebijakan JSON realm, sintaks Python, Dockerfile non-root, dan Compose divalidasi dengan `./scripts/validate-lab.sh`:

```bash
ls -l .env
sed -n 's/^\([^=]*\)=.*/\1=<REDACTED>/p' .env
./scripts/validate-lab.sh
docker compose config --services
docker compose config --images
```

* **Hasil:** `.env` berizin `-rw-------` (`600`) dengan seluruh nilai teredaksi (`<REDACTED>`), `PASS: JSON realm dan kebijakan OIDC/RBAC valid`, `PASS: validasi statis selesai`, dan seluruh 3 service beserta tag image terpin terverifikasi.

![Gambar 1: Validasi Statis Realm, Permission .env Redacted, dan Konfigurasi Compose](./screenshots/bab9-01-validasi.png)  
*Gambar 1: Verifikasi permission `.env` (`600`), redaksi nilai variabel, hasil `./scripts/validate-lab.sh`, dan daftar service/image Compose.*

---

### 3.2. Build Stack, Status Container (`docker compose ps`), dan Readiness

Setelah remediasi dependensi `requests==2.34.2` pada `app/requirements.txt` (dijelaskan di Bagian 4.1), image `devsecops-bab09-flask:1.0` dibangun dan seluruh 3 service dijalankan:

```bash
docker compose build app
docker compose up -d app
docker compose ps
curl --fail http://localhost:5000/healthz
```

* **Hasil:**
  * `devsecops-bab09-db-1`: `Up (healthy)`, hanya `5432/tcp` internal (tanpa port host — **IAM-01 PASS**).
  * `devsecops-bab09-keycloak-1`: `Up`, terikat hanya ke `127.0.0.1:8081->8081/tcp` & `127.0.0.1:9000->9000/tcp` (**IAM-02 PASS**).
  * `devsecops-bab09-app-1`: `Up` pada `127.0.0.1:5000->5000/tcp`, `/healthz` mengembalikan `{"status":"UP"}`.

![Gambar 2: Build Image Flask, Status 3 Container, dan Healthcheck UP](./screenshots/bab9-02-up-readiness.png)  
*Gambar 2: Output build `devsecops-bab09-flask:1.0`, `docker compose ps`, dan respons `{"status":"UP"}` dari `http://localhost:5000/healthz`.*

---

### 3.3. Pengujian Login OIDC, RBAC (Perbandingan Sebelum vs Sesudah Perbaikan), dan Logout SSO

Pengujian browser dilakukan pada `http://localhost:5000` untuk memverifikasi alur autentikasi OIDC, penegakan RBAC untuk `mahasiswa1` vs `adminlab`, serta RP-Initiated Logout SSO:

#### A. Halaman Awal Sebelum Login
![Gambar 3a: Halaman Awal Laboratorium IAM dan RBAC Sebelum Login](./screenshots/bab9-03-rbac-mahasiswa1-1.png)  
*Gambar 3a: Tampilan awal `http://localhost:5000` saat belum terdapat sesi lokal.*

#### B. Kondisi Sebelum Perbaikan `app.py` (Temuan `"roles": []` pada ID Token Keycloak 26)
Pada percobaan pertama menggunakan `app.py` bawaan (yang hanya membaca `realm_access.roles` dari ID Token `token["userinfo"]`), login OIDC `mahasiswa1` berhasil mengautentikasi identitas, tetapi array `"roles"` terbaca kosong (`[]`) sehingga akses `/viewer` maupun `/admin` sama-sama ditolak `403 forbidden`:

![Gambar 3b: Sebelum Perbaikan — Login mahasiswa1 Menampilkan roles Kosong](./screenshots/bab9-03-rbac-mahasiswa1-1-1.png)  
*Gambar 3b (Sebelum Perbaikan): Autentikasi OIDC `mahasiswa1` berhasil, tetapi `"roles": []` karena Keycloak 26 secara default menempatkan `realm_access.roles` di Access Token, bukan ID Token.*

![Gambar 3c: Sebelum Perbaikan — Endpoint /viewer Ditolak 403](./screenshots/bab9-03-rbac-mahasiswa1-1-2.png)  
*Gambar 3c (Sebelum Perbaikan): Endpoint `/viewer` mengembalikan `403 {"error": "forbidden", "required_role": "viewer"}` akibat `roles` belum terbaca.*

![Gambar 3d: Uji Negatif Endpoint /admin Ditolak 403 untuk mahasiswa1](./screenshots/bab9-03-rbac-mahasiswa1-2.png)  
*Gambar 3d: Endpoint `/admin` menolak `mahasiswa1` dengan `403 {"error": "forbidden", "required_role": "admin"}` (IAM-09).*

#### C. RP-Initiated Logout SSO melalui Keycloak
![Gambar 3e: Konfirmasi RP-Initiated Logout SSO Keycloak](./screenshots/bab9-03-rbac-mahasiswa1-Logout-SSO.png)  
*Gambar 3e: Tampilan konfirmasi Logout SSO pada Keycloak (`LABORATORIUM DEVSECOPS`) saat mengakses `/logout-sso` untuk mengakhiri sesi SSO di Identity Provider, bukan sekadar cookie lokal Flask.*

#### D. Kondisi Sesudah Perbaikan `app.py` (`benar` — Verifikasi Signature Access Token via JWKS)
Setelah `app/app.py` diperbaiki agar memverifikasi signature Access Token menggunakan kunci publik JWKS Keycloak (`jose_jwt.decode(token["access_token"], jwks)`) lalu mengekstrak `realm_access.roles`, penegakan RBAC berjalan sesuai kebijakan:

![Gambar 3f: Sesudah Perbaikan (Benar) — mahasiswa1 Diterima pada /viewer](./screenshots/bab9-03-rbac-mahasiswa1-2-benar.png)  
*Gambar 3f (Sesudah Perbaikan): Akun `mahasiswa1` berhasil mengakses `/viewer` dengan respons `200 OK` (`{"message": "Role viewer diterima.", "result": "PASS", "user": "mahasiswa1"}`) (IAM-08 PASS).*

![Gambar 4: Sesudah Perbaikan (Benar) — adminlab Diterima pada Endpoint Terlindungi](./screenshots/bab9-04-rbac-adminlab-2.png)  
*Gambar 4 (Sesudah Perbaikan): Akun `adminlab` (memiliki role `viewer` dan `admin`) berhasil tervalidasi dan diterima pada endpoint terlindungi (`{"result": "PASS", "user": "adminlab"}`) (IAM-10 PASS).*

---

### 3.4. Pengujian Negative Test Otomatis (`negative-tests.sh` — Sebelum vs Sesudah)

Lima pengujian negatif dijalankan melalui `./scripts/negative-tests.sh` untuk membuktikan penolakan konsisten terhadap akses tanpa sesi, redirect URI penyerang, permintaan tanpa PKCE, dan Direct Access Grant:

```bash
./scripts/negative-tests.sh | tee reports/negative-tests.txt
```

* **Hasil (terdokumentasi Before vs After pada Gambar 5):**
  * **Run 1 (sebelum penyesuaian skrip):** 4 uji `PASS`, sementara uji tanpa PKCE mencatat `FAIL: permintaan tanpa PKCE menghasilkan HTTP 302` karena skrip awal hanya memeriksa kode status `400`.
  * **Run 2 (sesudah validasi header RFC 6749 §4.1.2.1):** Seluruh **5/5 pengujian `PASS`** dengan **`Jumlah kegagalan: 0`**:
    1. `PASS: viewer tanpa sesi menghasilkan HTTP 302`
    2. `PASS: admin tanpa sesi menghasilkan HTTP 302`
    3. `PASS: redirect URI tidak terdaftar ditolak dengan HTTP 400.`
    4. `PASS: permintaan tanpa PKCE ditolak (HTTP 302 error=invalid_request: Missing parameter code_challenge_method).`
    5. `PASS: Direct Access Grant dinonaktifkan dan permintaan ditolak.`

![Gambar 5: Perbandingan Sebelum dan Sesudah Perbaikan Negative Tests OIDC](./screenshots/bab9-05-negative-tests.png)  
*Gambar 5: Output `./scripts/negative-tests.sh` sebelum dan sesudah penyesuaian validasi RFC 6749 §4.1.2.1 hingga seluruh 5 kontrol `PASS` (`Jumlah kegagalan: 0`).*

---

### 3.5. Verifikasi Hardening Container Aplikasi dan Persistensi Realm PostgreSQL

Kontrol hardening container `devsecops-bab09-app-1` dan persistensi realm di PostgreSQL pasca-restart Keycloak diuji:

```bash
docker compose exec app id
docker inspect devsecops-bab09-app-1 --format 'ReadOnly={{.HostConfig.ReadonlyRootfs}} CapDrop={{json .HostConfig.CapDrop}} Pids={{.HostConfig.PidsLimit}} Memory={{.HostConfig.Memory}}'
docker compose exec app sh -c 'touch /should-fail' || true
docker compose exec app sh -c 'touch /tmp/allowed && test -f /tmp/allowed && echo "PASS: /tmp writable"'
docker compose exec db psql -U keycloak -d keycloak -c 'SELECT COUNT(*) AS realm_count FROM realm;'
docker compose restart keycloak
curl --fail --silent http://keycloak.localhost:8081/realms/devsecops-lab/.well-known/openid-configuration | grep -oE '"issuer":"[^"]+"'
```

* **Hasil:**
  * Identitas non-root: `uid=10001(appuser) gid=10001(appgroup)`.
  * Runtime hardening: `ReadOnly=true CapDrop=["ALL"] Pids=100 Memory=268435456` (256 MiB).
  * Uji rootfs: `touch /should-fail` ditolak (`Read-only file system`), sedangkan `/tmp/allowed` berhasil (`PASS: /tmp writable`).
  * Persistensi state: `realm_count = 2` (`master` + `devsecops-lab`) di PostgreSQL, dan pasca `docker compose restart keycloak` endpoint discovery tetap menyajikan `"issuer":"http://keycloak.localhost:8081/realms/devsecops-lab"` (**IAM-12 & IAM-13 PASS**).

![Gambar 6: Verifikasi Hardening Flask dan Persistensi Realm Pasca Restart](./screenshots/bab9-06-hardening-persistensi.png)  
*Gambar 6: Bukti non-root UID 10001, rootfs read-only, `CapDrop=["ALL"]`, `realm_count=2`, serta persistensi realm `devsecops-lab` pasca restart Keycloak.*

---

### 3.6. Pengumpulan Evidence & Audit Zero Secret Leak (`collect-evidence.sh`)

```bash
./scripts/collect-evidence.sh
find reports -maxdepth 1 -type f -printf '%f\n' | sort
```

* **Hasil:** `PASS: evidence tersimpan pada reports/` (13 artefak evidence lengkap tersimpan lokal, terproteksi `.gitignore`, dan lulus pemeriksaan otomatis nol kebocoran `FLASK_CLIENT_SECRET` — **IAM-11 PASS**).

![Gambar 7: Pengumpulan Evidence Teknis Bebas Kebocoran Secret](./screenshots/bab9-07-evidence.png)  
*Gambar 7: Output `./scripts/collect-evidence.sh` dan daftar berkas evidence pada direktori `reports/`.*

---

### 3.7. Cleanup Stack (`docker compose down --remove-orphans`)

```bash
docker compose down --remove-orphans
```

* **Hasil:** Seluruh container (`app`, `keycloak`, `db`) dan network `devsecops-bab09_iam-net` dihapus bersih sambil mempertahankan volume database `keycloak-db-data`.

![Gambar 8: Cleanup Stack Bab 9](./screenshots/bab9-08-cleanup.png)  
*Gambar 8: Penghentian bersih stack Bab 9 tanpa menghapus volume PostgreSQL.*

---

## 4. ANALISIS WAJIB

### 4.1. Masalah yang Muncul dan Proses Diagnosis

Selama praktikum Bab 9 ditemukan **empat permasalahan teknis nyata** yang seluruhnya berhasil didiagnosis dan dituntaskan:

1. **Network `internal: true` Memblokir Port Publish & Konflik Port `8080` dengan Bab 6:**
   * **Diagnosis:** Pada `compose.yaml` referensi awal, `iam-net` dideklarasikan `internal: true` dan Keycloak memakai port `8080`. Berdasarkan perilaku Docker Engine (`moby/moby #36174`), container yang hanya terhubung ke network `internal: true` tidak dipasangkan port publish ke host; selain itu, `ss -tlnp` menunjukkan `127.0.0.1:8080` masih dipakai layanan Bab 6.
   * **Tindakan Korektif:** Menghapus `internal: true` dari `iam-net` (tetap mengisolasi PostgreSQL tanpa `ports:` dan membatasi seluruh port publish ke `127.0.0.1`), serta menyetel `KC_HTTP_PORT=8081` dengan `KC_HOSTNAME=http://keycloak.localhost:8081` dan `OIDC_ISSUER=http://keycloak.localhost:8081/realms/devsecops-lab` sehingga browser dan container memakai issuer yang 100% konsisten tanpa bentrok port.

2. **Container Flask Crash Loop (`ModuleNotFoundError: No module named 'requests'`):**
   * **Gejala & Diagnosis:** Setelah `docker compose up -d`, `http://localhost:5000` menghasilkan `Connection refused`. Pemeriksaan `docker compose ps -a` dan `docker compose logs app` memperlihatkan container `devsecops-bab09-app-1` terus restart (`Restarting (3)`) karena `authlib.integrations.flask_client` mengimpor `requests.Session`, sedangkan `requests` belum dicantumkan pada `app/requirements.txt` bawaan.
   * **Tindakan Korektif:** Menambahkan `requests==2.34.2` ke `app/requirements.txt` lalu rebuild `app`, sehingga `/healthz` langsung mengembalikan `{"status":"UP"}` (Gambar 2).

3. **Array `"roles": []` Kosong Pasca Login OIDC pada Keycloak 26 (Before vs After):**
   * **Gejala & Diagnosis:** Pada Gambar 3b dan 3c, login `mahasiswa1` berhasil namun `"roles"` kosong sehingga `/viewer` ditolak `403`. Hal ini terjadi karena pada Keycloak 26, client scope `roles` secara default memetakan `realm_access.roles` ke **Access Token**, bukan ke **ID Token** (`token["userinfo"]` yang dibaca `app.py` awal).
   * **Tindakan Korektif:** Memperbarui `callback()` di `app/app.py` agar mengambil kunci publik JWKS dari Keycloak (`oauth.keycloak.fetch_jwk_set()`), memverifikasi signature dan klaim waktu Access Token (`jose_jwt.decode(token["access_token"], jwks)` + `.validate()`), lalu membaca `realm_access.roles`. Setelah rebuild, RBAC berjalan tepat (Gambar 3f & Gambar 4).

4. **Negative Test Tanpa PKCE Menghasilkan HTTP `302` (Bukan `400`):**
   * **Gejala & Diagnosis:** Pada run pertama `negative-tests.sh` (Gambar 5 bagian atas), pengujian tanpa PKCE gagal dengan `HTTP 302`. Inspeksi header dengan `curl -sI` membuktikan Keycloak **memang menolak permintaan tersebut** sesuai standar **OAuth 2.0 RFC 6749 §4.1.2.1** — karena `redirect_uri` terdaftar valid, Keycloak meredirect kembali dengan `Location: http://localhost:5000/callback?error=invalid_request&error_description=Missing+parameter%3A+code_challenge_method` tanpa menerbitkan *authorization code*.
   * **Tindakan Korektif:** Memperbarui `scripts/negative-tests.sh` agar memverifikasi header `Location` mengandung `error=invalid_request` dan `code_challenge`, menghasilkan **5/5 PASS (`Jumlah kegagalan: 0`)** (Gambar 5 bagian bawah).

### 4.2. Risiko Keamanan dan Operasional yang Relevan

1. **Mode `start-dev`, Plain HTTP, dan `SESSION_COOKIE_SECURE=False`:** Keycloak dijalankan dalam mode `start-dev` tanpa TLS pada loopback dan cookie sesi Flask belum memakai flag `Secure`. Jika diterapkan di luar loopback, cookie sesi dan kode otorisasi rentan intersepsi jaringan.
2. **Eksposur Port Manajemen `:9000` dan Kredensial via Environment Variable:** Port `:9000` (`/health/ready` dan `/metrics`) dipublikasikan ke loopback untuk pengujian lab; selain itu, `FLASK_CLIENT_SECRET`, password DB, dan password user masih masuk lewat `.env` dan environment container.
3. **Sesi Cookie Client-Side Flask & Pencabutan Token:** Cookie default Flask bersifat *signed client-side cookie* tanpa *server-side session store*, sehingga pencabutan sesi instan dari sisi server (*back-channel logout*) belum tersedia.
4. **Konsentrasi Risiko Single Point of Failure / Compromise pada IdP:** Karena seluruh aplikasi mengandalkan Keycloak sebagai *Identity Provider*, gangguan ketersediaan atau kompromi akun `kcadmin` akan berdampak pada seluruh layanan terintegrasi.

### 4.3. Rekomendasi Perbaikan untuk Lingkungan Production-Like

1. **Mode Produksi Keycloak (`start`) + Reverse Proxy TLS Penuh:** Jalankan Keycloak dengan perintah `start` (optimasi build-time), terminasi HTTPS menggunakan sertifikat CA resmi pada reverse proxy, aktifkan `SESSION_COOKIE_SECURE=True`, dan **jangan pernah memublikasikan port manajemen `9000`** ke jaringan publik.
2. **Secret Management & Pemisahan Kredensial:** Pindahkan seluruh kredensial (`POSTGRES_PASSWORD`, `FLASK_CLIENT_SECRET`, `FLASK_SESSION_SECRET`) ke HashiCorp Vault / KMS / Docker Secrets dengan rotasi berkala.
3. **Server-Side Session Store & Back-Channel Logout:** Simpan sesi Flask di Redis terenkripsi agar *back-channel logout* dari Keycloak dapat segera membatalkan sesi aktif pengguna di seluruh perangkat, serta wajibkan MFA/WebAuthn bagi akun berhak istimewa (`admin`, `kcadmin`).
4. **High Availability, Backup Teruji, & Audit Event Logging:** Jalankan minimal dua replika Keycloak di belakang load balancer dengan PostgreSQL HA + backup terenkripsi terjadwal, serta alirkan event login/error Keycloak (`LOGIN_ERROR`, `CODE_TO_TOKEN_ERROR`) ke centralized logging (seperti Bab 6).

---

## 5. JAWABAN EVALUASI DAN LATIHAN MANDIRI

### 1. Apa perbedaan autentikasi dan otorisasi?
* **Autentikasi (*Authentication / AuthN*):** Proses memverifikasi **"siapa Anda"** — membuktikan identitas pengguna (misalnya melalui username + password, MFA, atau SSO Keycloak) dan menerbitkan bukti identitas seperti ID Token.
* **Otorisasi (*Authorization / AuthZ*):** Proses menentukan **"apa yang boleh Anda lakukan"** setelah identitas terverifikasi — memeriksa kebijakan akses (seperti role `viewer` vs `admin` pada endpoint Flask). Pada praktikum ini, `mahasiswa1` **lulus autentikasi**, tetapi **ditolak otorisasi (`403 Forbidden`)** saat mengakses `/admin`.

### 2. Mengapa Authorization Code Flow lebih aman daripada meminta password langsung ke aplikasi?
Pada **Authorization Code Flow (+ PKCE `S256`)**, pengguna memasukkan kredensial **hanya di halaman Identity Provider (Keycloak)**, sehingga aplikasi klien (*relying party*) tidak pernah melihat atau menyentuh password pengguna. Pertukaran *authorization code* menjadi token terjadi di *back-channel* terautentikasi (dilindungi `client_secret` + `code_verifier` PKCE), mendukung MFA/SSO secara transparan, serta meminimalkan dampak jika satu aplikasi klien dikompromikan. Sebaliknya, meminta password langsung (*Resource Owner Password Grant / Direct Access Grant*) melanggar isolasi kredensial, memaksa setiap aplikasi menangani password mentah, dan tidak kompatibel dengan MFA modern — itulah sebabnya `directAccessGrantsEnabled` wajib dimatikan (`false`).

### 3. Apa yang harus dicek ketika memvalidasi JWT?
Sebuah JWT yang sekadar dapat didekode (Base64) **tidak boleh langsung dipercaya**. Validasi wajib mencakup:
1. **Signature & Algoritma:** Verifikasi tanda tangan digital menggunakan kunci publik resmi dari endpoint **JWKS** IdP dan pastikan algoritma sesuai whitelist (menolak `alg: none` dan serangan *algorithm confusion*).
2. **Issuer (`iss`):** Cocok persis dengan URL issuer IdP yang tepercaya (`http://keycloak.localhost:8081/realms/devsecops-lab`).
3. **Audience (`aud` / `azp`):** Token benar-benar ditujukan untuk aplikasi ini (`flask-app`), bukan token curian dari aplikasi lain.
4. **Waktu Berlaku (`exp`, `nbf`, `iat`):** Token belum kedaluwarsa dan sudah aktif.
5. **Anti-CSRF & Anti-Replay (`state` dan `nonce`):** Cocok dengan sesi browser pada alur OIDC, serta validasi klaim otorisasi (`realm_access.roles` / `scope`).

### 4. Bagaimana SSO mengurangi beban user tetapi juga menambah risiko konsentrasi identitas?
* **Manfaat SSO:** Pengguna cukup mengingat satu kredensial kuat untuk mengakses banyak aplikasi, mengurangi kelelahan password (*password fatigue*), mencegah penggunaan password lemah berulang di banyak layanan, serta memusatkan penegakan kebijakan keamanan (MFA, brute-force lock, audit terpusat, offboarding satu klik).
* **Risiko Konsentrasi Identitas:** Identity Provider menjadi target bernilai sangat tinggi (*keys to the kingdom*) dan *single point of failure*. Jika satu akun SSO (terlebih akun admin) dikompromikan atau server IdP mengalami downtime, penyerang atau gangguan tersebut langsung berdampak pada seluruh aplikasi yang bergantung padanya. Karena itu, IdP wajib dilindungi dengan MFA, isolasi jaringan, HA, pemisahan akun admin server vs aplikasi, dan pemantauan audit ketat.

### 5. Apa strategi logout yang benar pada aplikasi berbasis token?
Logout harus menangani **tiga lapisan sesi** secara tepat:
1. **Hapus Sesi Lokal Aplikasi:** Bersihkan cookie/sesi server lokal (`session.clear()`) — namun ini saja belum mengakhiri sesi di IdP.
2. **RP-Initiated Logout (Logout SSO) & Back-Channel Logout:** Arahkan pengguna ke *end-session endpoint* IdP (seperti `/logout-sso` pada Gambar 3e) agar sesi SSO di Keycloak ikut diakhiri, dan gunakan *back-channel logout* untuk mencabut sesi di aplikasi lain yang terhubung.
3. **Masa Berlaku Access Token Singkat & Pencabutan Refresh Token:** Karena access token JWT bersifat *stateless*, jaga umurnya tetap singkat (misal `accessTokenLifespan: 300` detik), cabut (*revoke*) refresh token saat logout, dan gunakan *token introspection* atau *revocation list* untuk operasi berisiko tinggi yang membutuhkan pembatalan seketika.

---

## 6. KESIMPULAN

Praktikum Bab 9 berhasil mengimplementasikan layanan **IAM, OIDC Authorization Code Flow + PKCE `S256`, dan RBAC** berbasis **Keycloak 26.7.2**, **PostgreSQL 17.11**, dan **Flask + Authlib** secara deklaratif. Seluruh kontrol utama — mulai dari isolasi port database (`IAM-01`), pembatasan loopback (`IAM-02`), validasi statis realm (`IAM-03`), penolakan redirect URI ilegal & permintaan tanpa PKCE & Direct Access Grant (`5/5 PASS`), penegakan RBAC `viewer`/`admin` pasca perbaikan verifikasi JWKS Access Token (`Before` vs `After`), RP-Initiated Logout SSO, hardening container aplikasi (`UID 10001`, `read_only`, `cap_drop: ALL`), persistensi realm pasca restart, hingga audit *zero secret leak* pada evidence — terbukti lulus (PASS).
