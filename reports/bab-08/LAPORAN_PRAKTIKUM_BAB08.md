# LAPORAN PRAKTIKUM DEVSECOPS
## BAB 8: DOCKER SECURITY — HARDENING, SECRETS, TRIVY, DAN PRIVATE REGISTRY

**Topik:** Container Hardening (Non-Root UID `10001`, Read-Only Rootfs, `cap_drop: ALL`, `no-new-privileges`, Seccomp, Resource Limits), File-Based Secrets (`/run/secrets`), Trivy Vulnerability/Config/Secret Scanning & SBOM CycloneDX, Security Gate, dan Private Registry TLS + `htpasswd` Bcrypt

## 1. TUJUAN PRAKTIKUM

1. Membangun image aplikasi Flask multi-stage (`pens-web:1.0`) yang berjalan sebagai user non-root numerik (`10001:10001`) dengan kontrol hardening runtime menyeluruh (*read-only rootfs*, `tmpfs` `/tmp` berflag `noexec,nosuid`, `cap_drop: ALL`, `no-new-privileges`, seccomp filter, serta batas CPU, RAM, swap, dan PID).
2. Menerapkan injeksi secret berbasis file (`/run/secrets/app_secret`) tanpa membocorkan nilai secret ke environment variable, `docker history`, maupun filesystem image.
3. Menjalankan pemindaian keamanan menyeluruh menggunakan **Trivy (`0.74.0`)** berbasis arsip `.tar` (tanpa mount `/var/run/docker.sock`) untuk menghasilkan laporan kerentanan JSON, SBOM **CycloneDX**, audit Dockerfile, secret scan, dan *security gate* otomatis untuk CVE `HIGH`/`CRITICAL` yang memiliki perbaikan.
4. Mengoperasikan **Private Registry (`registry:3.1.1`)** berproteksi **TLS (`RSA 3072-bit`)** dan autentikasi **`htpasswd` bcrypt**, memverifikasi penolakan akses anonim (`HTTP 401`) serta validasi sertifikat klien, dan mempromosikan image hanya setelah *security gate* berstatus `PASS`.

---

## 2. ARSITEKTUR & TOPOLOGI SISTEM

Pipeline keamanan Bab 8 memisahkan tahap build, pemindaian (*security gate*), distribusi ke Private Registry ber-TLS, dan eksekusi runtime terisolasi pada dua network terpisah (`app-net` dan `registry-net`):

```mermaid
flowchart TD
    SRC["Source + Multi-Stage Dockerfile"] -->|"docker compose build"| IMG["pens-web:1.0 (UID 10001)"]
    IMG -->|"docker image save (.tar)"| TRIVY["Trivy 0.74.0 (tanpa docker.sock)"]
    TRIVY -->|"SBOM + JSON + Config + Secret"| GATE{"Security Gate (HIGH/CRITICAL fixed = 0)"}
    GATE -->|"BLOCKED"| FIX["Triage & Remediasi Dockerfile"]
    FIX --> SRC
    GATE -->|"PASS + SHA256SUMS + Image ID"| REG["Private Registry 3.1.1 (127.0.0.1:5000, TLS + bcrypt)"]

    IMG -->|"Compose Hardening"| APP["app Container (127.0.0.1:8088, read_only, cap_drop ALL)"]
    SEC["Host ./secrets/app_secret.txt (dir 700, file 444)"] -->|"/run/secrets/app_secret"| APP
```

### 2.1. Tabel Komponen Layanan

