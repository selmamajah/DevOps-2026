# LAPORAN PRAKTIKUM DEVSECOPS
## BAB 5: DATABASE SERVICE DI DOCKER — POSTGRESQL, PGADMIN, VOLUME, BACKUP, DAN RESTORE

**Topik:** PostgreSQL 16 di Docker, pgAdmin 4, Persistensi Named Volume (`pg-data`), Inisialisasi Skema Otomatis (`docker-entrypoint-initdb.d`), Logical Backup (`pg_dump` + SHA-256), dan Uji Restore Terisolasi (`pg_restore`)

## 1. TUJUAN PRAKTIKUM

1. Membangun layanan basis data **PostgreSQL 16** dan manajemen web **pgAdmin 4** berbasis Docker Compose dengan konfigurasi terpisah di `.env`, pembatasan port loopback (`127.0.0.1`), jaringan internal (`data-net`), serta `healthcheck` (`pg_isready`).
2. Membuktikan inisialisasi skema dan data awal otomatis melalui berkas SQL pada `/docker-entrypoint-initdb.d:ro` serta persistensi data pada *named volume* (`pg-data`) setelah container dihentikan dan dibuat ulang (`docker compose down` → `up -d`).
3. Mengotomatisasi *logical backup* (`pg_dump --format custom`) disertai verifikasi integritas checksum **SHA-256** dan menguji pemulihan (*restore drill*) pada database terpisah (`labdb_restore_test`) tanpa menimpa database utama.
4. Memastikan praktik keamanan repositori (*secret & dump hygiene*) sehingga `.env` dan artefak `backup/*.dump` tidak pernah masuk ke version control Git.

---

## 2. ARSITEKTUR & TOPOLOGI SISTEM

Stack praktikum Bab 5 terdiri dari dua layanan utama yang terhubung melalui bridge network internal `bab-5_data-net`, dengan seluruh port host dibatasi hanya pada loopback `127.0.0.1`:

```mermaid
flowchart TD
    HOST_PG["Client Host / CLI (127.0.0.1:5432)"] -->|"TCP :5432"| PG["postgres-db (postgres:16-alpine)"]
    HOST_WEB["Browser Host (http://localhost:5050)"] -->|"HTTP :5050 -> :80"| PGA["pgadmin (dpage/pgadmin4)"]

    subgraph NET_DATA ["Network: bab-5_data-net (bridge internal)"]
        PGA -->|"PostgreSQL TCP postgres-db:5432"| PG
    end

    INIT["Host ./init/01-schema.sql (:ro)"] -.->|"Init saat volume kosong"| PG
    SERVERS["Host ./pgadmin/servers.json (:ro)"] -.-> PGA
    VOL_PG[("Named Volume: bab-5_pg-data")] -.-> PG
    VOL_PGA[("Named Volume: bab-5_pgadmin-data")] -.-> PGA
    SCRIPTS["Host ./scripts/ (backup.sh & restore-test.sh)"] -.->|"docker compose exec -T"| PG
    SCRIPTS -.->|"Output .dump + .sha256"| BKP["Host ./backup/ (ignored by Git)"]
```

### 2.1. Tabel Komponen Layanan

| Service | Image | Peran & Tanggung Jawab | Eksposur Jaringan | Healthcheck / Dependency |
|---|---|---|---|---|
| `postgres-db` | `postgres:16-alpine` (`PostgreSQL 16.15`) | Basis data relasional `labdb` (dan database uji `labdb_restore_test`) | `127.0.0.1:5432->5432/tcp`, `data-net` | `pg_isready -U $POSTGRES_USER -d $POSTGRES_DB` (interval 5s) |
| `pgadmin` | `dpage/pgadmin4:latest` | Antarmuka web administrasi PostgreSQL dengan pre-registered server `PostgreSQL Bab 5` | `127.0.0.1:5050->80/tcp`, `data-net` | `depends_on: postgres-db (condition: service_healthy)` |

### 2.2. Tabel Storage, Konfigurasi, dan Skrip Otomatisasi

