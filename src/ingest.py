import os
import re
import json
import uuid
from pathlib import Path
from typing import List, Dict, Tuple
from dotenv import load_dotenv
from fastembed import TextEmbedding, SparseTextEmbedding
from qdrant_client import QdrantClient, models

# Memuat konfigurasi dari file .env
load_dotenv()

# Konfigurasi Folder & Database Qdrant
RAW_DATA_DIR = Path("data/raw")
PROCESSED_DATA_DIR = Path("data/processed")
COLLECTION_NAME = "telkom_academic_rules"
QDRANT_URL = os.getenv("QDRANT_URL", "http://localhost:6333")

# Model Embedding Multilingual (384 dimensi) + BM25
DENSE_MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
SPARSE_MODEL_NAME = "Qdrant/bm25"
DENSE_VECTOR_SIZE = 384


def classify_document_hierarchy(filename: str) -> Tuple[str, str]:
    """
    Mengklasifikasikan hierarki regulasi dan cakupan wilayah (scope) berdasarkan nama file:
    - Level 1: Pedoman Akademik 2026.md -> Universitas (Seluruh Kampus)
    - Level 2: PU ... & Kalender Akademik -> Universitas (Seluruh Kampus)
    - Level 3: 01_..., 02_..., 03_... -> Kampus Purwokerto
    """
    lower_name = filename.lower()

    if lower_name.startswith(("01_", "02_", "03_")) or "purwokerto" in lower_name:
        return "Level 3 - Panduan Operasional Lokal", "Kampus Purwokerto"

    if "pedoman akademik" in lower_name:
        return "Level 1 - Regulasi Utama", "Universitas (Seluruh Kampus)"

    return "Level 2 - Regulasi Turunan", "Universitas (Seluruh Kampus)"


def compress_markdown_tables(text: str) -> str:
    """
    Menghapus spasi padding ekstra di dalam sel tabel Markdown (|  A  |  B  | -> |A|B|)
    untuk menghemat token tanpa mengubah isi tabel.
    """
    compressed_lines = []
    for line in text.split("\n"):
        stripped = line.strip()
        if stripped.startswith("|") and stripped.endswith("|"):
            cells = [cell.strip() for cell in stripped.split("|")[1:-1]]
            compressed_lines.append("|" + "|".join(cells) + "|")
        else:
            compressed_lines.append(line)
    return "\n".join(compressed_lines)


def clean_markdown_text(text: str) -> str:
    """Normalisasi line break, spasi berlebih, dan kompresi tabel Markdown."""
    text = re.sub(r'\r\n|\r', '\n', text)
    text = compress_markdown_tables(text)
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()


def sub_chunk_by_headings(
    text: str,
    source_filename: str,
    hierarchy_level: str,
    campus_scope: str,
    default_chapter: str,
    max_chars: int = 1200,
    overlap: int = 150
) -> List[Dict]:
    """
    Memecah dokumen non-pasal berdasarkan heading Markdown (#, ##, ###)
    dengan batas maksimal max_chars agar tidak terbentuk chunk raksasa.
    """
    chunks = []
    # Pisahkan berdasarkan heading Markdown di awal baris
    heading_pattern = re.compile(r'(?=\n#{1,4}\s+)')
    sections = heading_pattern.split(text)

    for sec in sections:
        sec = sec.strip()
        if not sec:
            continue

        lines = sec.split("\n")
        first_line = lines[0].strip()
        if first_line.startswith("#"):
            section_title = re.sub(r'^#+\s*', '', first_line).strip()
        else:
            section_title = default_chapter

        # Jika bagian ini muat dalam batas max_chars, simpan langsung
        if len(sec) <= max_chars:
            chunks.append({
                "id": str(uuid.uuid4()),
                "text": sec,
                "metadata": {
                    "source_document": source_filename,
                    "hierarchy_level": hierarchy_level,
                    "campus_scope": campus_scope,
                    "chapter": default_chapter,
                    "article": section_title[:100]
                }
            })
        else:
            # Sub-chunking jika melebihi max_chars (misal tabel panjang di Kalender Akademik)
            table_header = []
            for ln in lines[:4]:
                if ln.strip().startswith("|"):
                    table_header.append(ln.strip())

            part_idx = 1
            step = max_chars - overlap
            for i in range(0, len(sec), step):
                segment = sec[i:i + max_chars].strip()
                if len(segment) < 40:
                    continue
                # Pertahankan header tabel pada lanjutan chunk tabel
                if i > 0 and len(table_header) >= 2 and not segment.startswith("|---"):
                    segment = "\n".join(table_header[:2]) + "\n" + segment

                chunks.append({
                    "id": str(uuid.uuid4()),
                    "text": segment,
                    "metadata": {
                        "source_document": source_filename,
                        "hierarchy_level": hierarchy_level,
                        "campus_scope": campus_scope,
                        "chapter": default_chapter,
                        "article": f"{section_title[:80]} (Bagian {part_idx})"
                    }
                })
                part_idx += 1

    return chunks


