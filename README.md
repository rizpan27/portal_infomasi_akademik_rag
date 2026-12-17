# Portal Informasi Akademik Berbasis RAG (`portal_infomasi_akademik_rag`)

Prototipe aplikasi *helpdesk* akademik berbasis *Retrieval-Augmented Generation* (RAG) dengan **Hierarchical Metadata Filtering**, **Hybrid Vector Search (Dense + Sparse BM25 RRF)**, **Cross-Encoder Reranker**, **Semantic Caching**, dan **Anti-Flood Rate Limiting**.

**Mata Kuliah:** Infrastruktur Teknologi Informasi Generasi Terbaru (BBK7GBB2)  
**Program Studi:** Magister Sistem Informasi, Telkom University  
**Domain & Jalur:** Domain 1 (Data & AI Infrastructure) — Jalur B (Working Prototype Aplikasi)

---

## Struktur Hierarki Korpus (8 Dokumen Markdown)

| Level Hierarki | Cakupan Berlaku | Daftar Dokumen |
| --- | --- | --- |
| **Level 1 — Regulasi Utama** | Universitas (Seluruh Kampus) | `Pedoman Akademik 2026.md` |
| **Level 2 — Regulasi Turunan** | Universitas (Seluruh Kampus) | `PU Pedoman TAK 2025.md`, `Kalender Akademik 2026.md`, `PU kriteria tambahan untuk cumlaude dan summacumlaude.md`, `PU persyaratan kelulusan studi dan luaran tugas akhir.md` |
| **Level 3 — Panduan Operasional Lokal** | Kampus Purwokerto | `01_Jadwal_Sidang_dan_Yudisium_Ganjil_2026-2027.md`, `02_Panduan_Pendaftaran_Sidang_Tugas_Akhir.md`, `03_Panduan_Pendaftaran_Yudisium.md` |

---

## Panduan Instalasi & Menjalankan Aplikasi

1. **Konfigurasi Environment:**
   Salin `.env.example` menjadi `.env` lalu isi `GEMINI_API_KEY`.
2. **Jalankan Qdrant Vector Database (Docker):**
   ```bash
   docker compose up -d qdrant