| Komponen / Path | Tipe | Fungsi & Batasan Keamanan |
|---|---|---|
| `bab-5_pg-data` | Named Volume | Penyimpanan persisten `/var/lib/postgresql/data`; bertahan saat `docker compose down` |
| `bab-5_pgadmin-data` | Named Volume | Penyimpanan state, preferensi, dan konfigurasi sesi `/var/lib/pgadmin` |
| `./init:/docker-entrypoint-initdb.d:ro` | Bind Mount (`:ro`) | Menjalankan `01-schema.sql` secara otomatis hanya ketika volume `pg-data` masih kosong |
| `./pgadmin/servers.json:/pgadmin4/servers.json:ro` | Bind Mount (`:ro`) | Mendaftarkan server `postgres-db:5432` tanpa menyimpan password di berkas JSON |
| `.env` (`chmod 600`) | File Konfigurasi Lokal | Sumber interpolasi kredensial Compose; diblokir `.gitignore` (hanya `.env.example` di Git) |
| `scripts/backup.sh` & `scripts/restore-test.sh` | Bash Script (`chmod +x`) | Logical backup custom format + `sha256sum`, dan uji restore terisolasi ke `labdb_restore_test` |

---

## 3. HASIL PENGUJIAN DAN BUKTI EKSEKUSI

### 3.1. Validasi Struktur Direktori, Permission Berkas, dan Compose YAML

Struktur direktori, izin berkas `.env` (`600`), hak eksekusi skrip (`+x`), dan validitas `compose.yaml` diperiksa sebelum stack dijalankan:

```bash
find . -maxdepth 3 -type f | sort
ls -la .env scripts/
docker compose config --services
```

* **Hasil:** Seluruh 8 berkas praktikum tersedia, `.env` memiliki izin minimum `-rw-------` (`600`), `backup.sh` serta `restore-test.sh` berizin eksekusi (`-rwxr-xr-x`), dan Compose memvalidasi dua service (`postgres-db`, `pgadmin`) tanpa galat.

![Gambar 1: Validasi Struktur File, Izin .env, dan Daftar Service Compose](./screenshots/bab5-01-validasi.png)  
*Gambar 1: Verifikasi struktur direktori `bab-5`, permission `.env` (`600`) dan skrip otomatisasi, serta hasil `docker compose config --services`.*

---

### 3.2. Menjalankan Stack dan Verifikasi Status Healthy (`docker compose up -d` & `ps`)

Stack dijalankan di background. Container `pgadmin` baru mulai berjalan setelah `postgres-db` berstatus `healthy`:

```bash
docker compose up -d
docker compose ps
```

* **Hasil:**
  * Network `bab-5_data-net` serta dua named volume (`bab-5_pg-data` dan `bab-5_pgadmin-data`) terbentuk.
  * `bab-5-postgres-db-1`: `Up 6 seconds (healthy)` pada `127.0.0.1:5432->5432/tcp`.
  * `bab-5-pgadmin-1`: `Up` pada `127.0.0.1:5050->80/tcp`.

![Gambar 2: Startup Stack PostgreSQL dan pgAdmin serta Status Healthy](./screenshots/bab5-02-compose-ps.png)  
*Gambar 2: Output `docker compose up -d` dan `docker compose ps` yang memperlihatkan `postgres-db` berstatus `Up (healthy)` serta `pgadmin` aktif pada loopback host.*

---

### 3.3. Pengujian Schema Awal dan Persistensi Volume (`down` → `up -d`)

Pengujian dilakukan untuk membuktikan `init/01-schema.sql` membuat tabel `students` beserta 2 baris data awal secara otomatis, lalu menambahkan record ketiga (`31230003`) dan membuat ulang seluruh container tanpa menghapus volume:

```bash
docker compose exec -T postgres-db psql -U labuser -d labdb -c "\dt"
docker compose exec -T postgres-db psql -U labuser -d labdb -c "SELECT id, nrp, name, created_at FROM students ORDER BY id;"
docker compose exec -T postgres-db psql -U labuser -d labdb -c "INSERT INTO students(nrp, name) VALUES ('31230003', 'Mahasiswa Tiga') ON CONFLICT DO NOTHING;"
docker compose down
docker compose up -d
docker compose exec -T postgres-db psql -U labuser -d labdb -c "SELECT nrp, name FROM students ORDER BY nrp;"
```

* **Hasil:**
  * Tabel `public.students` (owner `labuser`) otomatis terbentuk berisi `31230001` (`Mahasiswa Satu`) dan `31230002` (`Mahasiswa Dua`).
  * Penambahan `31230003` (`Mahasiswa Tiga`) berhasil (`INSERT 0 1`).
  * Setelah `docker compose down` menghapus container & network lalu `docker compose up -d` membuat ulang stack, ketiga baris data (`31230001`, `31230002`, `31230003`) **tetap utuh** berkat named volume `bab-5_pg-data`.

