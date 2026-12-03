# LAPORAN PRAKTIKUM DEVSECOPS
## BAB 2: KONSEP CONTAINER DAN INSTALASI DOCKER

**Topik:** Arsitektur Docker (`dockerd`, `containerd`, `runc`), Verifikasi Instalasi Non-Root (`hello-world`), Lifecycle Container (`nginx:1.26` & `ubuntu:22.04`), Pembangunan Custom Image (`Dockerfile` `pens-web:1.0`), Perbandingan Layer Image, dan Manajemen Disk Docker

## 1. TUJUAN PRAKTIKUM

1. Memverifikasi kesiapan **Docker Engine** (`Client` dan `Server`) serta eksekusi container oleh user non-root (`selma-humayra` pada grup `docker`) tanpa `sudo`.
2. Mempraktikkan manajemen siklus hidup container (`pull`, `run`, `ps`, `logs`, `rm -f`) menggunakan image resmi `nginx:1.26` dan `ubuntu:22.04` dengan pembatasan port loopback (`127.0.0.1`).
3. Membangun custom web image (`pens-web:1.0`) berbasis `nginx:1.26-alpine` menggunakan `Dockerfile`, membedakan metadata `EXPOSE` dengan pemetaan port `-p`, serta membandingkan struktur layer image dengan `docker history` dan `docker system df`.

---

## 2. ARSITEKTUR CONTAINER DAN ALUR BUILD

```mermaid
flowchart LR
    CLI["Docker CLI (user non-root)"] -->|"unix:///var/run/docker.sock"| DAEMON["dockerd (Docker Engine 29.1.3)"]
    DAEMON --> CTRD["containerd 2.2.2 (Lifecycle & Image)"]
    CTRD --> RUNC["runc 1.4.0 (OCI Runtime: Namespace & Cgroups)"]
    RUNC --> CONT["Container (web-public :8082 / pens-app :9091)"]
```

| Komponen / Artefak | Image / Sumber | Port Host → Container | Keterangan |
|---|---|---|---|
| Uji Instalasi | `hello-world` | — | Verifikasi jalur CLI → `dockerd` → Docker Hub → container |
| `web-public` | `nginx:1.26` | `127.0.0.1:8082 -> 80/tcp` | Web server Nginx standar pada loopback host |
| `ubuntu-test` | `ubuntu:22.04` | — | Uji container sementara (`--rm`) verifikasi OS Jammy Jellyfish |
| `pens-app` | `pens-web:1.0` (`nginx:1.26-alpine`) | `127.0.0.1:9091 -> 80/tcp` | Custom image dari `bab-02/custom-web/Dockerfile` |

---

## 3. HASIL PENGUJIAN DAN BUKTI EKSEKUSI

### 3.1. Verifikasi Docker Engine Non-Root dan `hello-world`

```bash
id
docker version --format 'Client={{.Client.Version}} Server={{.Server.Version}}'
docker run --rm hello-world
```

* **Hasil:** User `selma-humayra` tergabung dalam grup `115(docker)`, `Client=29.1.3 Server=29.1.3`, dan container `hello-world` berjalan sukses menampilkan `Hello from Docker!` tanpa `sudo`.

![Gambar 1: Verifikasi Docker Non-Root dan Container hello-world](./screenshots/bab2-01-verifikasi-docker.png)  
*Gambar 1: Bukti keanggotaan grup `docker`, kesesuaian versi Client/Server `29.1.3`, dan eksekusi `docker run --rm hello-world`.*

---

### 3.2. Uji Container `nginx:1.26` dan `ubuntu:22.04`

```bash
docker pull nginx:1.26
docker run -d --name web-public -p 127.0.0.1:8082:80 nginx:1.26
docker ps --filter name=web-public
curl -s http://localhost:8082 | head -n 10
docker logs --tail 10 web-public
docker run --rm --name ubuntu-test ubuntu:22.04 cat /etc/os-release | head -n 5
docker rm -f web-public
```

* **Hasil:** Container `web-public` aktif pada `127.0.0.1:8082->80/tcp`, menyajikan halaman `<title>Welcome to nginx!</title>`, mencatat akses `GET / HTTP/1.1 200 615` pada `docker logs`, container `ubuntu-test` menampilkan `Ubuntu 22.04.5 LTS (Jammy Jellyfish)`, dan `web-public` berhasil dihapus.

![Gambar 2: Eksekusi Container nginx:1.26 dan ubuntu:22.04](./screenshots/bab2-02-nginx-ubuntu.png)  
*Gambar 2: Verifikasi pull, status `docker ps`, respons HTTP, log Nginx, serta pengujian container sementara `ubuntu:22.04`.*

---

### 3.3. Build dan Pengujian Custom Image `pens-web:1.0`

```bash
docker build -t pens-web:1.0 .
docker run -d --name pens-app -p 127.0.0.1:9091:80 pens-web:1.0
docker ps --filter name=pens-app
curl -i http://localhost:9091
docker logs --tail 10 pens-app
```