| Service | Image / Build | Eksposur Jaringan | Kontrol Hardening Utama |
|---|---|---|---|
| `app` | Build `app/Dockerfile` (`python:3.11.18-slim` multi-stage → `pens-web:1.0`) | `127.0.0.1:8088->8080/tcp`, `app-net` | `user: 10001:10001`, `init: true`, `read_only: true`, `tmpfs /tmp (noexec,nosuid,64m)`, `cap_drop: ALL`, `no-new-privileges`, `pids_limit: 100`, `cpus: 0.50`, `mem/memswap: 256m`, secret `/run/secrets/app_secret` |
| `registry` | `registry:3.1.1` | `127.0.0.1:5000->5000/tcp`, `registry-net` | TLS `RSA 3072-bit`, auth `htpasswd` bcrypt, `REGISTRY_STORAGE_DELETE_ENABLED=false`, `read_only: true`, `cap_drop: ALL`, `no-new-privileges`, mount per-file `:ro` |
| `trivy` | `aquasec/trivy:0.74.0` (`profiles: [tools]`) | Ephemeral (`--no-deps`) | Tanpa mount `/var/run/docker.sock`, workspace `:ro`, `read_only: true`, `tmpfs /tmp (noexec,nosuid,512m)`, `no-new-privileges` |

---

## 3. HASIL PENGUJIAN DAN BUKTI EKSEKUSI

### 3.1. Pembuatan Aset Registry TLS & Bcrypt, Validasi Permission, dan Konfigurasi Engine

Secret aplikasi dibuat secara acak (`openssl rand -hex 32`), kemudian sertifikat TLS `RSA 3072-bit` dan akun registry bcrypt dibuat menggunakan `./scripts/generate-registry-assets.sh`:

```bash
./scripts/generate-registry-assets.sh
stat -c '%a %n' secrets secrets/app_secret.txt registry registry/certs registry/auth registry/certs/domain.crt registry/certs/domain.key registry/auth/htpasswd
openssl x509 -in registry/certs/domain.crt -noout -subject -issuer -dates -ext subjectAltName
docker info --format '{{json .RegistryConfig.InsecureRegistryCIDRs}}'
```

* **Hasil:**
  * `[PASS] Sertifikat dan htpasswd berhasil dibuat.` (berlaku 365 hari: `Dec 3 2026` – `Dec 3 2027`, `CN=localhost, O=DevSecOps Lab`, SAN `DNS:localhost, IP Address:127.0.0.1`).
  * Permission sesuai rancangan keamanan: direktori `secrets`, `registry`, `registry/certs`, `registry/auth` bermode `700`; `domain.crt` bermode `644`; `app_secret.txt`, `domain.key`, dan `htpasswd` bermode `444` (terbaca proses non-root/tanpa `DAC_OVERRIDE`, terlindungi dari akun host lain oleh direktori `700`).
  * `InsecureRegistryCIDRs` menampilkan `["::1/128","127.0.0.0/8"]`, mengonfirmasi bahwa validasi TLS registry pada `localhost` harus dibuktikan melalui uji klien `curl` dengan/tanpa CA lab, bukan hanya melalui `docker push`.

![Gambar 1: Pembuatan Sertifikat TLS, Akun Bcrypt, dan Validasi Permission](./screenshots/bab8-01-assets-tls.png)  
*Gambar 1: Verifikasi pembuatan sertifikat TLS + `htpasswd` bcrypt, mode izin `700`/`644`/`444`, SAN sertifikat, dan `InsecureRegistryCIDRs` Docker Engine.*

---

### 3.2. Build Multi-Stage dan Startup Runtime yang Diperkeras

Image `pens-web:1.0` dibangun dengan multi-stage Dockerfile, lalu service `app` dan `registry` dijalankan pada dua network terpisah:

```bash
docker compose build --pull app
docker compose up -d app registry
docker compose ps
```

* **Hasil:** Network `bab-8_app-net` dan `bab-8_registry-net` serta volume `bab-8_registry-data` terbentuk; container `bab-8-app-1` (`127.0.0.1:8088->8080/tcp`) dan `bab-8-registry-1` (`127.0.0.1:5000->5000/tcp`) berjalan aktif. *(Pada detik pertama tepat saat `curl` dijalankan sebelum worker Gunicorn selesai inisialisasi, status masih `health: starting`; kesiapan penuh `/health` diverifikasi oleh polling di `verify-hardening.sh` pada langkah berikutnya.)*