![Gambar 3: Verifikasi Tabel Awal dan Uji Persistensi Named Volume](./screenshots/bab5-03-schema-persistensi.png)  
*Gambar 3: Bukti inisialisasi otomatis tabel `students`, penambahan record `31230003`, serta persistensi seluruh 3 record pasca `docker compose down` dan `up -d`.*

---

### 3.4. Pengujian Logical Backup, Verifikasi Checksum SHA-256, dan Restore Test

Backup logis dijalankan menggunakan `./scripts/backup.sh`, integritas berkas dump diverifikasi dengan `sha256sum --check`, kemudian dipulihkan ke database uji terpisah `labdb_restore_test` melalui `./scripts/restore-test.sh`:

```bash
./scripts/backup.sh
ls -lh backup/
sha256sum --check backup/*.dump.sha256
latest_dump="$(find backup -maxdepth 1 -name '*.dump' -type f | sort | tail -n 1)"
./scripts/restore-test.sh "$latest_dump"
docker compose exec -T postgres-db psql -U labuser -d labdb_restore_test -c "SELECT nrp, name FROM students ORDER BY nrp;"
```

* **Hasil:**
  * `[PASS] Backup: backup/labdb-20261201T073612Z.dump` berukuran **3,4 KB** (> 0 byte) disertai file checksum `.sha256` (101 byte).
  * `sha256sum --check` mengembalikan status **`OK`** (integritas file dump valid).
  * Restore ke `labdb_restore_test` lulus (`[PASS] Restore berhasil ke database: labdb_restore_test`) dengan `total_students = 3`, dan isi seluruh 3 baris (`31230001`, `31230002`, `31230003`) identik dengan database sumber `labdb`.

![Gambar 4: Hasil Backup pg_dump, Validasi SHA-256, dan Restore Test](./screenshots/bab5-04-backup-restore.png)  
*Gambar 4: Bukti pembuatan logical backup berukuran 3,4 KB, validasi checksum `OK`, dan pemulihan berhasil ke database terisolasi `labdb_restore_test`.*

---

### 3.5. Verifikasi Koneksi dan Query melalui pgAdmin 4 (Browser)

Antarmuka web pgAdmin diakses melalui `http://localhost:5050` menggunakan akun `admin@pens.ac.id`. Server `PostgreSQL Bab 5` (yang terdaftar otomatis melalui `pgadmin/servers.json` dengan hostname internal `postgres-db`) dibuka dan diuji menggunakan Query Tool:

* **Hasil:** pgAdmin berhasil login dan terhubung ke `labdb/labuser@PostgreSQL Bab 5` melalui hostname `postgres-db`. Object Explorer menampilkan tabel `public.students` beserta database `labdb_restore_test`, dan eksekusi `SELECT * FROM students;` mengembalikan seluruh 3 baris data (`Total rows: 3`, `Query complete 00:00:00.129`).

![Gambar 5: Tampilan pgAdmin 4 Terhubung ke PostgreSQL Bab 5](./screenshots/bab5-05-pgadmin.png)  
*Gambar 5: Antarmuka web pgAdmin 4 (`http://localhost:5050`) berhasil terhubung ke `postgres-db` dan menampilkan 3 record tabel `students` melalui Query Tool.*

---

### 3.6. Monitoring Dasar dan Pemeriksaan Log PostgreSQL

Kesehatan koneksi, versi engine database, daftar volume aktif, serta log PostgreSQL diperiksa:

```bash
docker compose exec -T postgres-db pg_isready -U labuser -d labdb
docker compose exec -T postgres-db psql -U labuser -d labdb -c "SELECT version();"
docker volume ls | grep bab-5
docker compose logs postgres-db --tail 25
```

* **Hasil:**
  * `pg_isready`: `/var/run/postgresql:5432 - accepting connections`.
  * `SELECT version();`: `PostgreSQL 16.15 on x86_64-pc-linux-musl, compiled by gcc (Alpine 15.2.0) 15.2.0, 64-bit`.
  * Volume aktif: `bab-5_pg-data` dan `bab-5_pgadmin-data`.
  * Log `postgres-db-1` mencatat siklus checkpoint, shutdown bersih, serta pesan penting **`PostgreSQL Database directory appears to contain a database; Skipping initialization`** saat container dinyalakan kembali dengan volume yang sudah terisi.