* **Hasil:** `pens-web:1.0` berhasil dibangun dari `nginx:1.26-alpine` (5 tahap build), berjalan pada `127.0.0.1:9091->80/tcp`, mengembalikan `HTTP/1.1 200 OK` (`Server: nginx/1.26.3`) berisi `<h1>Docker Lab PENS</h1>`, dan mencatat akses `GET / HTTP/1.1 200 212` di log.

![Gambar 3a: Proses Build Custom Image pens-web:1.0](./screenshots/bab2-03-custom-web-1.png)  
*Gambar 3a: Tahap pull base image `nginx:1.26-alpine` dan instruksi build `Dockerfile`.*

![Gambar 3b: Status Container pens-app, Output curl, dan Log Nginx](./screenshots/bab2-03-custom-web-2.png)  
*Gambar 3b: Verifikasi `pens-web:1.0` ter-tag, container `pens-app` aktif pada `:9091`, respons `200 OK` halaman custom, dan access log.*

---

### 3.4. Perbandingan Layer Image dan Penggunaan Disk (`docker system df`)

```bash
docker images nginx:1.26-alpine --format "table {{.Repository}}\t{{.Tag}}\t{{.Size}}"
docker images pens-web:1.0 --format "table {{.Repository}}\t{{.Tag}}\t{{.Size}}"
docker history --no-trunc=false pens-web:1.0 | head -n 12
docker system df
```

* **Hasil:** `nginx:1.26-alpine` berukuran `73MB` dan `pens-web:1.0` berukuran `72.2MB` (hanya menambah 1 layer konten `COPY index.html` sebesar `24.6kB` serta 3 layer metadata `LABEL`, `EXPOSE 80`, `CMD` sebesar `0B`). `docker system df` mencatat 29 image (`9.218GB`, 37% reclaimable), 12 container, 11 local volume (`3.171GB`), dan 64 build cache (`1.143GB`).

![Gambar 4: Perbandingan Layer Image dan Analisis Disk docker system df](./screenshots/bab2-04-layer-disk.png)  
*Gambar 4: Perbandingan ukuran & layer `nginx:1.26-alpine` vs `pens-web:1.0` melalui `docker history` serta ringkasan kapasitas `docker system df`.*

---

### 3.5. Cleanup Container Bab 2

```bash
docker rm -f pens-app
docker ps -a --filter name=pens-app
```

* **Hasil:** Container `pens-app` terhapus bersih tanpa sisa container berhenti.

![Gambar 5: Pembersihan Container pens-app](./screenshots/bab2-05-cleanup.png)  
*Gambar 5: Verifikasi penghapusan container `pens-app` dengan `docker rm -f`.*

---

## 4. ANALISIS WAJIB

### 4.1. Masalah yang Muncul dan Proses Diagnosis

1. **Potensi Konflik Port Host `8080` dan `9090`:** Pada panduan `bab-02.md`, contoh pemetaan port menggunakan `8080:80` dan `9090:80`, sedangkan pemeriksaan `ss -tlnp` menunjukkan `127.0.0.1:8080` dan `127.0.0.1:9090` sedang dipakai stack Bab 6 dan Bab 7. Tindakan korektif: mengalihkan binding ke loopback `127.0.0.1:8082:80` dan `127.0.0.1:9091:80` sehingga pengujian berjalan bersih tanpa konflik.
2. **Peringatan *Legacy Builder Deprecated* saat `docker build`:** Pada Gambar 3a muncul peringatan `DEPRECATED: The legacy builder is deprecated ... Install the buildx component to build images with BuildKit`. Diagnosis: paket `docker-buildx-plugin` belum terpasang untuk perintah `docker build` langsung (sementara `docker compose build` menggunakan BuildKit internal). Rekomendasi: instal `docker-buildx-plugin` dari repositori resmi Docker untuk dukungan penuh BuildKit (`--secret`, caching, multi-arch).

### 4.2. Risiko Keamanan dan Operasional yang Relevan

1. **Eksposur Port Tanpa IP Loopback (`-p 8080:80` vs `-p 127.0.0.1:8082:80`):** Bentuk `-p 8080:80` mengikat seluruh interface host (`0.0.0.0`), membuka container ke jaringan LAN/Wi-Fi. Pengikatan eksplisit ke `127.0.0.1` pada praktikum ini mencegah eksposur tidak perlu.
2. **Hak Istimewa Grup `docker` dan Akumulasi Disk (`9.218GB`):** Akses ke grup `docker` setara hak administratif host; selain itu, `docker system df` (Gambar 4) memperlihatkan 37% ukuran image dan 67% volume berstatus *reclaimable* yang dapat menghabiskan ruang disk jika tidak dikelola.
3. **Perbedaan `EXPOSE` dan `-p`:** Instruksi `EXPOSE 80` di `Dockerfile` **hanyalah metadata dokumentasi** dan tidak membuka port ke host; publikasi aktual baru terjadi ketika flag `-p` (atau `ports:` di Compose) diberikan saat runtime.