![Gambar 2: Build Image Multi-Stage dan Startup Stack Bab 8](./screenshots/bab8-02-build-up-app.png)  
*Gambar 2: Proses build multi-stage `pens-web:1.0`, pull `registry:3.1.1`, dan output `docker compose ps`.*

---

### 3.3. Pengujian Negative Test Hardening (`verify-hardening.sh`)

Seluruh 13 kontrol keamanan runtime, secret, dan registry diuji secara otomatis:

```bash
./scripts/verify-hardening.sh
```

* **Hasil — 13/13 Kontrol `[PASS]`:**
  1. Proses aplikasi berjalan sebagai **UID `10001`** (non-root).
  2. Penulisan ke `/app/app.py` (file milik UID `10001`) ditolak karena **rootfs `read-only`**.
  3. **`tmpfs /tmp`** dapat digunakan untuk file sementara aplikasi.
  4. Seluruh **Linux capability efektif (`CapEff`)** telah dihapus (`0000000000000000`).
  5. **`NoNewPrivs`** aktif (`1`).
  6. Profil **seccomp** aktif dalam mode filter (`2`).
  7. Secret `/run/secrets/app_secret` dapat dibaca UID `10001`.
  8. Secret **tidak diekspos** sebagai environment variable `APP_SECRET`.
  9. **Docker socket (`/var/run/docker.sock`)** tidak tersedia di container aplikasi.
  10. Limit **memory (`256m`), swap (`= memory`), CPU (`0.50`), PID (`100`), dan read-only rootfs** aktif di `HostConfig`.
  11. Endpoint **`/health`** merespons sukses (membuktikan `secret_ready()` membaca isi secret ≥ 32 byte).
  12. Registry menolak akses anonim dengan **`HTTP 401`**.
  13. Klien `curl` tanpa CA lab menolak sertifikat self-signed registry (**exit code `60`**).

![Gambar 3: Verifikasi 13 Kontrol Hardening PASS](./screenshots/bab8-03-verify-hardening.png)  
*Gambar 3: Seluruh 13 negative test pada `./scripts/verify-hardening.sh` lulus (`[PASS] Total kontrol terverifikasi: 13`).*

---

### 3.4. Pemindaian Trivy, SBOM CycloneDX, Security Gate, dan Checksum (`scan-image.sh`)

Setelah melalui siklus remediasi CVE pada `app/Dockerfile` (dijelaskan rinci pada Bagian 4.1), image dibangun ulang dan dipindai kembali menggunakan `./scripts/scan-image.sh`:

```bash
docker compose build app
docker compose up -d app
./scripts/scan-image.sh
cat reports/gate-status.txt
cat reports/trivy-version.txt
cat reports/scanned-image-id.txt
sha256sum --check reports/SHA256SUMS
```

* **Hasil:**
  * **`[PASS] Security gate lulus.`** dan **`[PASS] Laporan, SBOM, dan checksum berhasil dibuat.`**
  * Status gate: **`PASS`**
  * Versi scanner: **Trivy `0.74.0`** (Vulnerability DB Version 2, Check Bundle `sha256:b591e9190cff...`)
  * Identitas image terpindai (`scanned-image-id.txt`): `sha256:b6056abc3e57a2d88cbb28443591649d1ac3e814bb6ce417468dace9f9b1a120`
  * Seluruh 7 berkas laporan & SBOM (`scanned-image-id.txt`, `trivy-version.txt`, `trivy-image.json`, `pens-web-1.0.cdx.json`, `trivy-config.txt`, `trivy-secret.txt`, `trivy-gate.txt`) terverifikasi **`OK`** oleh `sha256sum --check`.

![Gambar 4a: Rebuild Pasca-Remediasi CVE dan Awal Scan Trivy](./screenshots/bab8-04-trivy-scan-gate-1.png)  
*Gambar 4a: Rebuild image `pens-web:1.0` setelah patch OS dan pembersihan paket build-time, dilanjutkan pemindaian Trivy.*