![Gambar 6: Monitoring Kesiapan Database, Daftar Volume, dan Log PostgreSQL](./screenshots/bab5-06-monitoring-logs.png)  
*Gambar 6: Verifikasi `pg_isready`, versi `PostgreSQL 16.15`, volume `bab-5_pg-data` & `bab-5_pgadmin-data`, dan log `Skipping initialization`.*

---

### 3.7. Cleanup Aman (Hapus Database Uji & `docker compose down`)

Database uji `labdb_restore_test` dihapus terlebih dahulu, kemudian container dan network dihentikan menggunakan `docker compose down` tanpa flag `-v` agar data pada volume tetap aman:

```bash
docker compose exec -T postgres-db dropdb -U labuser --if-exists labdb_restore_test
docker compose down
```

* **Hasil:** Database `labdb_restore_test` terhapus bersih, dan `bab-5-pgadmin-1`, `bab-5-postgres-db-1`, serta network `bab-5_data-net` berstatus `Removed` sementara volume persisten tetap dipertahankan.

![Gambar 7: Pembersihan Database Uji dan Cleanup Stack](./screenshots/bab5-07-cleanup.png)  
*Gambar 7: Penghapusan `labdb_restore_test` dan penghentian stack secara aman dengan `docker compose down`.*

---

## 4. ANALISIS WAJIB

### 4.1. Masalah yang Muncul dan Proses Diagnosis

1. **Validasi Domain Email Khusus pada pgAdmin 4 & Posisi Grup Server di Object Explorer:**
   * **Gejala & Diagnosis:**
     * Pada cheatsheet referensi, nilai `PGADMIN_DEFAULT_EMAIL` tertulis `admin@example.local`. Pada versi terbaru `dpage/pgadmin4:latest`, library validasi email menolak domain reservasi `.local` sehingga berpotensi menggagalkan startup pgAdmin. Penyesuaian dilakukan sejak awal dengan memakai `admin@pens.ac.id` (sesuai contoh `bab-05.md`) sehingga login pgAdmin langsung berhasil.
     * Saat membuka pgAdmin di browser, server `PostgreSQL Bab 5` tidak berada di dalam folder `Servers` default. Setelah diperiksa pada konfigurasi `pgadmin/servers.json` (`"Group": "Laboratorium DevSecOps"`), ternyata pgAdmin menempatkan grup kustom `Laboratorium DevSecOps` sebagai node top-level tepat di atas `Servers`.
   * **Tindakan Korektif:** Membuka grup `Laboratorium DevSecOps` di baris paling atas Object Explorer, memasukkan password `labpass123`, dan memverifikasi query `SELECT * FROM students;` berhasil menampilkan 3 record (Gambar 5).

2. **Observasi Perilaku `Skipping initialization` pada Restart Volume Lama:**
   * **Gejala & Diagnosis:** Setelah pengujian `docker compose down` dan `up -d`, log `postgres-db-1` (Gambar 6) mencetak `PostgreSQL Database directory appears to contain a database; Skipping initialization`. Hal ini mengonfirmasi bahwa entrypoint image resmi PostgreSQL sengaja melewati seluruh skrip di `/docker-entrypoint-initdb.d` ketika `/var/lib/postgresql/data` sudah berisi cluster database agar tidak menimpa data yang telah ada.
   * **Tindakan Korektif:** Perubahan skema atau password setelah inisialisasi awal harus dilakukan menggunakan *database migration* / perintah SQL (`ALTER USER`, `ALTER TABLE`), bukan dengan mengedit berkas `init/*.sql` atau variabel environment saja.

### 4.2. Risiko Keamanan dan Operasional yang Relevan

