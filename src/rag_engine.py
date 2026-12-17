import os
import re
import time
import uuid
from typing import List, Dict, Optional
from dotenv import load_dotenv
from fastembed import TextEmbedding, SparseTextEmbedding
from fastembed.rerank.cross_encoder import TextCrossEncoder
from qdrant_client import QdrantClient, models
from google import genai
from google.genai import types

# Memuat konfigurasi dari file .env
load_dotenv()

COLLECTION_NAME = "telkom_academic_rules"
CACHE_COLLECTION_NAME = "academic_semantic_cache"
QDRANT_URL = os.getenv("QDRANT_URL", "http://localhost:6333")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

# Model Embedding, Reranker, dan LLM
DENSE_MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
SPARSE_MODEL_NAME = "Qdrant/bm25"
RERANKER_MODEL_NAME = "BAAI/bge-reranker-base"
DENSE_VECTOR_SIZE = 384
LLM_MODEL_NAME = "gemini-3.5-flash-lite"

# Ambang kemiripan diturunkan sedikit ke 0.88 agar sinonim singkat (misal: biaya vs tarif cuti) cocok di cache
CACHE_SIMILARITY_THRESHOLD = 0.88


class AcademicRAGEngine:
    def __init__(self):
        if not GEMINI_API_KEY or GEMINI_API_KEY == "TEMPEL_API_KEY_GEMINI_ANDA_DISINI":
            raise ValueError("GEMINI_API_KEY belum diisi dengan benar di file .env!")

        self.qdrant = QdrantClient(url=QDRANT_URL, check_compatibility=False)
        self.dense_model = TextEmbedding(model_name=DENSE_MODEL_NAME)
        self.sparse_model = SparseTextEmbedding(model_name=SPARSE_MODEL_NAME)
        self.reranker = TextCrossEncoder(model_name=RERANKER_MODEL_NAME)
        self.genai_client = genai.Client(api_key=GEMINI_API_KEY)

        self._ensure_cache_collection()

    def _ensure_cache_collection(self):
        """Memastikan koleksi Semantic Cache tersedia di Qdrant."""
        if not self.qdrant.collection_exists(CACHE_COLLECTION_NAME):
            self.qdrant.create_collection(
                collection_name=CACHE_COLLECTION_NAME,
                vectors_config=models.VectorParams(
                    size=DENSE_VECTOR_SIZE,
                    distance=models.Distance.COSINE
                )
            )

    def clear_semantic_cache(self):
        """Menghapus dan membuat ulang koleksi Semantic Cache."""
        if self.qdrant.collection_exists(CACHE_COLLECTION_NAME):
            self.qdrant.delete_collection(CACHE_COLLECTION_NAME)
        self._ensure_cache_collection()

    def _normalize_query(self, query: str) -> str:
        """
        Memperkaya sinonim umum mahasiswa agar selaras dengan istilah baku Pedoman Akademik
        (mengatasi vocabulary mismatch dengan 0 token LLM, tanpa duplikasi kata).
        """
        expanded = query

        # 1. Penggantian in-place agar frasa tetap natural untuk BM25 & Cross-Encoder Reranker
        if re.search(r"\btarif\b", expanded, flags=re.IGNORECASE) and not re.search(r"\bbiaya\b", expanded, flags=re.IGNORECASE):
            expanded = re.sub(r"\btarif\b", lambda m: f"{m.group(0)} biaya", expanded, flags=re.IGNORECASE)
        elif re.search(r"\bbiaya\b", expanded, flags=re.IGNORECASE) and not re.search(r"\btarif\b", expanded, flags=re.IGNORECASE):
            expanded = re.sub(r"\bbiaya\b", lambda m: f"{m.group(0)} tarif", expanded, flags=re.IGNORECASE)

        if re.search(r"\b(?:ongkos|bayaran)\b", expanded, flags=re.IGNORECASE) and not re.search(r"\bbiaya\b", expanded, flags=re.IGNORECASE):
            expanded = re.sub(r"\b(?:ongkos|bayaran)\b", lambda m: f"{m.group(0)} biaya", expanded, flags=re.IGNORECASE)

        if re.search(r"\bsidang\s+ta\b", expanded, flags=re.IGNORECASE):
            if not re.search(r"\btugas\s+akhir\b", expanded, flags=re.IGNORECASE):
                expanded = re.sub(r"\bsidang\s+ta\b", "sidang tugas akhir", expanded, flags=re.IGNORECASE)
        elif re.search(r"\bta\b", expanded, flags=re.IGNORECASE) and not re.search(r"\btugas\s+akhir\b", expanded, flags=re.IGNORECASE):
            expanded = re.sub(r"\bta\b", "tugas akhir", expanded, flags=re.IGNORECASE)

        # 2. Ekspansi konsep akademik (hanya tambahkan kata yang belum ada di kueri)
        concept_synonyms = [
            (r"\b(?:do|drop\s*out|keluar)\b", ["mengundurkan", "diri", "pemutusan", "studi"]),
            (r"\b(?:sks\s+maksimal|maksimum\s+sks|kuota\s+sks)\b", ["beban", "belajar", "maksimum"]),
            (r"\b(?:mangkir|tidak\s+daftar)\b", ["nonaktif", "registrasi"]),
            (r"\b(?:nilai\s+minimal|batas\s+lulus)\b", ["nilai", "huruf", "terendah", "lulus"]),
            (r"\b(?:toefl|skor\s+bahasa)\b", ["eprt", "kecakapan", "bahasa", "asing"]),
            (r"\bktm\b", ["kartu", "tanda", "mahasiswa"]),
            (r"\bprs\b", ["perubahan", "rencana", "studi"]),
        ]

        lowered = expanded.lower()
        extra_tokens: List[str] = []
        seen_extra = set()
        for pattern, terms in concept_synonyms:
            if re.search(pattern, expanded, flags=re.IGNORECASE):
                for term in terms:
                    if not re.search(rf"\b{re.escape(term)}\b", lowered) and term not in seen_extra:
                        extra_tokens.append(term)
                        seen_extra.add(term)

        if extra_tokens:
            expanded = f"{expanded} {' '.join(extra_tokens)}"

        return expanded

    def _split_multi_intent(self, query: str) -> List[str]:
        """
        Rule-based Multi-Intent Splitter (0 token LLM).
        Tahap A: Memecah berdasarkan pemisah eksplisit (?, baris baru, atau daftar bernomor).
        Tahap B: Memecah konjungsi dua pertanyaan ('dan'/'serta' + kata tanya).
        Maksimal 4 sub-kueri agar latensi CPU reranker dan token tetap terkendali.
        """
        # Tahap A: Pemisah eksplisit (?, newline, atau daftar bernomor 1. / 1))
        raw_parts = re.split(r"\?|\n|(?:^|\n)\s*\d+[\.\)]\s*", query.strip())
        stage_a_parts: List[str] = []
        for part in raw_parts:
            cleaned = re.sub(r"^\s*\d+[\.\)]\s*", "", part).strip(" \t\r\n?.;,-")
            if len(cleaned.split()) >= 3:
                stage_a_parts.append(cleaned)

        if not stage_a_parts:
            return [query]

        # Tahap B: Pecah konjungsi pertanyaan di dalam masing-masing bagian Tahap A
        conj_pattern = r"\s+(?:dan|serta)\s+(?=kapan|bagaimana|berapa|apa|siapa|di\s*mana)\b"
        sub_queries: List[str] = []
        for part in stage_a_parts:
            conj_parts = [p.strip() for p in re.split(conj_pattern, part, flags=re.IGNORECASE)]
            if len(conj_parts) > 1 and all(len(p.split()) >= 3 for p in conj_parts):
                sub_queries.extend(conj_parts)
            else:
                sub_queries.append(part)

        sub_queries = sub_queries[:4]
        if len(sub_queries) <= 1:
            return [query]
        return sub_queries

    def check_tier2_escalation(self, query: str) -> Optional[str]:
        """
        Router Tier-2: Mendeteksi permintaan eksekusi layanan administratif personal
        yang membutuhkan verifikasi staf (bukan pertanyaan aturan/panduan prosedur).
        """
        q_lower = query.lower()
        tier2_keywords = [
            "cetak surat", "buatkan surat", "surat keterangan aktif",
            "legalisir", "tanda tangan dekan", "tanda tangan kaprodi",
            "tanda tangan direktur", "revisi nilai manual",
            "ubah data mahasiswa", "minta surat", "pengesahan berkas"
        ]
        if any(kw in q_lower for kw in tier2_keywords):
            return (
                "### Layanan Administratif Terdeteksi (Eskalasi Tier-2)\n\n"
                "Permintaan Anda berkaitan dengan **penerbitan dokumen resmi, legalisir, atau otorisasi administratif personal** "
                "yang memerlukan verifikasi langsung oleh staf Unit Layanan Akademik.\n\n"
                "**Langkah Tindak Lanjut:**\n"
                "1. Siapkan NIM, nama lengkap, dan dokumen pendukung terkait.\n"
                "2. Ajukan permohonan melalui loket **Unit Layanan Akademik** atau portal layanan mahasiswa resmi.\n"
                "3. Jika Anda ingin menanyakan **aturan, jadwal, atau panduan pendaftaran** (misalnya: *jadwal sidang/yudisium Purwokerto* atau *syarat cuti*), silakan ajukan pertanyaan spesifik Anda."
            )
        return None

    def _search_semantic_cache(
        self,
        query_vec: List[float],
        scope_filter: str
    ) -> Optional[Dict]:
        """Mencari jawaban tersimpan di Semantic Cache berdasarkan kemiripan vektor."""
        try:
            cache_results = self.qdrant.query_points(
                collection_name=CACHE_COLLECTION_NAME,
                query=query_vec,
                query_filter=models.Filter(
                    must=[
                        models.FieldCondition(
                            key="scope_filter",
                            match=models.MatchValue(value=scope_filter)
                        )
                    ]
                ),
                limit=1,
                with_payload=True
            )
            if cache_results.points:
                top_hit = cache_results.points[0]
                if top_hit.score >= CACHE_SIMILARITY_THRESHOLD:
                    payload = top_hit.payload or {}
                    return {
                        "answer": payload.get("answer", ""),
                        "sources": payload.get("sources", []),
                        "cache_score": round(top_hit.score, 4)
                    }
        except Exception:
            pass
        return None

    def _save_to_semantic_cache(
        self,
        query: str,
        query_vec: List[float],
        scope_filter: str,
        answer: str,
        sources: List[Dict]
    ):
        """Menyimpan pasangan kueri-jawaban valid ke dalam Semantic Cache."""
        try:
            self.qdrant.upsert(
                collection_name=CACHE_COLLECTION_NAME,
                points=[
                    models.PointStruct(
                        id=str(uuid.uuid4()),
                        vector=query_vec,
                        payload={
                            "query": query,
                            "scope_filter": scope_filter,
                            "answer": answer,
                            "sources": sources
                        }
                    )
                ]
            )
        except Exception:
            pass

    def _retrieve_single(
        self,
        query: str,
        dense_vec: List[float],
        rrf_limit: int,
        prefetch_limit: int,
        top_k: int,
        query_filter: Optional[models.Filter]
    ) -> List[Dict]:
        """Menjalankan Hybrid Search (RRF) dan Cross-Encoder Reranking untuk satu kueri."""
        sparse_raw = list(self.sparse_model.embed([query]))[0]
        sparse_vec = models.SparseVector(
            indices=sparse_raw.indices.tolist(),
            values=sparse_raw.values.tolist()
        )

        # 1. Tahap Candidate Retrieval (Hybrid Search RRF)
        results = self.qdrant.query_points(
            collection_name=COLLECTION_NAME,
            prefetch=[
                models.Prefetch(
                    query=dense_vec,
                    using="dense",
                    limit=prefetch_limit,
                    filter=query_filter
                ),
                models.Prefetch(
                    query=sparse_vec,
                    using="sparse",
                    limit=prefetch_limit,
                    filter=query_filter
                ),
            ],
            query=models.FusionQuery(fusion=models.Fusion.RRF),
            limit=rrf_limit,
            with_payload=True
        )

        if not results.points:
            return []

        candidates = []
        candidate_texts = []
        for point in results.points:
            payload = point.payload or {}
            txt = payload.get("text", "")
            candidates.append({
                "id": point.id,
                "rrf_score": round(point.score, 4),
                "text": txt,
                "source_document": payload.get("source_document", "Tidak diketahui"),
                "hierarchy_level": payload.get("hierarchy_level", "-"),
                "campus_scope": payload.get("campus_scope", "-"),
                "chapter": payload.get("chapter", "-"),
                "article": payload.get("article", "-")
            })
            candidate_texts.append(txt)

        # 2. Tahap Cross-Encoder Reranking
        rerank_scores = list(self.reranker.rerank(query, candidate_texts))
        for idx, score in enumerate(rerank_scores):
            candidates[idx]["score"] = round(float(score), 4)

        candidates.sort(key=lambda x: x["score"], reverse=True)
        return candidates[:top_k]

    def retrieve(
        self,
        query: str,
        dense_vec: List[float],
        top_k: int = 5,
        scope_filter: str = "Semua Cakupan"
    ) -> List[Dict]:
        """
        Hybrid Search (Dense + Sparse BM25 via RRF) disertai Metadata Scope Filtering,
        Multi-Intent Splitting, dan Cross-Encoder Reranking.
        """
        query_filter = None
        if scope_filter and scope_filter != "Semua Cakupan":
            query_filter = models.Filter(
                must=[
                    models.FieldCondition(
                        key="campus_scope",
                        match=models.MatchValue(value=scope_filter)
                    )
                ]
            )

        sub_queries = self._split_multi_intent(query)

        if len(sub_queries) > 1:
            normalized_subs = [self._normalize_query(sq) for sq in sub_queries]
            if len(normalized_subs) == 2:
                per_query_top_k = 3
                max_combined = 6
            else:
                per_query_top_k = 2
                max_combined = 8

            sub_vecs = [v.tolist() for v in self.dense_model.embed(normalized_subs)]
            combined: List[Dict] = []
            seen_ids = set()

            for sub_q, sub_vec in zip(normalized_subs, sub_vecs):
                sub_hits = self._retrieve_single(
                    query=sub_q,
                    dense_vec=sub_vec,
                    rrf_limit=8,
                    prefetch_limit=15,
                    top_k=per_query_top_k,
                    query_filter=query_filter
                )
                for hit in sub_hits:
                    if hit["id"] not in seen_ids:
                        seen_ids.add(hit["id"])
                        combined.append(hit)
                        if len(combined) >= max_combined:
                            return combined

            return combined

        return self._retrieve_single(
            query=query,
            dense_vec=dense_vec,
            rrf_limit=12,
            prefetch_limit=15,
            top_k=top_k,
            query_filter=query_filter
        )

    def ask(
        self,
        query: str,
        top_k: int = 5,
        scope_filter: str = "Semua Cakupan"
    ) -> Dict:
        """
        Alur RAG end-to-end dengan Tier-2 Router, Query Normalization, Semantic Cache,
        Hybrid Reranking, dan Hierarchy-Aware Guardrails.
        """
        start_time = time.perf_counter()
        raw_query = query
        active_scope = scope_filter or "Semua Cakupan"

        # 1. Cek Eskalasi Layanan Administratif Tier-2 (menggunakan kueri asli)
        escalation_msg = self.check_tier2_escalation(raw_query)
        if escalation_msg:
            latency = round(time.perf_counter() - start_time, 3)
            return {
                "answer": escalation_msg,
                "sources": [],
                "is_escalated": True,
                "is_cache_hit": False,
                "latency_sec": latency,
                "input_tokens": 0,
                "output_tokens": 0
            }

        # 2. Normalisasi/Ekspansi sinonim kueri untuk pencarian & cache
        search_query = self._normalize_query(raw_query)

        # 3. Hitung Dense Embedding dari kueri yang sudah dinormalisasi & cek Semantic Cache
        query_vec = list(self.dense_model.embed([search_query]))[0].tolist()
        cached_hit = self._search_semantic_cache(query_vec, active_scope)
        if cached_hit:
            latency = round(time.perf_counter() - start_time, 3)
            return {
                "answer": cached_hit["answer"],
                "sources": cached_hit["sources"],
                "is_escalated": False,
                "is_cache_hit": True,
                "latency_sec": latency,
                "input_tokens": 0,
                "output_tokens": 0
            }

        # 4. Cache Miss -> Lakukan Hybrid Retrieval + Cross-Encoder Reranking
        chunks = self.retrieve(
            query=search_query,
            dense_vec=query_vec,
            top_k=top_k,
            scope_filter=active_scope
        )

        if not chunks:
            latency = round(time.perf_counter() - start_time, 3)
            return {
                "answer": "Maaf, tidak ditemukan potongan regulasi yang relevan di dalam basis data akademik.",
                "sources": [],
                "is_escalated": False,
                "is_cache_hit": False,
                "latency_sec": latency,
                "input_tokens": 0,
                "output_tokens": 0
            }

        # 5. Susun konteks terstruktur lengkap dengan Hierarki & Scope Wilayah
        context_blocks = []
        for idx, c in enumerate(chunks, 1):
            block = (
                f"[Sumber {idx}]\n"
                f"Dokumen: {c['source_document']}\n"
                f"Hierarki: {c['hierarchy_level']} | Berlaku untuk: {c['campus_scope']}\n"
                f"Bab/Kelompok: {c['chapter']} | Pasal/Bagian: {c['article']}\n"
                f"Isi Ketentuan:\n{c['text']}\n"
            )
            context_blocks.append(block)
        formatted_context = "\n---\n".join(context_blocks)

        system_instruction = (
            "Anda adalah Asisten Layanan Informasi Akademik Universitas Telkom. "
            "Tugas Anda menjawab pertanyaan mahasiswa dan dosen secara akurat, ringkas, dan terstruktur.\n\n"
            "HIERARKI REGULASI KORPUS:\n"
            "- Level 1 (Regulasi Utama): Pedoman Akademik 2026 (berlaku seluruh kampus Telkom University).\n"
            "- Level 2 (Regulasi Turunan): Peraturan Universitas (TAK, Cum Laude, Luaran TA) & Kalender Akademik (berlaku seluruh kampus).\n"
            "- Level 3 (Panduan Operasional Lokal): Dokumen 01, 02, 03 (jadwal & panduan teknis pendaftaran sidang/yudisium khusus Direktorat Kampus Purwokerto).\n\n"
            "ATURAN WAJIB (GUARDRAILS):\n"
            "1. Jawab HANYA berdasarkan potongan konteks dokumen regulasi yang diberikan.\n"
            "2. DILARANG mengarang angka, tanggal, syarat, atau pasal yang tidak tertulis di konteks.\n"
            "3. Jika menjelaskan ketentuan dari dokumen Level 3 (Kampus Purwokerto), sebutkan secara eksplisit bahwa ketentuan/jadwal tersebut berlaku khusus untuk lingkup Kampus Purwokerto.\n"
            "4. Setiap poin jawaban WAJIB menyertakan sitasi eksplisit (Nama Dokumen dan Pasal/Bagian).\n"
            "5. Jika informasi yang ditanyakan tidak ditemukan di dalam konteks, katakan dengan jujur: "
            "'Maaf, informasi tersebut tidak ditemukan dalam dokumen Pedoman Akademik maupun dokumen turunan yang tersedia.' "
            "dan sarankan pengguna menghubungi staf Unit Layanan Akademik."
        )

        # Prompt ke LLM tetap menggunakan pertanyaan asli pengguna agar jawaban natural
        user_prompt = (
            f"KONTEKS REGULASI AKADEMIK:\n{formatted_context}\n\n"
            f"PERTANYAAN PENGGUNA:\n{query}\n\n"
            "Berikan jawaban yang jelas, gunakan poin-poin terstruktur, "
            "dan sertakan rujukan dokumen serta pasalnya."
        )

        # 6. Panggil Gemini API untuk menyusun jawaban
        response = self.genai_client.models.generate_content(
            model=LLM_MODEL_NAME,
            contents=user_prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                temperature=0.1,
            )
        )

        answer_text = response.text
        latency = round(time.perf_counter() - start_time, 3)
        usage = response.usage_metadata
        input_tokens = getattr(usage, "prompt_token_count", 0) or 0
        output_tokens = getattr(usage, "candidates_token_count", 0) or 0

        # 7. Simpan ke Semantic Cache jika bukan jawaban penolakan out-of-scope
        if "tidak ditemukan dalam dokumen pedoman akademik" not in answer_text.lower():
            self._save_to_semantic_cache(
                query=query,
                query_vec=query_vec,
                scope_filter=active_scope,
                answer=answer_text,
                sources=chunks
            )

        return {
            "answer": answer_text,
            "sources": chunks,
            "is_escalated": False,
            "is_cache_hit": False,
            "latency_sec": latency,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens
        }