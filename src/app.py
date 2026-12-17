import html
import time
import streamlit as st
from qdrant_client import QdrantClient
from rag_engine import (
    AcademicRAGEngine,
    COLLECTION_NAME,
    CACHE_COLLECTION_NAME,
    QDRANT_URL
)

st.set_page_config(
    page_title="Tanya Akademik — Telkom University Purwokerto",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Konfigurasi Rate Limiting (Anti-Flood)
COOLDOWN_SECONDS = 5
MAX_MESSAGES_PER_MINUTE = 5

WELCOME_MESSAGE = {
    "role": "assistant",
    "content": (
        "Halo! Selamat datang di layanan **Tanya Informasi Seputar Akademik** "
        "Telkom University Purwokerto.\n\n"
        "Silakan ajukan pertanyaan Anda seputar aturan perkuliahan, TAK, ketentuan kelulusan, "
        "maupun jadwal dan panduan sidang/yudisium—atau pilih salah satu contoh pertanyaan di bawah."
    ),
    "meta": None
}

QUICK_QUESTIONS = [
    "Berapa syarat minimal poin TAK untuk lulus?",
    "Bagaimana ketentuan predikat Cum Laude?",
    "Kapan jadwal sidang & yudisium semester ganjil?",
    "Apa saja syarat pendaftaran sidang Tugas Akhir?"
]

# --- CUSTOM CSS: TEMA MERAH TELKOM UNIVERSITY ---
st.markdown(
    """
    <style>
    /* Variabel warna Telkom University */
    :root {
        --telkom-red: #C8102E;
        --telkom-red-bright: #E31E24;
        --telkom-red-dark: #9B0D18;
        --telkom-red-soft: #FFF5F5;
        --telkom-border: #F3D1D5;
        --text-main: #1F2937;
        --text-muted: #6B7280;
    }

    /* Merapikan padding atas halaman utama */
    .block-container {
        padding-top: 1.5rem;
        padding-bottom: 2rem;
        max-width: 1080px;
    }

    /* Hero Header Merah Telkom University */
    .telkom-hero {
        background: linear-gradient(135deg, #9B0D18 0%, #C8102E 55%, #E31E24 100%);
        color: #FFFFFF;
        padding: 1.4rem 1.75rem;
        border-radius: 14px;
        margin-bottom: 0.9rem;
        box-shadow: 0 6px 20px rgba(200, 16, 46, 0.18);
    }
    .telkom-hero-badge {
        display: inline-block;
        background: rgba(255, 255, 255, 0.18);
        border: 1px solid rgba(255, 255, 255, 0.28);
        color: #FFFFFF;
        font-size: 0.75rem;
        font-weight: 600;
        letter-spacing: 0.04em;
        padding: 0.22rem 0.65rem;
        border-radius: 999px;
        margin-bottom: 0.55rem;
        text-transform: uppercase;
    }
    .telkom-hero h1 {
        margin: 0;
        font-size: 1.65rem;
        font-weight: 700;
        line-height: 1.25;
        color: #FFFFFF;
    }
    .telkom-hero p {
        margin: 0.4rem 0 0 0;
        font-size: 0.94rem;
        line-height: 1.5;
        color: rgba(255, 255, 255, 0.92);
    }

    /* Banner Catatan Ringkas */
    .telkom-notice {
        background-color: #FFF5F5;
        border: 1px solid #F5C6CB;
        border-left: 4px solid #C8102E;
        border-radius: 8px;
        padding: 0.65rem 1rem;
        font-size: 0.85rem;
        color: #4B1D24;
        margin-bottom: 1.1rem;
        line-height: 1.45;
    }

    /* Brand Card di Sidebar */
    .sidebar-brand {
        background: linear-gradient(135deg, #9B0D18 0%, #C8102E 100%);
        color: #FFFFFF;
        padding: 1rem 1.05rem;
        border-radius: 12px;
        margin-bottom: 1rem;
        box-shadow: 0 4px 12px rgba(200, 16, 46, 0.15);
    }
    .sidebar-brand-title {
        font-size: 1.05rem;
        font-weight: 700;
        margin: 0;
        color: #FFFFFF;
    }
    .sidebar-brand-sub {
        font-size: 0.8rem;
        margin: 0.2rem 0 0 0;
        color: rgba(255, 255, 255, 0.88);
    }

    /* Status Pill di Sidebar */
    .status-pill {
        display: inline-flex;
        align-items: center;
        gap: 0.45rem;
        padding: 0.35rem 0.75rem;
        border-radius: 999px;
        font-size: 0.82rem;
        font-weight: 600;
        margin-bottom: 0.4rem;
    }
    .status-ok {
        background-color: #ECFDF5;
        color: #065F46;
        border: 1px solid #A7F3D0;
    }
    .status-err {
        background-color: #FEF2F2;
        color: #991B1B;
        border: 1px solid #FECACA;
    }

    /* Kartu Rujukan Sumber */
    .source-card {
        background-color: #FAFAFA;
        border: 1px solid #E5E7EB;
        border-left: 3px solid #C8102E;
        border-radius: 8px;
        padding: 0.75rem 0.95rem;
        margin-bottom: 0.65rem;
    }
    .source-title {
        font-weight: 600;
        font-size: 0.88rem;
        color: #111827;
        margin-bottom: 0.25rem;
    }
    .source-tags {
        font-size: 0.76rem;
        color: #9B0D18;
        margin-bottom: 0.4rem;
    }
    .source-tag {
        display: inline-block;
        background: #FFF0F1;
        border: 1px solid #F5C6CB;
        color: #9B0D18;
        padding: 0.1rem 0.45rem;
        border-radius: 999px;
        margin-right: 0.3rem;
        font-weight: 500;
    }
    .source-excerpt {
        font-size: 0.82rem;
        color: #374151;
        white-space: pre-wrap;
        line-height: 1.45;
        background: #FFFFFF;
        border: 1px solid #F3F4F6;
        border-radius: 6px;
        padding: 0.55rem 0.7rem;
    }

    /* Tombol Pertanyaan Cepat & Aksi */
    div[data-testid="stButton"] > button {
        border-radius: 10px;
        border: 1px solid #F0D0D4;
        transition: all 0.18s ease;
    }
    div[data-testid="stButton"] > button:hover {
        border-color: #C8102E;
        color: #C8102E;
        background-color: #FFF5F5;
    }

    /* Chat Message Styling */
    div[data-testid="stChatMessage"] {
        border-radius: 12px;
        padding: 0.85rem 1rem;
        margin-bottom: 0.6rem;
        border: 1px solid #F1F5F9;
        box-shadow: 0 1px 3px rgba(0, 0, 0, 0.03);
    }
    </style>
    """,
    unsafe_allow_html=True
)


@st.cache_resource
def load_rag_engine():
    return AcademicRAGEngine()


def get_qdrant_stats():
    try:
        client = QdrantClient(url=QDRANT_URL, check_compatibility=False)
        main_info = client.get_collection(COLLECTION_NAME)
        cache_count = 0
        if client.collection_exists(CACHE_COLLECTION_NAME):
            cache_count = client.get_collection(CACHE_COLLECTION_NAME).points_count
        return True, main_info.points_count, cache_count
    except Exception as e:
        return False, str(e), 0


def render_message_meta(meta: dict):
    """Menampilkan metrik latensi/token dan daftar rujukan regulasi secara seragam."""
    if not meta:
        return

    cache_badge = " · ⚡ **Semantic Cache (0 Token)**" if meta.get("is_cache_hit") else ""
    st.caption(
        f"⏱️ {meta['latency_sec']}s · "
        f"🪙 {meta['input_tokens']} in / {meta['output_tokens']} out"
        f"{cache_badge}"
    )

    if meta.get("sources"):
        with st.expander(f"📚 Lihat {len(meta['sources'])} Rujukan Regulasi"):
            for idx, src in enumerate(meta["sources"], 1):
                doc = html.escape(str(src.get("source_document", "")))
                level = html.escape(str(src.get("hierarchy_level", "")))
                scope = html.escape(str(src.get("campus_scope", "")))
                chapter = html.escape(str(src.get("chapter", "")))
                article = html.escape(str(src.get("article", "")))
                score = html.escape(str(src.get("score", "")))
                excerpt = html.escape(str(src.get("text", "")))

                st.markdown(
                    f"""
                    <div class="source-card">
                        <div class="source-title">{idx}. {doc}</div>
                        <div class="source-tags">
                            <span class="source-tag">{level}</span>
                            <span class="source-tag">{scope}</span>
                            <span class="source-tag">Skor: {score}</span>
                        </div>
                        <div style="font-size: 0.8rem; color: #4B5563; margin-bottom: 0.4rem;">
                            <em>{chapter}</em> — <strong>{article}</strong>
                        </div>
                        <div class="source-excerpt">{excerpt}</div>
                    </div>
                    """,
                    unsafe_allow_html=True
                )


# Inisialisasi state untuk Rate Limiting, Riwayat Chat, & Quick Question
if "request_timestamps" not in st.session_state:
    st.session_state.request_timestamps = []

if "messages" not in st.session_state:
    st.session_state.messages = [WELCOME_MESSAGE]

if "pending_prompt" not in st.session_state:
    st.session_state.pending_prompt = None

# Bersihkan timestamp yang sudah lebih dari 60 detik
now = time.time()
st.session_state.request_timestamps = [
    ts for ts in st.session_state.request_timestamps if (now - ts) < 60
]

# --- SIDEBAR: RINGKAS, BERSIH, & TERSTRUKTUR ---
with st.sidebar:
    st.markdown(
        """
        <div class="sidebar-brand">
            <div class="sidebar-brand-title">🎓 Portal Akademik AI</div>
            <div class="sidebar-brand-sub">Telkom University Purwokerto</div>
        </div>
        """,
        unsafe_allow_html=True
    )

    st.subheader("Pengaturan Pencarian")
    scope_filter = st.selectbox(
        "Cakupan Regulasi:",
        options=[
            "Semua Cakupan",
            "Universitas (Seluruh Kampus)",
            "Kampus Purwokerto"
        ],
        help="Saring pencarian berdasarkan aturan tingkat Universitas atau panduan lokal Kampus Purwokerto."
    )

    top_k = st.slider(
        "Jumlah Rujukan (Top-K):",
        min_value=3,
        max_value=8,
        value=5
    )

    with st.expander("📚 Dokumen Tersedia (8)"):
        st.markdown(
            "**Regulasi Universitas:**\n"
            "- Pedoman Akademik 2026\n"
            "- PU Pedoman TAK 2025\n"
            "- Kalender Akademik 2026\n"
            "- PU Kriteria *Cum Laude*\n"
            "- PU Kelulusan Studi & TA\n\n"
            "**Panduan Kampus Purwokerto:**\n"
            "- Jadwal Sidang & Yudisium 2026/2027\n"
            "- Panduan Pendaftaran Sidang TA\n"
            "- Panduan Pendaftaran Yudisium"
        )

    st.divider()

    is_connected, main_pts, cache_pts = get_qdrant_stats()
    if is_connected:
        st.markdown('<div class="status-pill status-ok">● Sistem Siap</div>', unsafe_allow_html=True)
    else:
        st.markdown('<div class="status-pill status-err">● Database Terputus</div>', unsafe_allow_html=True)

    remaining_quota = max(0, MAX_MESSAGES_PER_MINUTE - len(st.session_state.request_timestamps))
    st.caption(f"🛡️ Kuota pesan: **{remaining_quota}/{MAX_MESSAGES_PER_MINUTE}** per menit (jeda {COOLDOWN_SECONDS} dtk)")

    with st.expander("⚙️ Info Teknis"):
        if is_connected:
            st.caption(f"Knowledge Base: **{main_pts} chunks**")
            st.caption(f"Semantic Cache: **{cache_pts} entri**")
        else:
            st.error(f"Detail error: {main_pts}")

    col1, col2 = st.columns(2)
    with col1:
        if st.button("Hapus Chat", use_container_width=True):
            st.session_state.messages = [WELCOME_MESSAGE]
            st.session_state.pending_prompt = None
            st.rerun()
    with col2:
        if st.button("Reset Cache", use_container_width=True):
            try:
                load_rag_engine().clear_semantic_cache()
                st.toast("Semantic Cache berhasil direset!", icon="✅")
                st.rerun()
            except Exception as e:
                st.error(f"Gagal reset cache: {e}")


# --- AREA UTAMA: HERO HEADER & CATATAN RINGKAS ---
st.markdown(
    """
    <div class="telkom-hero">
        <div class="telkom-hero-badge">Telkom University Purwokerto · Asisten Akademik</div>
        <h1>Tanya Informasi Seputar Akademik</h1>
        <p>Cari informasi cepat seputar aturan perkuliahan, TAK, kelulusan, sidang, dan yudisium berbasis pedoman resmi.</p>
    </div>
    <div class="telkom-notice">
        <strong>Catatan:</strong> Jawaban dihasilkan AI berdasarkan dokumen pedoman akademik resmi.
        Jika terdapat perbedaan penafsiran atau informasi belum tersedia, silakan hubungi <strong>Bagian Layanan Akademik</strong>.
    </div>
    """,
    unsafe_allow_html=True
)

try:
    engine = load_rag_engine()
except Exception as e:
    st.error(f"Gagal memuat RAG Engine: {e}")
    st.stop()

# Tampilkan riwayat percakapan
for msg in st.session_state.messages:
    avatar = "🎓" if msg["role"] == "assistant" else "🧑‍🎓"
    with st.chat_message(msg["role"], avatar=avatar):
        st.markdown(msg["content"])
        render_message_meta(msg.get("meta"))

# Tampilkan tombol pertanyaan cepat saat percakapan masih awal
if len(st.session_state.messages) <= 1:
    st.caption("💡 **Contoh pertanyaan populer:**")
    q_cols = st.columns(2)
    for idx, q_text in enumerate(QUICK_QUESTIONS):
        with q_cols[idx % 2]:
            if st.button(q_text, key=f"quick_q_{idx}", use_container_width=True):
                st.session_state.pending_prompt = q_text
                st.rerun()

# Input pertanyaan pengguna (baik dari chat_input maupun klik tombol pertanyaan cepat)
chat_prompt = st.chat_input("Tulis pertanyaan akademik Anda di sini...")
prompt = chat_prompt or st.session_state.pending_prompt
if st.session_state.pending_prompt:
    st.session_state.pending_prompt = None

if prompt:
    current_time = time.time()
    recent_ts = [ts for ts in st.session_state.request_timestamps if (current_time - ts) < 60]
    st.session_state.request_timestamps = recent_ts

    # Validasi 1: Cooldown 5 detik antar pesan
    if recent_ts and (current_time - recent_ts[-1]) < COOLDOWN_SECONDS:
        wait_sec = round(COOLDOWN_SECONDS - (current_time - recent_ts[-1]), 1)
        st.warning(f"⏳ Mohon tunggu **{wait_sec} detik** sebelum mengirim pertanyaan berikutnya.")
    # Validasi 2: Maksimal 5 pesan per 60 detik
    elif len(recent_ts) >= MAX_MESSAGES_PER_MINUTE:
        wait_quota = round(60 - (current_time - recent_ts[0]), 1)
        st.warning(
            f"🚫 Batas maksimal **{MAX_MESSAGES_PER_MINUTE} pesan per menit** tercapai. "
            f"Silakan tunggu **{wait_quota} detik**."
        )
    else:
        st.session_state.request_timestamps.append(current_time)
        st.session_state.messages.append({"role": "user", "content": prompt, "meta": None})

        with st.chat_message("user", avatar="🧑‍🎓"):
            st.markdown(prompt)

        with st.chat_message("assistant", avatar="🎓"):
            with st.spinner("Menelusuri regulasi akademik..."):
                result = engine.ask(
                    query=prompt,
                    top_k=top_k,
                    scope_filter=scope_filter
                )

            st.markdown(result["answer"])
            meta_payload = {
                "latency_sec": result["latency_sec"],
                "input_tokens": result["input_tokens"],
                "output_tokens": result["output_tokens"],
                "is_cache_hit": result.get("is_cache_hit", False),
                "sources": result["sources"]
            }
            render_message_meta(meta_payload)

        st.session_state.messages.append({
            "role": "assistant",
            "content": result["answer"],
            "meta": meta_payload
        })