![Gambar 4b: Security Gate PASS, Versi Trivy, Image ID, dan Checksum SHA256SUMS](./screenshots/bab8-04-trivy-scan-gate-2.png)  
*Gambar 4b: Output `PASS` security gate, metadata Trivy `0.74.0`, image ID `sha256:b6056abc...`, serta validasi `SHA256SUMS` seluruhnya `OK`.*

---

### 3.5. Pengujian Private Registry TLS + Auth (`HTTP 401` & `push-registry.sh`)

Endpoint registry diuji tanpa autentikasi terlebih dahulu, lalu image dipromosikan melalui `./scripts/push-registry.sh` (hanya diizinkan setelah `gate-status.txt == PASS` dan image ID identik):

```bash
curl --silent --output /dev/null --write-out 'HTTP %{http_code}\n' --cacert registry/certs/domain.crt https://localhost:5000/v2/
./scripts/push-registry.sh
```

* **Hasil:**
  * Request anonim ke `https://localhost:5000/v2/` ditolak dengan **`HTTP 401`**.
  * Login berhasil, seluruh 9 layer `localhost:5000/pens-web:1.0` berhasil di-push dengan digest **`sha256:b6056abc3e57a2d88cbb28443591649d1ac3e814bb6ce417468dace9f9b1a120`** (identik dengan `scanned-image-id.txt`).
  * Tag lokal dihapus lalu `docker pull` kembali berhasil memverifikasi identitas image.
  * Katalog: `{"repositories":["pens-web"]}` | Tag: `{"name":"pens-web","tags":["1.0"]}`.
  * `[PASS] Push, pull, identitas image, katalog, tag, dan digest telah diverifikasi.` (dan `trap` otomatis melakukan `docker logout` saat skrip selesai).

![Gambar 5: Penolakan Anonim HTTP 401 dan Push-Pull Private Registry TLS](./screenshots/bab8-05-push-registry.png)  
*Gambar 5: Bukti `HTTP 401` untuk klien anonim, push/pull terautentikasi ke `localhost:5000`, katalog, tag, dan verifikasi digest identik.*

---

### 3.6. Audit Zero Secret di History dan Filesystem Image

Nilai secret aktif dikirim via stdin untuk memastikan tidak pernah tertanam pada layer history maupun filesystem image `pens-web:1.0`:

* **Hasil:**
  * `[PASS] Nilai secret tidak ditemukan pada history image.`
  * `[PASS] Nilai secret tidak ditemukan pada filesystem image.`

![Gambar 6: Bukti Nilai Secret Tidak Tertanam pada Image](./screenshots/bab8-06-no-secret-in-image.png)  
*Gambar 6: Verifikasi bahwa nilai secret aktif tidak ditemukan pada `docker history --no-trunc` maupun direktori `/app`, `/opt`, `/etc`, dan `/usr/local` dalam image.*

---

### 3.7. Cleanup Stack (`docker compose --profile tools down`)

Stack dihentikan dengan tetap mempertahankan volume `bab-8_registry-data` dan `bab-8_trivy-cache`:

```bash
docker compose --profile tools down --remove-orphans
```

* **Hasil:** Container `bab-8-registry-1`, `bab-8-app-1`, serta seluruh network (`bab-8_app-net`, `bab-8_default`, `bab-8_registry-net`) dihapus bersih.

![Gambar 7: Cleanup Stack Bab 8](./screenshots/bab8-07-cleanup.png)  
*Gambar 7: Penghentian bersih stack Bab 8 melalui `docker compose --profile tools down --remove-orphans`.*

---

## 4. ANALISIS WAJIB

### 4.1. Masalah yang Muncul dan Proses Diagnosis

Selama praktikum Bab 8, muncul **tiga masalah nyata** yang seluruhnya berhasil didiagnosis dan diperbaiki secara sistematis:

1. **Kegagalan Unduh Trivy Vulnerability DB (`no space left on device` pada `/tmp`):**
   * **Gejala:** Pada eksekusi pertama `./scripts/scan-image.sh`, proses unduh `mirror.gcr.io/aquasec/trivy-db:2` (berukuran `141,61 MiB`) berhenti tepat pada `64,02 MiB` dengan galat `write /tmp/trivy-.../db.tar.gz: no space left on device`.
   * **Diagnosis:** Pemeriksaan pada `compose.yaml` menunjukkan service `trivy` memakai `read_only: true` dengan `tmpfs: /tmp:rw,noexec,nosuid,size=64m`. Batas 64 MiB tidak mencukupi ukuran arsip database CVE Trivy terbaru.
   * **Tindakan Korektif:** Memperbesar alokasi `tmpfs` pada service `trivy` menjadi `size=512m` sambil tetap mempertahankan `read_only: true`, `noexec`, dan `nosuid`. Database CVE kemudian berhasil diunduh 100%.

2. **Security Gate Berstatus `BLOCKED` oleh 3 CVE HIGH Nyata (OS & Python Build Tools):**
   * **Gejala:** Setelah database CVE terunduh, `./scripts/scan-image.sh` berhenti dengan status **`[BLOCKED] Temuan HIGH/CRITICAL yang dapat diperbaiki terdeteksi.`**
   * **Diagnosis:** Pembacaan `reports/trivy-gate.txt` mengungkap 5 temuan `HIGH` yang sudah memiliki versi perbaikan (*fixed*):
     * **Debian 13.8 (`libzstd1`):** **`CVE-2026-124851`** (`1.5.7+dfsg-1` → fixed `1.5.7+dfsg-1+deb13u1`, *Zstandard Information Disclosure via Uninitialized Buffer*).
     * **Python vendored dalam `setuptools-79.0.1`** (baik di `/opt/venv` maupun `/usr/local/lib/python3.11/site-packages`): **`CVE-2026-23949`** pada `jaraco.context 5.3.0` (fixed `6.1.0`, *path traversal*) dan **`CVE-2026-24049`** pada `wheel 0.45.1` (fixed `0.46.2`, *privilege escalation/ACE*).
   * **Tindakan Korektif (Remediasi Nyata di `app/Dockerfile`):**
     * Menambahkan `apt-get update && apt-get upgrade -y --no-install-recommends && rm -rf /var/lib/apt/lists/*` pada stage runtime untuk menambal `libzstd1`.
     * Menghapus perkakas *build-time* yang tidak dibutuhkan saat runtime (`pip`, `setuptools`, `wheel`, `pkg_resources`) dari `/opt/venv` dan `/usr/local/lib/python*/site-packages`. Selain menghilangkan seluruh 4 temuan Python HIGH, langkah ini memperkecil *attack surface* image sesuai standar NIST SP 800-190.
     * Setelah rebuild dan pemindaian ulang, security gate lulus (**`PASS`**, Gambar 4b).

3. **Startup Race `Connection reset by peer` saat `curl` Detik Pertama:**
   * **Gejala:** Pada Gambar 2, `curl http://127.0.0.1:8088/` yang dijalankan kurang dari 1 detik setelah `docker compose up -d` menghasilkan `Connection reset by peer` sementara status `bab-8-app-1` masih `(health: starting)`.
   * **Diagnosis & Tindakan Korektif:** Worker Gunicorn memerlukan beberapa detik untuk binding socket; mekanisme retry polling pada `verify-hardening.sh` (Gambar 3) mengonfirmasi `/health` merespons HTTP 200 setelah container siap.

### 4.2. Risiko Keamanan dan Operasional yang Relevan

