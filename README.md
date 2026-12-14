<h1 align="center">Laporan Praktikum DevOps & DevSecOps</h1>

<p align="center">
  <strong>Politeknik Elektronika Negeri Surabaya (PENS)</strong><br>
  Selma Humayra Majah &bull; NRP 3126640019 &bull; STrLJ Teknik Informatika A
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white" alt="Docker">
  <img src="https://img.shields.io/badge/Ubuntu-E95420?style=for-the-badge&logo=ubuntu&logoColor=white" alt="Ubuntu">
  <img src="https://img.shields.io/badge/NGINX-009639?style=for-the-badge&logo=nginx&logoColor=white" alt="NGINX">
  <img src="https://img.shields.io/badge/Apache-D22128?style=for-the-badge&logo=apache&logoColor=white" alt="Apache">
  <img src="https://img.shields.io/badge/Flask-000000?style=for-the-badge&logo=flask&logoColor=white" alt="Flask">
  <img src="https://img.shields.io/badge/Git-F05032?style=for-the-badge&logo=git&logoColor=white" alt="Git">
  <img src="https://img.shields.io/badge/PostgreSQL-4169E1?style=for-the-badge&logo=postgresql&logoColor=white" alt="PostgreSQL">
  <img src="https://img.shields.io/badge/Fluent_Bit-4053D6?style=for-the-badge&logo=fluentbit&logoColor=white" alt="Fluent Bit">
  <img src="https://img.shields.io/badge/Grafana-F46800?style=for-the-badge&logo=grafana&logoColor=white" alt="Grafana">
  <img src="https://img.shields.io/badge/Prometheus-E6522C?style=for-the-badge&logo=prometheus&logoColor=white" alt="Prometheus">
  <img src="https://img.shields.io/badge/Trivy-1B365D?style=for-the-badge&logo=trivy&logoColor=white" alt="Trivy">
  <img src="https://img.shields.io/badge/Keycloak-ECEFF1?style=for-the-badge&logo=keycloak&logoColor=000000" alt="Keycloak">
</p>

---

## 📋 Daftar Laporan

| No. | Materi | Dokumentasi | Source Code |
|-----|--------|-------------|-------------|
| 1 | Fondasi Teoretis dan Kerangka Kerja DevSecOps | [📄 Buka Laporan](reports/bab-01/LAPORAN_PRAKTIKUM_BAB01.md) | — |
| 2 | Konsep Container dan Instalasi Docker | [📄 Buka Laporan](reports/bab-02/LAPORAN_PRAKTIKUM_BAB02.md) | [📁 bab-02](bab-02/) |
| 3 | Docker Network, Volume, Bind Mount, tmpfs, dan Compose | [📄 Buka Laporan](reports/bab-03/LAPORAN_PRAKTIKUM_BAB03.md) | [📁 bab-03](bab-03/) |
| 4 | Web Service Container: Apache, Nginx, Reverse Proxy, dan TLS | [📄 Buka Laporan](reports/bab-04/LAPORAN_PRAKTIKUM_BAB04.md) | [📁 bab-04](bab-04/) |
| 5 | Database Service di Docker: PostgreSQL, pgAdmin, Volume, Backup, dan Restore | [📄 Buka Laporan](reports/bab-05/LAPORAN_PRAKTIKUM_BAB05.md) | [📁 bab-05](bab-05/) |
| 6 | Centralized Logging dengan Fluent Bit dan PostgreSQL (Studi Kasus PMB) | [📄 Buka Laporan](reports/bab-06/LAPORAN_PRAKTIKUM_BAB06.md) | [📁 bab-06](bab-06/) |
| 7 | Monitoring Resource dengan Prometheus, cAdvisor, Node Exporter, dan Grafana | [📄 Buka Laporan](reports/bab-07/LAPORAN_PRAKTIKUM_BAB07.md) | [📁 bab-07](bab-07/) |
| 8 | Docker Security: Hardening, Secrets, Trivy, dan Private Registry | [📄 Buka Laporan](reports/bab-08/LAPORAN_PRAKTIKUM_BAB08.md) | [📁 bab-08](bab-08/) |
| 9 | Identity and Access Management (IAM), OIDC, PKCE, dan RBAC dengan Keycloak | [📄 Buka Laporan](reports/bab-09/LAPORAN_PRAKTIKUM_BAB09.md) | [📁 bab-09](bab-09/) |
| Studi Kasus | Axon Sales DevOps Platform (Integrasi End-to-End DevSecOps) | [📄 Buka Laporan](reports/axon-sales-devops/LAPORAN_AXON_SALES_DEVOPS.md) | [📁 axon-sales-devops](axon-sales-devops/) |

---

## 🛠️ Teknologi

| Teknologi | Deskripsi |
|-----------|-----------|
| **Docker & Docker Compose v2** | Platform containerisasi dan orkestrasi stack multi-container |
| **Ubuntu 26.04.1 LTS** | Sistem operasi host Linux untuk seluruh environment praktikum |
| **NGINX & Apache HTTP Server** | Web server dan reverse proxy dengan terminasi TLSv1.3 & security headers |
| **Python / Flask / Gunicorn / Streamlit** | Aplikasi web, API, OIDC Relying Party non-root (`UID 10001`), dan dashboard BI |
| **PostgreSQL, MySQL & pgAdmin 4** | Basis data relasional, administrasi web, logical backup SHA-256, & uji restore |
| **Fluent Bit & Grafana Loki** | Log collector, forwarder, dan penyimpanan *centralized structured logging* |
| **Prometheus, Node Exporter & cAdvisor** | Pengumpulan metrik deret waktu (*time-series*), recording/alerting rules, & `promtool` |
| **Grafana** | Platform visualisasi dashboard metrik dan eksplorasi log lintas-jaringan (*read-only*) |
| **Trivy, Gitleaks & Semgrep** | Pemindai kerentanan CVE, miskonfigurasi, *secrets*, SAST, SBOM CycloneDX, & security gate |
| **Docker Private Registry (v3)** | Registry image privat lokal berproteksi TLS dan autentikasi `htpasswd` bcrypt |
| **Keycloak (v26)** | Identity and Access Management (IAM) dengan OIDC Authorization Code Flow + PKCE `S256` & RBAC |
| **Git & GitHub** | Sistem kontrol versi, dokumentasi, dan kolaborasi repositori |

---

## 🖥️ Environment Praktikum

```text
OS             : Ubuntu 26.04.1 LTS
Kernel         : Linux 7.0.0-42-generic (x86_64)
Docker Engine  : 29.1.3 (containerd 2.2.2, runc 1.4.0)
Docker Compose : v2.29.2
Git            : 2.53.0
OpenSSL        : 3.5.5
cURL           : 8.18.0
SecurityOptions: apparmor, seccomp (builtin), cgroupns
```

---

## ⚠️ Catatan

Repository ini dibuat untuk keperluan dokumentasi pembelajaran dan praktikum mata kuliah **DevOps / DevSecOps** di PENS. Isi laporan disesuaikan dengan bukti eksekusi aktual pada lingkungan praktikum. Seluruh file rahasia lokal (`.env`, private key TLS `*.key`, secret aktif, `htpasswd`, dan file dump `*.dump`) diproteksi oleh `.gitignore` dan tidak dipublikasikan ke repositori.

---

**Selma Humayra Majah** ([@selmamajah](https://github.com/selmamajah))