1. **Kredensial dalam File `.env` Plaintext dan Environment Variable Container:** Meskipun `.env` telah dibatasi dengan `chmod 600` dan diblokir oleh `.gitignore`, nilai `POSTGRES_PASSWORD` tetap disuntikkan sebagai environment variable container yang dapat dilihat melalui `docker inspect` oleh pengguna yang memiliki akses ke Docker socket.
2. **Publikasi Port Database (`5432`) dan Image Tag `:latest`:** Meskipun sudah dibatasi ke `127.0.0.1:5432:5432`, memublikasikan port database ke host tetap menambah permukaan serangan jika tidak diperlukan. Selain itu, penggunaan tag `dpage/pgadmin4:latest` berisiko menghasilkan perubahan versi atau *breaking changes* tak terduga antar-deployment.
3. **Koneksi Database Non-TLS Wajib (`SSLMode: prefer`) dan Dump Backup Tanpa Enkripsi:** Koneksi pgAdmin ke PostgreSQL menggunakan `SSLMode: prefer` yang jatuh kembali ke koneksi tidak terenkripsi bila server belum mengaktifkan TLS. Selain itu, berkas `backup/*.dump` tersimpan di disk host dalam format terkompresi tanpa enkripsi (*encryption at rest*).
4. **Risiko Penghapusan Data Permanen oleh `docker compose down -v`:** Menjalankan flag `-v` tanpa sengaja akan menghancurkan volume `bab-5_pg-data` beserta seluruh data tabel jika tidak ada salinan backup *off-host* yang teruji.
5. **Kontrol Keamanan yang Sudah Diterapkan pada Lab Ini:**
   * Pembatasan port ke loopback lokal (`127.0.0.1:5432` dan `127.0.0.1:5050`).
   * Isolasi file `.env` (`chmod 600`) dan pemblokiran `.env`, `*.dump`, `*.sha256`, `*.log` di `.gitignore` sehingga nol kredensial dan nol file dump masuk ke Git.
   * Tidak menuliskan password database di `pgadmin/servers.json`.
   * Pengujian restore terpisah ke `labdb_restore_test` dengan verifikasi checksum SHA-256.

### 4.3. Rekomendasi Perbaikan untuk Lingkungan Production-Like

1. **Hapus Published Port Database & Lindungi pgAdmin di Belakang Reverse Proxy TLS:** Hapus pemetaan port `5432` pada `compose.yaml` sehingga database hanya dapat diakses melalui jaringan internal `data-net`. Tempatkan pgAdmin di belakang reverse proxy HTTPS dengan MFA/VPN atau akses manajemen terbatas.
2. **Gunakan Secret Management & Role Least-Privilege:** Ganti `.env` dengan **Docker Secrets** (`POSTGRES_PASSWORD_FILE=/run/secrets/db_password`) atau secret manager (HashiCorp Vault / KMS). Pisahkan akun superuser (`postgres`), akun aplikasi (hanya `SELECT/INSERT/UPDATE/DELETE` pada tabel tertentu), dan akun khusus backup (*read-only*).
3. **Wajibkan TLS pada PostgreSQL & Pinning Versi Image:** Aktifkan sertifikat TLS pada PostgreSQL (`ssl = on`, `SSLMode: verify-full`) serta pin versi image secara spesifik (misal `dpage/pgadmin4:8.x` dan `postgres:16.15-alpine` beserta digest `@sha256:...`).
4. **Enkripsi Backup, Penyimpanan Off-Host (3-2-1), dan PITR:** Enkripsi berkas dump (misalnya dengan `age`/`GPG` atau KMS) sebelum dikirim otomatis ke object storage terpisah yang bersifat *immutable*. Kombinasikan `pg_dump` terjadwal dengan *physical backup* (`pg_basebackup`) + *WAL archiving* untuk *Point-in-Time Recovery* (PITR), disertai uji restore otomatis secara berkala.
5. **Resource Governance & Audit Logging:** Tetapkan batas CPU/memori container (`deploy.resources.limits`), aktifkan logging koneksi/DDL (`log_connections`, `log_disconnections`, `log_statement = 'ddl'`), dan integrasikan metrik database ke sistem monitoring.

---

## 5. JAWABAN EVALUASI DAN LATIHAN MANDIRI

### 1. Mengapa init script tidak dijalankan ulang saat volume lama masih ada?
Entrypoint resmi image PostgreSQL memeriksa apakah direktori data (`/var/lib/postgresql/data`) sudah memiliki berkas cluster database (`PG_VERSION`). Jika volume sudah terisi, PostgreSQL melewati seluruh berkas di `/docker-entrypoint-initdb.d` (terbukti langsung pada log Gambar 6: `PostgreSQL Database directory appears to contain a database; Skipping initialization`). Mekanisme ini dirancang untuk **melindungi integritas data produksi** agar restart container tidak menimpa, menduplikasi, atau merusak tabel dan data yang sudah berjalan. Perubahan struktur database selanjutnya harus dikelola menggunakan tool migrasi skema (seperti Flyway, Liquibase, atau Alembic).