1. **Docker Engine Mengabaikan Validasi Sertifikat untuk `localhost` (`127.0.0.0/8`):** Seperti dibuktikan pada Gambar 1, `InsecureRegistryCIDRs` default mencakup `127.0.0.0/8` dan `::1/128`. Artinya, `docker push localhost:5000/...` tetap berjalan tanpa memverifikasi sertifikat CA; bukti validasi TLS wajib diuji menggunakan klien yang memverifikasi CA (atau registry berdomain DNS nyata).
2. **Peringatan Penyimpanan Kredensial `docker login`:** Terlihat pada Gambar 5, tanpa *credential helper*, `docker login` sempat menulis kredensial ke `~/.docker/config.json` (dimitigasi pada skrip dengan `trap 'docker logout ...' EXIT`).
3. **Risiko Supply Chain pada Scanner & Base Image:** Scanner keamanan seperti Trivy sendiri merupakan komponen rantai pasok (seperti insiden kompromi image `aquasec/trivy` `0.69.4–0.69.6` pada Maret 2026). Menjalankan scanner dengan versi dipin (`0.74.0`) dan **tanpa mount `/var/run/docker.sock`** mencegah kompromi scanner bereskalasi menjadi pengambilalihan host Docker.
4. **Sertifikat Self-Signed, Secret Bind Mount Mode `0444`, dan Egress Belum Dibatasi:** File `app_secret.txt`, `domain.key`, dan `htpasswd` bermode `0444` (dilindungi direktori host `0700`), hanya cocok untuk laptop lab satu pengguna; selain itu, network non-internal masih mengizinkan trafik egress keluar.

### 4.3. Rekomendasi Perbaikan untuk Lingkungan Production-Like

1. **Secret Manager & Orchestrator Secrets:** Ganti secret file host dengan HashiCorp Vault, Kubernetes External Secrets, atau Cloud KMS dengan rotasi otomatis serta enkripsi *at-rest*.
2. **Registry Berdomain DNS Nyata + CA Tepercaya + RBAC Granular:** Gunakan registry enterprise (seperti Harbor / Quay / Artifact Registry) dengan sertifikat CA resmi, autentikasi OIDC/RBAC per-proyek, *vulnerability policy gate* bawaan di sisi registry, dan *credential helper* (`pass`/`secretservice`) pada mesin CI/CD.
3. **Image Signing, Provenance, & Pinning Digest:** Tandatangani setiap image yang lulus gate menggunakan **Cosign (Sigstore)**, lampirkan SBOM CycloneDX sebagai *attestation*, dan deploy menggunakan *immutable digest* (`@sha256:...`), bukan tag mutable.
4. **Egress Filtering & Continuous Re-Scanning:** Terapkan kebijakan firewall/NetworkPolicy pembatasan egress, serta jadwalkan pemindaian ulang berkala terhadap image di registry karena CVE baru dapat ditemukan setelah image dipromosikan.

---

## 5. JAWABAN EVALUASI DAN LATIHAN MANDIRI

### 1. Mengapa root di container tetap berbahaya meskipun bukan selalu root host?
Meskipun container berjalan di dalam namespace terisolasi dan bukan selalu memiliki seluruh kapabilitas kernel host, proses dengan **UID `0` (`root`) di dalam container** tetap dipetakan secara default ke **UID `0` pada kernel host** (kecuali *user namespaces* diaktifkan). Dampaknya:
* Jika terjadi *container escape* melalui kerentanan kernel atau runtime, penyerang langsung memperoleh hak `root` penuh di host.
* Jika terdapat bind mount dari host, proses `root` container dapat membaca atau mengubah file milik `root` host yang ter-mount.
* Di dalam container sendiri, `root` dapat memodifikasi biner, memasang backdoor/tool penyerangan, atau menyalahgunakan capability yang masih tersisa. Karena itu, menjalankan aplikasi sebagai user non-root (`10001:10001`) dikombinasikan dengan `cap_drop: ALL` dan `no-new-privileges:true` merupakan prinsip *defense-in-depth* wajib.

### 2. Apa kelemahan menyimpan secret pada environment variable?
* **Terekspos pada Inspeksi & Metadata:** Nilai environment variable dapat dibaca secara plaintext melalui `docker inspect`, `docker compose config`, maupun `/proc/<pid>/environ`.
* **Rawan Bocor ke Log dan Crash Dump:** Banyak framework aplikasi, *debug page*, dan agen APM mencetak seluruh environment variable saat terjadi *unhandled exception* atau *crash report*.
* **Diwariskan ke Seluruh Child Process:** Setiap sub-proses yang dijalankan container otomatis mewarisi environment variable induknya, memperluas jangkauan paparan secret.

