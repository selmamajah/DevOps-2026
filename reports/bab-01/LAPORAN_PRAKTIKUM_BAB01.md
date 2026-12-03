# LAPORAN PRAKTIKUM DEVSECOPS
## BAB 1: FONDASI TEORETIS DAN KERANGKA KERJA DEVSECOPS

**Topik:** Penetapan Baseline Laboratorium DevSecOps, Inventarisasi Versi Perangkat (`Docker Engine`, `Compose v2`, `Git`, `OpenSSL`, `cURL`), Pemeriksaan `SecurityOptions` Host, Pemetaan NIST SSDF, dan Penyusunan *Threat Statement*

## 1. TUJUAN PRAKTIKUM

1. Menetapkan *baseline* lingkungan laboratorium DevSecOps secara terstruktur (direktori kerja, versi sistem operasi, versi perangkat pendukung, Docker Engine, Docker Compose v2, dan opsi keamanan kernel/host) agar seluruh eksperimen bab berikutnya dapat direproduksi (*reproducible*).
2. Membedakan orientasi DevOps dan DevSecOps serta memahami integrasi prinsip *shift-left*, *shift-right*, *shared responsibility*, *security gate*, dan kerangka kerja **NIST SSDF** (`PO`, `PS`, `PW`, `RV`).
3. Melatih interpretasi kritis terhadap keluaran verifikasi teknis — membedakan antara kapabilitas keamanan yang tersedia pada host (`SecurityOptions`) dengan bukti hardening aktual pada runtime container.
4. Menyusun *Threat Statement* awal yang mengidentifikasi aset, aktor ancaman, jalur serangan, dan dampak pada lingkungan laboratorium.

---

## 2. RINGKASAN KERANGKA KERJA DEVSECOPS

DevSecOps adalah sistem sosio-teknis yang menyatukan budaya, tata kelola, otomasi, dan kontrol keamanan ke seluruh siklus hidup perangkat lunak — bukan sekadar menempelkan *security scanner* ke pipeline CI/CD.

```mermaid
flowchart LR
    SL["Shift-Left (Desain, Threat Model, Linting, Secret Scan, SAST, SCA/SBOM)"] --> GATE{"Security Gate & Policy-as-Code"}
    GATE -->|"PASS + Evidence"| SR["Shift-Right (Hardening, DAST, Monitoring, Runtime Detection, Incident Learning)"]
    SR -.->|"Feedback Berkelanjutan"| SL
```

| Kelompok NIST SSDF | Makna Ringkas | Implementasi Praktikum |
|---|---|---|
| **PO** (*Prepare the Organization*) | Peran, baseline, kebijakan gate, threat model, dan metrik | Penetapan baseline host & *Threat Statement* (Bab 1) |
| **PS** (*Protect the Software*) | Proteksi source, secret, build environment, registry, signature | Secrets, `.gitignore`, Private Registry TLS, IAM (Bab 8–9) |
| **PW** (*Produce Well-Secured Software*) | Hardening, reverse proxy TLS, scanning, SBOM, policy-as-code | Multi-container Compose, TLS, Trivy gate & SBOM (Bab 3–8) |
| **RV** (*Respond to Vulnerabilities*) | Triage, remediasi CVE, monitoring, centralized logging, recovery | Centralized logging, Prometheus/Grafana alerting, backup/restore (Bab 5–7) |

---

## 3. ALAT DAN BASELINE LINGKUNGAN AKTUAL

Seluruh versi perangkat dan konfigurasi host direkam langsung dari lingkungan Linux non-root laboratorium:

| Komponen | Hasil Identifikasi Aktual |
|---|---|
| Operating System | `Ubuntu 26.04.1 LTS` |
| Kernel & Arsitektur | `Linux 7.0.0-42-generic` (`x86_64`) |
| Pengguna Eksekusi | `selma-humayra` (non-root) |
| Direktori Baseline | `bab-1/{app,policy,reports,sbom,keys}` |
| Git | `2.53.0` |
| OpenSSL | `3.5.5` (`27 Jan 2026`) |
| cURL | `8.18.0` (`libcurl/8.18.0`, `OpenSSL/3.5.5`, `zstd/1.5.7`, `nghttp2/1.68.0`) |
| Docker Engine (Client & Server) | `29.1.3` (`API 1.52`, `Go 1.24.13`, `linux/amd64`) |
| Runtime Pendukung | `containerd 2.2.2`, `runc 1.4.0-0ubuntu1`, `docker-init 0.19.0` |
| Docker Compose | `v2.29.2` (plugin v2) |
| Host `SecurityOptions` | `["name=apparmor","name=seccomp,profile=builtin","name=cgroupns"]` |

---