### 4.3. Rekomendasi Perbaikan untuk Lingkungan Production-Like

1. Gunakan **BuildKit (`docker-buildx-plugin`)**, multi-stage build, `.dockerignore`, user non-root (`USER`), dan *pinned image digest* (`@sha256:...`).
2. Batasi akses Docker daemon (pertimbangkan Docker Rootless Mode) dan jangan menjalankan proses aplikasi sebagai `root` di dalam container.
3. Jadwalkan pembersihan artefak tidak terpakai secara terkontrol (`docker image prune`, `docker builder prune`) tanpa menghapus volume data yang masih diperlukan, serta pindai setiap custom image dengan scanner kerentanan (seperti Trivy pada Bab 8) sebelum deployment.

---

## 5. JAWABAN EVALUASI DAN LATIHAN MANDIRI

### 1. Mengapa penggunaan tag `latest` tidak dianjurkan untuk deployment yang harus reproducible?
Tag `latest` bersifat **mutable** — penunjuknya dapat berubah sewaktu-waktu ke versi mayor/minor baru di registry. Akibatnya, dua host atau dua waktu build berbeda bisa menarik image berbeda dengan perilaku, dependensi, atau *breaking changes* yang tidak konsisten, sehingga menyulitkan *rollback* dan audit insiden. Deployment yang reproducible wajib memin versi spesifik (misal `nginx:1.26-alpine`) atau idealnya *immutable digest* (`@sha256:...`).

### 2. Jelaskan peran `containerd` dan `runc` dalam arsitektur Docker.
* **`containerd` (`2.2.2`):** Daemon pengelola siklus hidup container tingkat tinggi — menangani pull/push image, penyimpanan snapshot filesystem, pengelolaan network/volume, serta supervisi container yang diminta oleh `dockerd`.
* **`runc` (`1.4.0`):** Runtime container tingkat rendah sesuai spesifikasi **OCI** (*Open Container Initiative*) yang berinteraksi langsung dengan kernel Linux untuk membuat *namespaces* (isolasi PID, mount, network, UTS, IPC) dan *cgroups* (pembatasan CPU, memori, PID), lalu mengeksekusi proses container.

### 3. Apa konsekuensi keamanan dari memasukkan user ke group `docker`?
Keanggotaan grup `docker` memberikan izin baca-tulis langsung ke socket `/var/run/docker.sock` milik daemon `dockerd` yang berjalan sebagai `root`. Secara efektif, user tersebut memperoleh **hak setara `root` pada host** tanpa perlu memasukkan password `sudo` (misalnya dapat menjalankan `docker run -v /:/host --privileged ...` untuk memodifikasi seluruh sistem host). Oleh karena itu, keanggotaan grup `docker` hanya boleh diberikan kepada pengguna tepercaya pada host/VM lab terisolasi.

### 4. Bandingkan layer image `nginx:1.26-alpine` dan image custom yang Anda buat.
Berdasarkan Gambar 4 (`bab2-04-layer-disk.png`), base image `nginx:1.26-alpine` berukuran `73MB` dan terdiri dari layer Alpine OS, paket Nginx, entrypoint, serta variabel lingkungan bawaan. Image custom `pens-web:1.0` (`72.2MB`) mewarisi seluruh layer read-only base image tersebut dan hanya menambahkan **4 layer tipis di atasnya**: `LABEL maintainer` (`0B`), `COPY index.html` (`24.6kB`), `EXPOSE 80` (`0B`), dan `CMD` (`0B`). Karena Docker berbagi layer read-only antar-image (*copy-on-write*), penyimpanan disk untuk image turunan tetap sangat hemat.

### 5. Kapan sebaiknya memilih VM daripada container?
Virtual Machine (VM) lebih tepat dipilih dibandingkan container ketika:
1. Dibutuhkan **isolasi kernel penuh (*strong multi-tenancy*)** — misalnya menjalankan workload dari penyewa (*tenant*) yang tidak saling percaya atau analisis malware, karena container masih berbagi satu kernel host yang sama.
2. Workload membutuhkan **sistem operasi atau versi kernel berbeda** (misal menjalankan Windows Server atau modul kernel kustom di atas host Linux).
3. Terdapat persyaratan kepatuhan regulasi yang mewajibkan batas isolasi berbasis hypervisor perangkat keras.

---

## 6. KESIMPULAN

Praktikum Bab 2 berhasil memverifikasi kesiapan Docker Engine `29.1.3` (`containerd 2.2.2`, `runc 1.4.0`) untuk user non-root `selma-humayra`, menguji container `hello-world`, `nginx:1.26` (`:8082`), dan `ubuntu:22.04`, membangun serta menjalankan custom image `pens-web:1.0` (`:9091`), membandingkan struktur layer image dengan `docker history` & `docker system df`, hingga cleanup container secara bersih.
