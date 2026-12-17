# Panduan Instalasi & Menjalankan Aplikasi TISA (`portal_infomasi_akademik_rag`)

Panduan ini berisi langkah lengkap untuk melakukan instalasi, konfigurasi, menjalankan aplikasi **TISA (Tanya Informasi Seputar Akademik)** berbasis RAG, hingga menjalankan pengujian otomatis.

---

## 1. Prasyarat Sistem

Sebelum memulai, pastikan perangkat Anda sudah terpasang:

* **Python 3.10 atau versi lebih baru** (disarankan Python 3.10–3.12)
* **Docker Desktop** (harus dalam kondisi aktif / *running*)
* **Git** (untuk melakukan *clone* repositori)
* **Gemini API Key** yang aktif dari Google AI Studio

---

## 2. Clone Repositori & Masuk ke Folder Proyek

Buka Terminal / Command Prompt / PowerShell, lalu jalankan perintah berikut:

```bash
git clone <URL_REPOSITORI_GITHUB_ATAU_GITLAB_ANDA>
cd portal_infomasi_akademik_rag
```

---

## 3. Konfigurasi Environment (`.env`)

1. Salin file template `.env.example` menjadi `.env`:
   * **Windows (Command Prompt / PowerShell):**
     ```bash
     copy .env.example .env
     ```
   * **Mac / Linux:**
     ```bash
     cp .env.example .env
     ```

2. Buka file `.env` menggunakan *text editor*, lalu isi `GEMINI_API_KEY` Anda:
   ```text
   GEMINI_API_KEY=masukkan_api_key_gemini_anda_disini
   QDRANT_URL=http://localhost:6333
   ```

> **Catatan:** Jangan mengunggah file `.env` yang berisi API key asli ke repositori publik.

---

## 4. Menjalankan Qdrant Vector Database (Docker)

1. Pastikan **Docker Desktop** sudah terbuka dan berjalan.
2. Jalankan container Qdrant di latar belakang (*detached mode*):
   ```bash
   docker compose up -d qdrant
   ```
3. Periksa status container:
   ```bash
   docker compose ps
   ```
4. Verifikasi bahwa Qdrant aktif dengan membuka browser dan mengakses:
   * `http://localhost:6333/dashboard`

---

## 5. Membuat Virtual Environment & Instalasi Dependensi Python

1. Buat *virtual environment* (`venv`):
   ```bash
   python -m venv venv
   ```

2. Aktifkan *virtual environment*:
   * **Windows (Command Prompt):**
     ```bash
     venv\Scripts\activate
     ```
   * **Windows (PowerShell):**
     ```powershell
     .\venv\Scripts\Activate.ps1
     ```
   * **Mac / Linux:**
     ```bash
     source venv/bin/activate
     ```

3. Pastikan prompt terminal sudah menampilkan `(venv)`, lalu perbarui `pip` dan instal seluruh pustaka dari `requirements.txt`:
   ```bash
   pip install --upgrade pip
   pip install -r requirements.txt
   ```

---

## 6. Menjalankan Data Ingestion (8 Dokumen Markdown ke Qdrant)

Tahap ini membaca 8 file Markdown pada `data/raw/`, melakukan *hierarchy-aware chunking* (Level 1–3), membuat vektor embedding lokal (*Dense + Sparse BM25*), serta menyimpannya ke koleksi Qdrant.

Pastikan `(venv)` aktif dan Docker Qdrant menyala, lalu jalankan:

```bash
python src/ingest.py
```

Tunggu hingga proses selesai dan muncul log sukses beserta file audit di `data/processed/chunks_audit.json`.

*(Catatan: Pengunduhan model embedding lokal `FastEmbed` pada eksekusi pertama memerlukan koneksi internet dan mungkin memakan waktu beberapa menit).*

---

## 7. Menjalankan Aplikasi Web TISA (Streamlit)

Jalankan antarmuka web **Layanan Chat TISA & Dashboard Analitik** dengan perintah:

```bash
streamlit run src/app.py
```

Secara otomatis browser akan membuka aplikasi di:
* **`http://localhost:8501`**

Jika browser tidak terbuka otomatis, salin dan buka tautan tersebut secara manual.

*(Catatan: Setiap kali Anda mengubah kode di `src/rag_engine.py`, hentikan server dengan `Ctrl + C` lalu jalankan ulang `streamlit run src/app.py` agar cache `@st.cache_resource` memuat ulang instance engine terbaru).*

---

## 8. Menjalankan Pengujian Otomatis & Evaluasi FinOps (Opsional)

Untuk menjalankan 14 skenario pengujian otomatis (`tests/test_dataset.json`) beserta simulasi konsumsi token dan biaya FinOps:

```bash
python tests/evaluate.py
```

Hasil pengujian lengkap akan tersimpan di `tests/evaluation_report.json`.

---

## 9. Menghentikan Aplikasi & Container

1. Untuk menghentikan server **Streamlit**, tekan **`Ctrl + C`** pada terminal yang sedang berjalan.
2. Untuk menghentikan container **Qdrant**, jalankan:
   ```bash
   docker compose stop qdrant
   ```
   *(Atau gunakan `docker compose down` jika ingin menghapus container sekaligus menjaga data tetap tersimpan di volume lokal).*

   
## Struktur Direktori Proyek

```
portal_infomasi_akademik_rag/
├── data/
│   ├── raw/                  # 8 file korpus Markdown resmi
│   ├── processed/            # Audit hasil chunking & metadata (chunks_audit.json)
│   └── analytics.db          # SQLite lokal log interaksi & umpan balik pengguna
├── src/
│   ├── __init__.py
│   ├── ingest.py             # Pipeline chunking hierarki & indexing ke Qdrant
│   ├── rag_engine.py         # Hybrid Search, Reranker, Cache, Router, & Sinonim
│   ├── analytics.py          # Logging interaksi, deteksi topik, & umpan balik SQLite
│   └── app.py                # Antarmuka Web Chat TISA & Dashboard Analitik (Streamlit)
├── tests/
│   ├── test_dataset.json     # 14 skenario pengujian evaluasi
│   ├── evaluate.py           # Skrip evaluasi otomatis & simulasi FinOps
│   └── evaluation_report.json
├── docker-compose.yml        # Konfigurasi container Qdrant Vector Database
├── requirements.txt          # Daftar pustaka Python
├── .env.example              # Template konfigurasi environment (tanpa API key asli)
├── .gitignore
└── README.md