## 4. HASIL VERIFIKASI DAN BUKTI EKSEKUSI

### 4.1. Struktur Direktori Baseline, Permission, dan Perangkat Pendukung

```bash
find . -maxdepth 1 -mindepth 1 -type d -printf '%f\n' | sort
stat -c '%a %A %n' reports sbom keys
grep '^PRETTY_NAME=' /etc/os-release && uname -r -m && whoami
git --version
openssl version
curl --version | head -n 1
```

* **Hasil:** Kelima direktori (`app`, `keys`, `policy`, `reports`, `sbom`) berhasil dibuat pada akun non-root `selma-humayra`. Direktori sensitif `keys` diperketat dengan mode **`700` (`drwx------`)**, sementara `reports` dan `sbom` berada di luar web root (`775`). Perangkat `git 2.53.0`, `OpenSSL 3.5.5`, dan `curl 8.18.0` tersedia aktif.

![Gambar 1: Struktur Direktori Baseline, Permission, OS, dan Versi Tools](./screenshots/bab1-01-direktori-tools.png)  
*Gambar 1: Verifikasi 5 direktori kerja baseline, permission `keys` (`700`), sistem operasi Ubuntu 26.04.1 LTS, akun non-root, serta versi Git, OpenSSL, dan cURL.*

---

### 4.2. Verifikasi Docker Engine, Docker Compose v2, dan `SecurityOptions` Host

```bash
docker version
docker compose version
docker info --format '{{json .SecurityOptions}}'
```

* **Hasil:** Docker daemon dapat diakses oleh akun praktikum tanpa `root`, `docker compose` menggunakan plugin **v2 (`v2.29.2`)**, dan `SecurityOptions` menampilkan tiga mekanisme keamanan host aktif: **AppArmor**, **Seccomp (builtin profile)**, serta **cgroup namespace (`cgroupns`)**.

![Gambar 2: Verifikasi Versi Docker Engine, Compose v2, dan SecurityOptions](./screenshots/bab1-02-docker-baseline.png)  
*Gambar 2: Output `docker version` (`29.1.3`), `docker compose version` (`v2.29.2`), dan `SecurityOptions` (`apparmor`, `seccomp`, `cgroupns`).*

### 4.3. Ringkasan Status Verifikasi Baseline

| Pemeriksaan | Hasil Aktual | Status |
|---|---|---|
| Struktur direktori lab | `app`, `policy`, `reports`, `sbom`, `keys` tersedia | **PASS** |
| Permission direktori `keys` | `700` (`drwx------`) | **PASS** |
| Direktori sensitif bukan web root | Berada pada workspace lokal, tidak dipublikasikan web server | **PASS** |
| Akses Docker daemon & Compose v2 | Docker Engine `29.1.3` & Compose `v2.29.2` aktif untuk user non-root | **PASS** |
| `SecurityOptions` host | `apparmor`, `seccomp (builtin)`, `cgroupns` teridentifikasi | **PASS** |

---

## 5. THREAT STATEMENT

**Aset yang dilindungi** mencakup source code aplikasi, konfigurasi Docker/Compose, kebijakan security gate (`policy/`), laporan hasil scan & evidence (`reports/`), inventaris komponen SBOM (`sbom/`), image container, serta material kunci kriptografi dan kredensial (`keys/`, `.env`). **Aktor ancaman** meliputi pengguna lokal tidak berwenang pada host bersama, proses berbahaya yang berjalan pada mesin host, penyerang eksternal yang memperoleh akses ke repositori Git atau layanan terekspos, serta pihak yang menyalahgunakan kredensial pipeline atau akses Docker daemon. **Jalur serangan** mencakup kebocoran secret ke repositori Git, modifikasi source code atau dependensi (*supply chain poisoning*), penyalahgunaan hak akses grup `docker` / `/var/run/docker.sock` untuk eskalasi hak istimewa ke `root` host, serta publikasi tidak sengaja atas berkas kunci atau laporan kerentanan. **Dampak** yang ditimbulkan adalah kebocoran data sensitif dan kredensial, distribusi image container yang terkompromi, kegagalan ketersediaan layanan, pengambilalihan host, serta hilangnya integritas evidence audit.

---

## 6. ANALISIS HASIL, RISIKO, DAN TINDAK LANJUT