def parse_markdown_file(md_path: Path) -> List[Dict]:
    """
    Memecah file Markdown sesuai karakter strukturnya:
    - Dokumen berformat Pasal (Pedoman Akademik): dipecah tepat pada awal baris Pasal.
    - Dokumen Turunan & Panduan Lokal: dipecah berdasarkan struktur Heading & Sub-chunking.
    """
    raw_text = md_path.read_text(encoding="utf-8")
    text = clean_markdown_text(raw_text)
    source_filename = md_path.name
    hierarchy_level, campus_scope = classify_document_hierarchy(source_filename)

    # Regex ketat: hanya memotong jika 'Pasal <angka>' berada di awal baris (bukan rujukan silang)
    pasal_pattern = re.compile(r'(?m)^(?=(?:\*\*|#+\s*)?Pasal\s+\d+\b)', re.IGNORECASE)
    bab_pattern = re.compile(r'(?m)^((?:\*\*|#+\s*)?BAB\s+[IVXLCDM]+[^\n]*)', re.IGNORECASE)

    raw_sections = pasal_pattern.split(text)

    if len(raw_sections) > 3:
        chunks = []
        current_bab = "Ketentuan Umum / Pembukaan"
        for section in raw_sections:
            section = section.strip()
            if not section:
                continue

            bab_matches = bab_pattern.findall(section)
            if bab_matches:
                current_bab = re.sub(r'[*#]+', '', bab_matches[-1]).strip()

            first_line = re.sub(r'[*#]+', '', section.split('\n')[0]).strip()
            article_match = re.match(r'(Pasal\s+\d+)', first_line, re.IGNORECASE)
            article_label = article_match.group(1) if article_match else "Pembukaan / Konsiderans"

            chunks.append({
                "id": str(uuid.uuid4()),
                "text": section,
                "metadata": {
                    "source_document": source_filename,
                    "hierarchy_level": hierarchy_level,
                    "campus_scope": campus_scope,
                    "chapter": current_bab,
                    "article": article_label
                }
            })
        return chunks

    # Untuk dokumen Level 2 (Turunan) dan Level 3 (Panduan Lokal Purwokerto)
    default_chapter = (
        "Panduan Operasional Kampus Purwokerto"
        if campus_scope == "Kampus Purwokerto"
        else "Ketentuan Pelaksana Universitas"
    )
    return sub_chunk_by_headings(
        text=text,
        source_filename=source_filename,
        hierarchy_level=hierarchy_level,
        campus_scope=campus_scope,
        default_chapter=default_chapter
    )


def init_qdrant_collection(client: QdrantClient):
    """Membuat ulang koleksi utama di Qdrant dengan skema Hybrid Search (Dense + Sparse)."""
    if client.collection_exists(COLLECTION_NAME):
        print(f"[INFO] Menghapus koleksi lama '{COLLECTION_NAME}' untuk re-indexing bersih...")
        client.delete_collection(COLLECTION_NAME)

    client.create_collection(
        collection_name=COLLECTION_NAME,
        vectors_config={
            "dense": models.VectorParams(
                size=DENSE_VECTOR_SIZE,
                distance=models.Distance.COSINE
            )
        },
        sparse_vectors_config={
            "sparse": models.SparseVectorParams(
                modifier=models.Modifier.IDF
            )
        }
    )
    print(f"[OK] Koleksi '{COLLECTION_NAME}' berhasil dibuat.")


def main():
    PROCESSED_DATA_DIR.mkdir(parents=True, exist_ok=True)
    md_files = sorted(RAW_DATA_DIR.glob("*.md"))

    if not md_files:
        print(f"[WARNING] Tidak ada file .md di '{RAW_DATA_DIR}'. Pastikan 8 file Markdown sudah dimasukkan.")
        return

    all_chunks = []
    for md_path in md_files:
        doc_chunks = parse_markdown_file(md_path)
        level, scope = classify_document_hierarchy(md_path.name)
        print(f"[PROCESS] {md_path.name}")
        print(f"          Hierarki: {level} | Scope: {scope} -> {len(doc_chunks)} chunks")
        all_chunks.extend(doc_chunks)

    # Simpan audit JSON untuk verifikasi kualitas chunking & metadata
    audit_file = PROCESSED_DATA_DIR / "chunks_audit.json"
    with open(audit_file, "w", encoding="utf-8") as f:
        json.dump(all_chunks, f, ensure_ascii=False, indent=2)
    print(f"\n[OK] File audit chunking disimpan di: {audit_file}")

    # Hubungkan ke Qdrant & Indeks Data
    print(f"[PROCESS] Menghubungkan ke Qdrant di {QDRANT_URL}...")
    client = QdrantClient(url=QDRANT_URL, check_compatibility=False)
    init_qdrant_collection(client)

    print("[PROCESS] Memuat model Dense & Sparse Embedding...")
    dense_model = TextEmbedding(model_name=DENSE_MODEL_NAME)
    sparse_model = SparseTextEmbedding(model_name=SPARSE_MODEL_NAME)

    texts_raw = [c["text"] for c in all_chunks]
    print(f"[PROCESS] Menghitung vektor untuk {len(all_chunks)} potongan teks...")
    dense_embeddings = list(dense_model.embed(texts_raw))
    sparse_embeddings = list(sparse_model.embed(texts_raw))

    points = []
    for idx, chunk in enumerate(all_chunks):
        sparse_vec = sparse_embeddings[idx]
        points.append(
            models.PointStruct(
                id=chunk["id"],
                vector={
                    "dense": dense_embeddings[idx].tolist(),
                    "sparse": models.SparseVector(
                        indices=sparse_vec.indices.tolist(),
                        values=sparse_vec.values.tolist()
                    )
                },
                payload={
                    "text": chunk["text"],
                    **chunk["metadata"]
                }
            )
        )

    batch_size = 50
    for i in range(0, len(points), batch_size):
        client.upsert(
            collection_name=COLLECTION_NAME,
            points=points[i:i + batch_size]
        )

    print(f"[SUCCESS] Selesai! Seluruh {len(points)} chunks dari {len(md_files)} dokumen berhasil diindeks ke Qdrant.")


if __name__ == "__main__":
    main()