### 2. Apa risiko menaruh password database pada `docker-compose.yml`?
* **Kebocoran Permanen di Version Control:** Password yang ditulis langsung di `compose.yaml` akan terekam selamanya di riwayat commit Git meskipun nantinya dihapus di commit berikutnya.
* **Eksposur Melalui Metadata & Diagnostik:** Siapa pun yang dapat menjalankan `docker compose config`, `docker inspect`, atau membaca berkas konfigurasi deployment langsung memperoleh kredensial plaintext.
* **Sulit Melakukan Rotasi Password:** Mengubah kredensial memaksa perubahan pada berkas kode infrastruktur lintas lingkungan (dev, staging, prod), sehingga rawan penggunaan ulang password yang sama (*credential reuse*).

### 3. Bagaimana cara membuktikan backup dapat dipulihkan?
Keberadaan file `.dump` semata tidak membuktikan backup valid. Pembuktian pemulihan (*restore verification*) dilakukan secara berurutan seperti pada praktikum ini:
1. Pastikan ukuran berkas dump lebih dari nol (`test -s "$dump_file"`).
2. Verifikasi integritas kriptografis menggunakan checksum (`sha256sum --check backup/*.dump.sha256` menghasilkan `OK`) untuk memastikan file tidak korup atau dimodifikasi.
3. Lakukan **uji restore nyata ke database terisolasi** (`labdb_restore_test`) menggunakan `pg_restore` agar tidak mengganggu database utama.
4. Validasi hasil pemulihan dengan query terhadap jumlah baris (`SELECT COUNT(*)`) dan isi record (`SELECT nrp, name FROM students`) untuk memastikan konsistensi 100% dengan database sumber.

### 4. Apa bedanya logical backup `pg_dump` dan backup filesystem volume mentah?
* **Logical Backup (`pg_dump`):** Menghasilkan representasi logis (skema SQL, indeks, constraint, dan data dalam format plain/custom) melalui koneksi transaksi PostgreSQL. Kelebihannya: **konsisten secara transaksional tanpa perlu mematikan database**, portabel lintas sistem operasi, arsitektur CPU, dan versi mayor PostgreSQL, serta mendukung restore selektif per tabel. Kekurangannya: lebih lambat untuk database berukuran sangat besar (ratusan GB–TB).
* **Backup Filesystem Volume Mentah (`tar` / copy `/var/lib/postgresql/data`):** Menyalin berkas biner internal PostgreSQL secara langsung. Jika dilakukan saat PostgreSQL aktif menulis (tanpa mekanisme `pg_basebackup` + WAL atau menghentikan database terlebih dahulu), hasilnya sangat berisiko **korup / tidak konsisten** karena *torn pages* dan transaksi yang belum di-*flush*. Selain itu, backup fisik ini terikat ketat pada versi mayor PostgreSQL dan arsitektur CPU yang sama.

### 5. Apa dampak `docker compose down -v` terhadap database?
Perintah `docker compose down -v` tidak hanya menghentikan dan menghapus container serta network, tetapi juga **menghapus seluruh named volume yang dideklarasikan pada `compose.yaml`** (`bab-5_pg-data` dan `bab-5_pgadmin-data`). Dampaknya bersifat **destruktif permanen**: seluruh tabel, record transaksi (seperti data tambahan `31230003`), serta konfigurasi tersimpan pgAdmin akan hilang total dan tidak dapat dikembalikan kecuali tersedia berkas backup eksternal yang valid.

---

## 6. KESIMPULAN

Praktikum Bab 5 berhasil mengimplementasikan dan memverifikasi layanan **PostgreSQL 16.15** dan **pgAdmin 4** berbasis Docker Compose dengan isolasi jaringan internal (`bab-5_data-net`), pembatasan port loopback (`127.0.0.1`), persistensi data menggunakan *named volume* (`bab-5_pg-data`), inisialisasi skema otomatis (`01-schema.sql`), serta prosedur *logical backup* (`pg_dump` + validasi checksum **SHA-256**) dan *restore test* terisolasi ke `labdb_restore_test`. Seluruh butir pengujian — termasuk koneksi pgAdmin via hostname `postgres-db`, verifikasi persistensi data pasca-`down`/`up`, validasi integritas backup/restore, serta kebersihan repositori Git dari `.env` dan file `.dump` — berhasil lulus (PASS).