1. **Pentingnya Rekaman Versi untuk Reproducibility:** Hasil pemindaian kerentanan, perilaku BuildKit, dan kompatibilitas fitur Compose sangat bergantung pada versi engine (`Docker 29.1.3`, `Compose v2.29.2`, `OpenSSL 3.5.5`, kernel `7.0.0`). Pencatatan baseline ini memungkinkan penelusuran perbedaan hasil apabila terjadi perubahan antar-lingkungan atau antar-waktu.
2. **Interpretasi Kritis `SecurityOptions`:** Keluaran `["name=apparmor","name=seccomp,profile=builtin","name=cgroupns"]` hanya membuktikan bahwa **host/daemon mendukung mekanisme keamanan tersebut**, **bukan** bukti bahwa seluruh container telah di-hardening. Hardening aktual tetap wajib diverifikasi per-container (non-root user, `read_only`, `cap_drop: ALL`, `no-new-privileges`, batas resource, dan isolasi network).
3. **Risiko Residual pada Tahap Baseline & Rekomendasi:**
   * Keanggotaan user dalam grup `docker` secara efektif setara hak administratif tinggi terhadap host; pada lingkungan multi-pengguna atau produksi, pertimbangkan Docker Rootless Mode serta pemisahan host build vs runtime.
   * Direktori `reports` dan `sbom` masih berizin `775`; bila digunakan pada mesin bersama, perketat menjadi `750` atau `700` dan pastikan `.gitignore` mencegah artefak sensitif maupun isi `keys/` terkirim ke repositori Git.

---

## 7. JAWABAN EVALUASI DAN LATIHAN MANDIRI

### 1. Mengapa DevSecOps tidak dapat direduksi menjadi penambahan scanner pada pipeline?
Menambahkan scanner (seperti SAST/SCA/Trivy) hanyalah aspek *tooling*. Tanpa tata kelola, budaya kolaborasi, dan kebijakan keputusan yang jelas, scanner hanya menghasilkan ratusan temuan (*alert fatigue*) tanpa tindak lanjut. DevSecOps memerlukan penentuan **policy & security gate** yang transparan, mekanisme **triage berbasis konteks risiko** (bukan sekadar skor CVSS mentah), prosedur **waiver/exception berbatas waktu** dengan *risk owner*, integrasi *shift-left* dan *shift-right* (runtime detection, observability, incident response), serta pembagian akuntabilitas lintas peran.

### 2. Evidence apa yang membedakan klaim kontrol dari kontrol yang benar-benar terverifikasi?
Klaim kontrol (*"container sudah aman"* atau *"secret tidak bocor"*) belum sahih tanpa **evidence objektif, terukur, dan dapat direproduksi**, meliputi:
* **Identitas & Metadata Eksekusi:** versi tool, digest image (`@sha256:...`), timestamp, dan hash konfigurasi (`SHA256SUMS`).
* **Hasil Pengujian Positif dan Negatif (*Negative Test*):** bukti bahwa kontrol benar-benar **menolak** tindakan ilegal (misal penulisan ke rootfs `read-only` gagal, request anonim ditolak `HTTP 401`, akses `/admin` oleh viewer ditolak `403`, audit regex secret menghasilkan `0`).
* **Artefak Terverifikasi:** output mesin (JSON scan report, SBOM CycloneDX, log audit, hasil query) yang integritasnya dapat ditelusuri tanpa membocorkan secret/token utuh.

### 3. Bagaimana *shared responsibility* memengaruhi ownership risiko dan tindak lanjut temuan?
*Shared responsibility* berarti **akuntabilitas terhadap keamanan hasil dibagi bersama**, bukan semua orang mengerjakan hal yang sama tanpa batas (yang justru menciptakan area abu-abu). Model peran yang jelas (seperti RACI) menetapkan: *product owner* menentukan toleransi risiko dan *risk acceptance*; *developer* bertanggung jawab memperbaiki kode/dependensi; *platform engineer* menjaga jalur build dan hardening; *security engineer* menyusun threat model, rule, dan validasi gate; *operator* menangani deteksi runtime serta respons insiden. Dengan ownership risiko yang tegas, setiap temuan memiliki penanggung jawab remediasi, batas waktu (*SLA*), dan jalur eskalasi yang jelas saat sebuah gate memblokir rilis.

---

## 8. KESIMPULAN

Praktikum Bab 1 berhasil menetapkan baseline laboratorium DevSecOps secara lengkap pada **Ubuntu 26.04.1 LTS** (`kernel 7.0.0-42-generic`, user non-root `selma-humayra`) dengan struktur direktori `app`, `policy`, `reports`, `sbom`, dan `keys` (`chmod 700`), serta seluruh perangkat inti terverifikasi aktif (`Git 2.53.0`, `OpenSSL 3.5.5`, `cURL 8.18.0`, `Docker Engine 29.1.3`, `Docker Compose v2.29.2`, dan `SecurityOptions` AppArmor/Seccomp/cgroupns). Baseline, *Threat Statement*, dan pemahaman kritis terhadap evidence ini menjadi fondasi bagi seluruh praktikum Bab 3 hingga Bab 9.