### 3. Bagaimana menentukan apakah CVE harus segera diperbaiki atau dapat ditoleransi sementara?
Keputusan triage CVE tidak boleh hanya melihat skor CVSS mentah, melainkan mempertimbangkan **konteks risiko aktual**:
* **Harus segera diperbaiki (*block/remediate*):** CVE ber-severity `HIGH`/`CRITICAL` yang **sudah memiliki versi perbaikan (*fixed*)**, berada pada komponen yang benar-benar tereksekusi (*reachable*), terekspos jaringan (*network-accessible*), atau diketahui aktif dieksploitasi (*KEV / Exploit Available*) — seperti `libzstd1`, `jaraco.context`, dan `wheel` yang langsung diremediasi pada praktikum ini.
* **Dapat ditoleransi sementara (*documented exception*):** CVE yang belum memiliki patch (*unfixed*) atau berada pada jalur kode yang tidak terjangkau, **dengan syarat** diterapkan kontrol mitigasi kompensasi (misal isolasi network, `read_only`, non-root, WAF), serta dicatat dalam dokumen *exception* resmi berisi owner, justifikasi teknis, persetujuan, dan tanggal kedaluwarsa (*expiry date*) untuk ditinjau ulang.

### 4. Apa perbedaan registry private biasa dan registry dengan policy scanning gate?
* **Private Registry Biasa:** Hanya menyediakan ruang penyimpanan terisolasi dan kontrol akses dasar (login username/password untuk push/pull). Siapa pun yang memiliki kredensial tetap bisa mem-push atau men-deploy image yang rentan CVE kritis, mengandung secret, atau tanpa SBOM.
* **Registry dengan Policy Scanning Gate:** Menegakkan kebijakan keamanan otomatis sebelum image boleh dipromosikan atau di-pull ke lingkungan produksi — mencakup pemindaian kerentanan (memblokir `HIGH`/`CRITICAL` yang dapat diperbaiki), pemeriksaan identitas/digest image yang konsisten dengan hasil scan (`scanned-image-id.txt`), audit secret/misconfig, hingga verifikasi tanda tangan digital (*image signing*).

### 5. Mengapa Docker socket setara dengan akses administratif ke Docker host?
File `/var/run/docker.sock` adalah API Unix socket milik **Docker daemon (`dockerd`) yang berjalan sebagai `root` pada host**. Siapa pun (atau container mana pun) yang dapat mengakses socket tersebut dapat membuat container baru dengan opsi `--privileged --pid=host --net=host -v /:/host`, lalu langsung membaca, mengubah, atau mengambil alih seluruh filesystem dan proses sistem operasi host dengan hak akses `root` penuh. Karena alasan inilah pada Bab 8 pemindaian Trivy dilakukan terhadap arsip `.tar` (`docker image save`), **bukan** dengan me-mount `/var/run/docker.sock` ke dalam container scanner.

---

## 6. KESIMPULAN

Praktikum Bab 8 berhasil menerapkan prinsip **Docker Security (*defense-in-depth*)** secara end-to-end: membangun image multi-stage non-root (`10001:10001`), memverifikasi seluruh **13/13 kontrol hardening runtime & registry** (`read_only`, `tmpfs`, `cap_drop: ALL`, `NoNewPrivs`, `Seccomp`, resource limits, secret `/run/secrets`, tanpa Docker socket, `HTTP 401` anonim, dan penolakan TLS tanpa CA), menuntaskan remediasi nyata terhadap 3 CVE `HIGH` hingga **Trivy Security Gate `PASS`** disertai SBOM CycloneDX dan `SHA256SUMS`, mempromosikan image terverifikasi (`sha256:b6056abc...`) ke **Private Registry TLS + bcrypt**, serta membuktikan tidak ada kebocoran secret di history maupun filesystem image.
