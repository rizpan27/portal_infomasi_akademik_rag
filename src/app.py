import base64
import html
import io
import time
from pathlib import Path
import streamlit as st
import streamlit.components.v1 as components
from qdrant_client import QdrantClient
from analytics import init_db, log_interaction, update_feedback, get_all_logs, clear_logs
from rag_engine import (
    AcademicRAGEngine,
    COLLECTION_NAME,
    CACHE_COLLECTION_NAME,
    QDRANT_URL
)

# Pastikan database analitik SQLite siap
init_db()

ASSETS_DIR = Path(__file__).resolve().parent / "assets"
AI_AVATAR = str(ASSETS_DIR / "ai_icon.png")
USER_AVATAR = str(ASSETS_DIR / "user_icon.png")


@st.cache_data
def get_image_base64(path_str: str) -> str:
    return base64.b64encode(Path(path_str).read_bytes()).decode("ascii")


AI_ICON_B64 = get_image_base64(AI_AVATAR)

st.set_page_config(
    page_title="Tanya Akademik — Telkom University Purwokerto",
    page_icon=AI_AVATAR,
    layout="wide",
    initial_sidebar_state="expanded"
)

# Konfigurasi Rate Limiting & Tampilan Admin
COOLDOWN_SECONDS = 5
MAX_MESSAGES_PER_MINUTE = 5
DEFAULT_TOP_K = 5
SHOW_ADMIN_MENU = True  # Ubah ke False jika ingin menyembunyikan Panel Demo & Admin di sidebar

# Konfigurasi Periode & Kontak Layanan Akademik (mudah disesuaikan)
ACTIVE_ACADEMIC_PERIOD = "Semester Ganjil 2026/2027"
HELPDESK_WHATSAPP_URL = (
    "https://wa.me/6281100000000"
    "?text=Halo%20Bagian%20Layanan%20Akademik%20Telkom%20University%20Purwokerto%2C%20"
    "saya%20ingin%20bertanya%20terkait%20informasi%20akademik."
)
HELPDESK_LOCATION = "Ruang Layanan Akademik (Kampus Purwokerto)"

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
    {
        "category": "TAK",
        "icon": "🏅",
        "question": "Berapa syarat minimal poin TAK untuk lulus?",
    },
    {
        "category": "Kelulusan",
        "icon": "🎓",
        "question": "Bagaimana ketentuan predikat Cum Laude?",
    },
    {
        "category": "Jadwal",
        "icon": "📅",
        "question": "Kapan jadwal sidang & yudisium semester ganjil?",
    },
    {
        "category": "Sidang TA",
        "icon": "📝",
        "question": "Apa saja syarat pendaftaran sidang Tugas Akhir?",
    },
]

REFERENCE_DOCUMENTS = [
    {"title": "Pedoman Akademik Universitas Telkom", "scope": "Universitas", "year": "2026", "status": "Berlaku"},
    {"title": "Pedoman Transkrip Aktivitas Kemahasiswaan (TAK)", "scope": "Universitas", "year": "2025", "status": "Berlaku"},
    {"title": "Kalender Akademik Universitas Telkom", "scope": "Universitas", "year": "2026", "status": "Berlaku"},
    {"title": "Kriteria Predikat Cum Laude & Summa Cum Laude", "scope": "Universitas", "year": "2024", "status": "Berlaku"},
    {"title": "Persyaratan Kelulusan Studi & Luaran Tugas Akhir", "scope": "Universitas", "year": "2024", "status": "Berlaku"},
    {"title": "Jadwal Sidang & Yudisium Semester Ganjil", "scope": "Purwokerto", "year": "2026/2027", "status": "Berlaku"},
    {"title": "Panduan Pendaftaran Sidang Tugas Akhir", "scope": "Purwokerto", "year": "2026", "status": "Berlaku"},
    {"title": "Panduan Pendaftaran Yudisium", "scope": "Purwokerto", "year": "2026", "status": "Berlaku"},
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

    /* Sticky Wrapper untuk Hero Header Merah */
    div[data-testid="stElementContainer"]:has(.telkom-hero),
    div.element-container:has(.telkom-hero) {
        position: sticky;
        top: 0;
        z-index: 50;
        background-color: #FFFFFF;
        padding-top: 3.15rem;
        padding-bottom: 0.5rem;
        margin-top: -2.4rem;
    }

    /* Hero Header Merah Telkom University */
    .telkom-hero {
        position: relative;
        overflow: hidden;
        width: 100%;
        box-sizing: border-box;
        background: linear-gradient(135deg, #9B0D18 0%, #C8102E 55%, #E31E24 100%);
        color: #FFFFFF;
        padding: 1.45rem 1.75rem;
        border-radius: 16px;
        margin-bottom: 0;
        box-shadow: 0 8px 22px rgba(200, 16, 46, 0.16);
    }
    .telkom-hero-watermark {
        position: absolute;
        right: 1.25rem;
        top: 50%;
        transform: translateY(-50%);
        width: 138px;
        height: 138px;
        opacity: 0.11;
        pointer-events: none;
        user-select: none;
    }
    .telkom-hero-grid {
        position: relative;
        z-index: 1;
        display: flex;
        justify-content: space-between;
        align-items: flex-start;
        gap: 1rem;
        flex-wrap: wrap;
    }
    .telkom-hero-main {
        flex: 1 1 320px;
        min-width: 0;
    }
    .telkom-hero-badge {
        display: inline-block;
        background: rgba(255, 255, 255, 0.18);
        border: 1px solid rgba(255, 255, 255, 0.28);
        color: #FFFFFF;
        font-size: 0.74rem;
        font-weight: 600;
        letter-spacing: 0.04em;
        padding: 0.22rem 0.65rem;
        border-radius: 999px;
        margin-bottom: 0.55rem;
        text-transform: uppercase;
    }
    .telkom-hero-title {
        margin: 0;
        font-size: 1.65rem;
        font-weight: 700;
        line-height: 1.25;
        color: #FFFFFF;
    }
    .telkom-hero p {
        margin: 0.4rem 0 0 0;
        font-size: 0.93rem;
        line-height: 1.5;
        color: rgba(255, 255, 255, 0.92);
    }
    .telkom-period-widget {
        background: rgba(255, 255, 255, 0.16);
        border: 1px solid rgba(255, 255, 255, 0.3);
        backdrop-filter: blur(6px);
        border-radius: 12px;
        padding: 0.55rem 0.85rem;
        text-align: right;
        flex-shrink: 0;
    }
    .telkom-period-label {
        font-size: 0.68rem;
        text-transform: uppercase;
        letter-spacing: 0.05em;
        color: rgba(255, 255, 255, 0.85);
        font-weight: 600;
    }
    .telkom-period-value {
        font-size: 0.85rem;
        font-weight: 700;
        color: #FFFFFF;
        margin-top: 0.1rem;
        white-space: nowrap;
    }

    @media (max-width: 640px) {
        .telkom-hero {
            padding: 1.2rem 1.2rem;
        }
        .telkom-hero-watermark {
            width: 96px;
            height: 96px;
            right: 0.6rem;
            opacity: 0.08;
        }
        .telkom-period-widget {
            text-align: left;
            width: 100%;
        }
    }

    /* Banner Catatan Ringkas + CTA Helpdesk (Horizontal di Desktop, Responsif di Mobile) */
    .telkom-notice {
        width: 100%;
        box-sizing: border-box;
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 0.85rem 1.1rem;
        flex-wrap: wrap;
        background-color: #FFF5F5;
        border: 1px solid #F5C6CB;
        border-left: 4px solid #C8102E;
        border-radius: 10px;
        padding: 0.72rem 1rem;
        font-size: 0.83rem;
        color: #4B1D24;
        margin-top: 0.5rem;
        margin-bottom: 0.75rem;
        line-height: 1.45;
    }
    .telkom-notice-text {
        flex: 1 1 320px;
        min-width: 0;
    }
    .telkom-notice-actions {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        justify-content: flex-end;
        gap: 0.45rem;
        flex-shrink: 0;
    }
    @media (max-width: 768px) {
        .telkom-notice {
            flex-direction: column;
            align-items: flex-start;
        }
        .telkom-notice-actions {
            justify-content: flex-start;
        }
    }
    .helpdesk-wa-btn {
        display: inline-flex;
        align-items: center;
        gap: 0.4rem;
        background-color: #15803D;
        color: #FFFFFF !important;
        text-decoration: none !important;
        font-size: 0.78rem;
        font-weight: 600;
        padding: 0.34rem 0.75rem;
        border-radius: 999px;
        transition: background-color 0.18s ease, transform 0.18s ease;
        box-shadow: 0 2px 6px rgba(21, 128, 61, 0.18);
    }
    .helpdesk-wa-btn:hover {
        background-color: #166534;
        transform: translateY(-1px);
    }
    .helpdesk-loc-pill {
        display: inline-flex;
        align-items: center;
        gap: 0.35rem;
        background-color: #FFFFFF;
        border: 1px solid #F3D1D5;
        color: #7F1D1D;
        font-size: 0.78rem;
        font-weight: 500;
        padding: 0.32rem 0.72rem;
        border-radius: 999px;
    }

    /* Kartu Pertanyaan Populer (Padat, Kaya, & Tanpa Double-Border) */
    section[data-testid="stMain"] div[data-testid="stExpander"] div[data-testid="stVerticalBlock"] {
        gap: 0.45rem;
    }
    section[data-testid="stMain"] div[data-testid="stExpander"] div[data-testid="stButton"] > button {
        border: 1px solid #F1D5D9;
        border-left: 3px solid #C8102E;
        background: linear-gradient(180deg, #FFFFFF 0%, #FFF9FA 100%);
        padding: 0.5rem 0.78rem;
        min-height: 0;
        justify-content: flex-start;
        text-align: left;
        font-size: 0.84rem;
        line-height: 1.35;
        color: #1F2937;
    }
    section[data-testid="stMain"] div[data-testid="stExpander"] div[data-testid="stButton"] > button:hover {
        border-color: #C8102E;
        background: #FFF2F4;
        color: #9B0D18;
        transform: translateY(-1px);
        box-shadow: 0 3px 10px rgba(200, 16, 46, 0.12);
    }

    /* Brand Card di Sidebar */
    .sidebar-brand {
        background: linear-gradient(135deg, #9B0D18 0%, #C8102E 60%, #E31E24 100%);
        color: #FFFFFF;
        padding: 1.05rem 1.1rem;
        border-radius: 14px;
        margin-bottom: 0.9rem;
        box-shadow: 0 6px 16px rgba(200, 16, 46, 0.2);
    }
    .sidebar-brand-row {
        display: flex;
        align-items: center;
        gap: 0.7rem;
    }
    .sidebar-brand-logo {
        width: 42px;
        height: 42px;
        border-radius: 10px;
        background-color: #FFFFFF;
        padding: 4px;
        object-fit: contain;
        flex-shrink: 0;
        box-shadow: 0 2px 6px rgba(0, 0, 0, 0.14);
    }
    .sidebar-brand-title {
        font-size: 1.12rem;
        font-weight: 800;
        margin: 0;
        color: #FFFFFF;
        letter-spacing: 0.02em;
        line-height: 1.15;
    }
    .sidebar-brand-sub {
        font-size: 0.74rem;
        margin: 0.15rem 0 0 0;
        color: rgba(255, 255, 255, 0.92);
        line-height: 1.3;
    }
    .sidebar-brand-tag {
        display: inline-block;
        margin-top: 0.55rem;
        padding: 0.16rem 0.55rem;
        font-size: 0.7rem;
        font-weight: 600;
        background: rgba(255, 255, 255, 0.18);
        border: 1px solid rgba(255, 255, 255, 0.28);
        border-radius: 999px;
        color: #FFFFFF;
    }

    /* Label Bagian Sidebar */
    .sidebar-section-label {
        font-size: 0.72rem;
        font-weight: 700;
        letter-spacing: 0.06em;
        text-transform: uppercase;
        color: #9B0D18;
        margin: 0.6rem 0 0.35rem 0;
    }

    /* Daftar Sumber Resmi di Sidebar (Tipografi Seragam & Rapi) */
    .sidebar-doc-group {
        margin-bottom: 0.65rem;
        padding-bottom: 0.55rem;
        border-bottom: 1px solid #F1E4E6;
    }
    .sidebar-doc-group:last-child {
        margin-bottom: 0;
        padding-bottom: 0;
        border-bottom: none;
    }
    .sidebar-doc-tier {
        font-size: 0.76rem;
        font-weight: 700;
        color: #9B0D18;
        line-height: 1.3;
    }
    .sidebar-doc-scope {
        font-size: 0.7rem;
        color: #6B7280;
        margin-bottom: 0.25rem;
        line-height: 1.3;
    }
    .sidebar-doc-list {
        margin: 0;
        padding-left: 1rem;
        list-style-type: disc;
    }
    .sidebar-doc-list li {
        font-size: 0.76rem;
        color: #374151;
        line-height: 1.45;
        margin-bottom: 0.15rem;
    }
    section[data-testid="stSidebar"] div[data-testid="stExpander"] summary p {
        font-size: 0.82rem !important;
        font-weight: 600 !important;
    }

    /* Kartu Status Layanan di Sidebar */
    .sidebar-status-card {
        background-color: #FFFFFF;
        border: 1px solid #EDE5E6;
        border-radius: 12px;
        padding: 0.9rem 0.95rem 1.05rem 0.95rem;
        margin-bottom: 0.9rem;
        box-sizing: border-box;
        overflow: visible;
        box-shadow: 0 1px 4px rgba(0, 0, 0, 0.03);
    }
    .status-pill {
        display: inline-flex;
        align-items: center;
        gap: 0.4rem;
        padding: 0.26rem 0.65rem;
        border-radius: 999px;
        font-size: 0.78rem;
        font-weight: 600;
        margin-bottom: 0.55rem;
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
    .quota-text {
        font-size: 0.78rem;
        color: #4B5563;
        line-height: 1.4;
        margin-bottom: 0.5rem;
    }
    .quota-bar-bg {
        width: 100%;
        height: 8px;
        background-color: #F3F4F6;
        border-radius: 999px;
        overflow: hidden;
        margin-bottom: 0.1rem;
    }
    .quota-bar-fill {
        height: 100%;
        background: linear-gradient(90deg, #C8102E 0%, #E31E24 100%);
        border-radius: 999px;
        transition: width 0.25s ease;
    }

    /* Tabel Modal Dokumen Referensi */
    .doc-modal-row {
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 0.75rem;
        padding: 0.65rem 0.8rem;
        border: 1px solid #F1E4E6;
        border-left: 3px solid #C8102E;
        border-radius: 10px;
        background-color: #FFFFFF;
        margin-bottom: 0.55rem;
    }
    .doc-modal-title {
        font-size: 0.88rem;
        font-weight: 600;
        color: #111827;
    }
    .doc-modal-meta {
        font-size: 0.76rem;
        color: #6B7280;
        margin-top: 0.15rem;
    }
    .doc-status-badge {
        display: inline-block;
        background-color: #ECFDF5;
        color: #065F46;
        border: 1px solid #A7F3D0;
        font-size: 0.72rem;
        font-weight: 600;
        padding: 0.18rem 0.55rem;
        border-radius: 999px;
        white-space: nowrap;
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
        background-color: #FFFFFF;
        transition: all 0.2s ease;
    }
    div[data-testid="stButton"] > button:hover {
        border-color: #C8102E;
        color: #C8102E;
        background-color: #FFF5F5;
        transform: translateY(-2px);
        box-shadow: 0 4px 12px rgba(200, 16, 46, 0.12);
    }

    /* Chat Message Styling (Spasi Rapat, Rapi, & Nyaman Dibaca) */
    div[data-testid="stChatMessage"] {
        border-radius: 12px;
        padding: 0.95rem 1.2rem 1.25rem 1.2rem;
        margin-bottom: 0.55rem;
        border: 1px solid #F1F5F9;
        box-shadow: 0 1px 3px rgba(0, 0, 0, 0.03);
        overflow: visible;
    }
    div[data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] p {
        line-height: 1.55;
        margin-bottom: 0.5rem;
    }
    div[data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] p:last-child {
        margin-bottom: 0.1rem;
    }
    div[data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] ul,
    div[data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] ol {
        margin-top: 0.25rem;
        margin-bottom: 0.45rem;
        padding-left: 1.25rem;
    }
    div[data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] li {
        line-height: 1.45;
        margin-bottom: 0.2rem;
    }
    div[data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] hr {
        margin: 0.65rem 0;
        border-color: #F1E4E6;
    }
    div[data-testid="stChatMessage"] div[data-testid="stVerticalBlock"] {
        gap: 0.45rem;
    }
    div[data-testid="stChatMessage"] [data-testid="stCaptionContainer"] {
        margin-top: 0.75rem;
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


@st.dialog("📚 Dokumen Referensi Resmi (8 Dokumen)")
def show_reference_documents_modal():
    """Menampilkan modal daftar dokumen akademik resmi yang menjadi rujukan AI."""
    st.caption("Seluruh jawaban AI bersumber dari dokumen regulasi resmi di bawah ini:")
    for idx, doc in enumerate(REFERENCE_DOCUMENTS, 1):
        title = html.escape(doc["title"])
        scope = html.escape(doc["scope"])
        year = html.escape(doc["year"])
        status = html.escape(doc["status"])
        st.markdown(
            f"""
            <div class="doc-modal-row">
                <div>
                    <div class="doc-modal-title">{idx}. {title}</div>
                    <div class="doc-modal-meta">Cakupan: <strong>{scope}</strong> · Tahun/Periode: <strong>{year}</strong></div>
                </div>
                <span class="doc-status-badge">✓ {status}</span>
            </div>
            """,
            unsafe_allow_html=True
        )


def render_message_meta(meta: dict, msg_idx: int = 0):
    """Menampilkan metrik latensi/token, tombol feedback Like/Dislike, dan daftar rujukan regulasi."""
    if not meta:
        return

    cache_badge = " · ⚡ **Semantic Cache (0 Token)**" if meta.get("is_cache_hit") else ""
    st.caption(
        f"⏱️ {meta['latency_sec']}s · "
        f"🪙 {meta['input_tokens']} in / {meta['output_tokens']} out"
        f"{cache_badge}"
    )

    # Tombol Umpan Balik (Like / Dislike) untuk jawaban yang tercatat di database
    log_id = meta.get("log_id")
    if log_id is not None:
        current_fb = meta.get("feedback")
        fb_col1, fb_col2, _ = st.columns([1.4, 1.5, 5])
        with fb_col1:
            up_label = "👍 Membantu ✓" if current_fb == "up" else "👍 Membantu"
            if st.button(
                up_label,
                key=f"fb_up_{msg_idx}_{log_id}",
                disabled=(current_fb == "up"),
                use_container_width=True,
            ):
                update_feedback(log_id, "up")
                meta["feedback"] = "up"
                st.toast("Terima kasih! Masukan Anda tersimpan.", icon="👍")
                st.rerun()
        with fb_col2:
            down_label = "👎 Kurang tepat ✓" if current_fb == "down" else "👎 Kurang tepat"
            if st.button(
                down_label,
                key=f"fb_down_{msg_idx}_{log_id}",
                disabled=(current_fb == "down"),
                use_container_width=True,
            ):
                update_feedback(log_id, "down")
                meta["feedback"] = "down"
                st.toast("Terima kasih! Akan kami jadikan bahan evaluasi.", icon="📝")
                st.rerun()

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

if "scroll_to_bottom" not in st.session_state:
    st.session_state.scroll_to_bottom = False

if "has_scrolled_top_on_load" not in st.session_state:
    st.session_state.has_scrolled_top_on_load = False

# Bersihkan timestamp yang sudah lebih dari 60 detik
now = time.time()
st.session_state.request_timestamps = [
    ts for ts in st.session_state.request_timestamps if (now - ts) < 60
]

# --- SIDEBAR: RINGKAS, MENARIK, & MUDAH DIMENGERTI ---
SCOPE_OPTIONS = {
    "Semua Aturan (Direkomendasikan)": "Semua Cakupan",
    "Aturan Umum Universitas": "Universitas (Seluruh Kampus)",
    "Khusus Kampus Purwokerto": "Kampus Purwokerto",
}

with st.sidebar:
    st.markdown(
        f"""
        <div class="sidebar-brand">
            <div class="sidebar-brand-row">
                <img class="sidebar-brand-logo" src="data:image/png;base64,{AI_ICON_B64}" alt="Logo TISA" />
                <div>
                    <div class="sidebar-brand-title">TISA</div>
                    <div class="sidebar-brand-sub">Tanya Informasi Seputar Akademik</div>
                </div>
            </div>
            <span class="sidebar-brand-tag">Telkom University Purwokerto</span>
        </div>
        """,
        unsafe_allow_html=True
    )

    if st.button("✨ Mulai Percakapan Baru", use_container_width=True):
        st.session_state.messages = [WELCOME_MESSAGE]
        st.session_state.pending_prompt = None
        st.session_state.scroll_to_bottom = False
        st.session_state.has_scrolled_top_on_load = False
        st.rerun()

    st.markdown('<div class="sidebar-section-label">🎯 Fokus Pencarian</div>', unsafe_allow_html=True)
    selected_scope_label = st.selectbox(
        "Pilih cakupan informasi:",
        options=list(SCOPE_OPTIONS.keys()),
        label_visibility="collapsed",
        help="Pilih 'Semua Aturan' agar AI mencari di peraturan pusat maupun panduan Kampus Purwokerto."
    )
    scope_filter = SCOPE_OPTIONS[selected_scope_label]
    st.caption("Pilih **Semua Aturan** agar hasil pencarian paling lengkap.")

    st.markdown('<div class="sidebar-section-label">📚 Sumber Resmi</div>', unsafe_allow_html=True)
    with st.expander("Lihat 8 Dokumen Referensi"):
        st.markdown(
            """
            <div class="sidebar-doc-group">
                <div class="sidebar-doc-tier">Level 1 — Regulasi Utama</div>
                <div class="sidebar-doc-scope">Berlaku Umum Seluruh Telkom University</div>
                <ul class="sidebar-doc-list">
                    <li>Pedoman Akademik 2026</li>
                </ul>
            </div>
            <div class="sidebar-doc-group">
                <div class="sidebar-doc-tier">Level 2 — Regulasi Turunan</div>
                <div class="sidebar-doc-scope">Berlaku Umum Seluruh Telkom University</div>
                <ul class="sidebar-doc-list">
                    <li>Pedoman TAK 2025</li>
                    <li>Kalender Akademik 2026</li>
                    <li>Kriteria Cum Laude &amp; Summa Cum Laude</li>
                    <li>Syarat Kelulusan &amp; Luaran Tugas Akhir</li>
                </ul>
            </div>
            <div class="sidebar-doc-group">
                <div class="sidebar-doc-tier">Level 3 — Panduan Lokal</div>
                <div class="sidebar-doc-scope">Khusus Telkom University Kampus Purwokerto</div>
                <ul class="sidebar-doc-list">
                    <li>Jadwal Sidang &amp; Yudisium Ganjil 2026/2027</li>
                    <li>Panduan Pendaftaran Sidang Tugas Akhir</li>
                    <li>Panduan Pendaftaran Yudisium</li>
                </ul>
            </div>
            """,
            unsafe_allow_html=True
        )

    st.markdown('<div class="sidebar-section-label">📡 Status Layanan</div>', unsafe_allow_html=True)
    is_connected, main_pts, cache_pts = get_qdrant_stats()
    remaining_quota = max(0, MAX_MESSAGES_PER_MINUTE - len(st.session_state.request_timestamps))
    quota_pct = int((remaining_quota / MAX_MESSAGES_PER_MINUTE) * 100)
    status_html = (
        '<div class="status-pill status-ok">● Layanan Aktif</div>'
        if is_connected
        else '<div class="status-pill status-err">● Layanan Terputus</div>'
    )

    st.markdown(
        f"""
        <div class="sidebar-status-card">
            {status_html}
            <div class="quota-text">
                Sisa kuota tanya: <strong>{remaining_quota}/{MAX_MESSAGES_PER_MINUTE}</strong> per menit
                <span style="color:#9CA3AF;">(jeda {COOLDOWN_SECONDS} dtk)</span>
            </div>
            <div class="quota-bar-bg">
                <div class="quota-bar-fill" style="width: {quota_pct}%;"></div>
            </div>
        </div>
        """,
        unsafe_allow_html=True
    )

    top_k = DEFAULT_TOP_K
    if SHOW_ADMIN_MENU:
        st.markdown('<div class="sidebar-section-label">🛠️ Kontrol Demo &amp; Admin</div>', unsafe_allow_html=True)
        with st.expander("Panel Demo & Pengaturan", expanded=True):
            if is_connected:
                st.caption(f"Database: **{main_pts} bagian teks** · Cache: **{cache_pts} jawaban**")
            else:
                st.error(f"Detail error: {main_pts}")

            if st.button("🔄 Reset Cache Jawaban", use_container_width=True, help="Hapus seluruh Semantic Cache di Qdrant"):
                try:
                    load_rag_engine().clear_semantic_cache()
                    st.toast("Semantic Cache berhasil direset!", icon="✅")
                    st.rerun()
                except Exception as e:
                    st.error(f"Gagal reset cache: {e}")

            if st.button("🧹 Reset Log Analitik", use_container_width=True, help="Kosongkan log Dashboard Analitik"):
                clear_logs()
                st.toast("Data analitik berhasil dikosongkan!", icon="🧹")
                st.rerun()

            if st.button("⏱️ Reset Kuota & Cooldown Demo", use_container_width=True, help="Kembalikan kuota 5/5 pesan agar demo tidak terhenti jeda anti-flood"):
                st.session_state.request_timestamps = []
                st.toast("Kuota & cooldown berhasil direset!", icon="⏱️")
                st.rerun()

            top_k = st.slider(
                "Jumlah rujukan dokumen (Top-K):",
                min_value=3,
                max_value=8,
                value=DEFAULT_TOP_K,
                help="Semakin besar angkanya, semakin banyak potongan dokumen yang dibaca AI."
            )


# --- AREA UTAMA: HERO HEADER (STICKY) ---
st.markdown(
    f"""
    <div class="telkom-hero">
        <svg class="telkom-hero-watermark" viewBox="0 0 120 120" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
            <path d="M60 18L10 42L60 66L110 42L60 18Z" stroke="white" stroke-width="5" stroke-linejoin="round"/>
            <path d="M28 52V78C28 87 42 95 60 95C78 95 92 87 92 78V52" stroke="white" stroke-width="5" stroke-linecap="round"/>
            <path d="M104 46V76" stroke="white" stroke-width="5" stroke-linecap="round"/>
            <circle cx="104" cy="82" r="4.5" fill="white"/>
        </svg>
        <div class="telkom-hero-grid">
            <div class="telkom-hero-main">
                <div class="telkom-hero-badge">Telkom University Purwokerto · Asisten Akademik</div>
                <div class="telkom-hero-title">Tanya Informasi Seputar Akademik</div>
                <p>Cari informasi cepat seputar aturan perkuliahan, TAK, kelulusan, sidang, dan yudisium berbasis pedoman resmi.</p>
            </div>
            <div class="telkom-period-widget">
                <div class="telkom-period-label">📅 Periode Akademik Aktif</div>
                <div class="telkom-period-value">{html.escape(ACTIVE_ACADEMIC_PERIOD)}</div>
            </div>
        </div>
    </div>
    """,
    unsafe_allow_html=True
)

try:
    engine = load_rag_engine()
except Exception as e:
    st.error(f"Gagal memuat RAG Engine: {e}")
    st.stop()

tab_chat, tab_analytics = st.tabs(["💬 Layanan Chat TISA", "📊 Dashboard Analitik"])

with tab_chat:
    # Tampilkan riwayat percakapan
    for idx_msg, msg in enumerate(st.session_state.messages):
        avatar = AI_AVATAR if msg["role"] == "assistant" else USER_AVATAR
        with st.chat_message(msg["role"], avatar=avatar):
            st.markdown(msg["content"])
            render_message_meta(msg.get("meta"), msg_idx=idx_msg)

    # Tampilkan tombol pertanyaan cepat (otomatis terbuka di awal, ringkas setelah ada chat)
    with st.expander("💡 Contoh Pertanyaan Populer", expanded=(len(st.session_state.messages) <= 1)):
        q_cols = st.columns(2)
        for idx, item in enumerate(QUICK_QUESTIONS):
            with q_cols[idx % 2]:
                btn_label = f"{item['icon']} **{item['category']}** — {item['question']}"
                if st.button(btn_label, key=f"quick_q_{idx}", use_container_width=True):
                    st.session_state.pending_prompt = item["question"]
                    st.rerun()

    # Kotak Catatan / Disclaimer & CTA Helpdesk di bagian paling bawah (sejajar horizontal di desktop)
    st.markdown(
        f"""
        <div class="telkom-notice">
            <div class="telkom-notice-text">
                <strong>Catatan:</strong> Jawaban dihasilkan AI berdasarkan dokumen pedoman akademik resmi.
                Jika terdapat perbedaan penafsiran atau informasi belum tersedia, silakan hubungi <strong>Bagian Layanan Akademik</strong>.
            </div>
            <div class="telkom-notice-actions">
                <a class="helpdesk-wa-btn" href="{html.escape(HELPDESK_WHATSAPP_URL)}" target="_blank" rel="noopener noreferrer">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
                        <path d="M12.03 2C6.5 2 2 6.49 2 12.02c0 1.77.46 3.5 1.34 5.02L2 22l5.09-1.33A9.97 9.97 0 0 0 12.03 22C17.56 22 22 17.51 22 11.98 22 6.45 17.56 2 12.03 2Zm5.83 14.12c-.24.68-1.42 1.3-1.95 1.38-.5.08-1.13.11-1.82-.11-.42-.13-.96-.31-1.65-.61-2.9-1.25-4.79-4.18-4.94-4.37-.14-.19-1.18-1.57-1.18-3s.75-2.13 1.02-2.42c.27-.29.59-.36.79-.36h.57c.18 0 .43-.07.67.51.24.58.83 2.02.9 2.17.07.15.12.32.02.51-.1.19-.14.31-.29.48-.14.17-.3.38-.43.51-.14.14-.29.3-.13.58.17.29.74 1.22 1.59 1.98 1.09.97 2.01 1.27 2.3 1.41.29.15.46.12.63-.07.17-.19.72-.84.91-1.13.19-.29.38-.24.64-.14.27.1 1.69.8 1.98.94.29.15.48.22.55.34.07.12.07.7-.17 1.38Z"/>
                    </svg>
                    Hubungi Helpdesk (WhatsApp)
                </a>
                <span class="helpdesk-loc-pill">📍 Lokasi: {html.escape(HELPDESK_LOCATION)}</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True
    )

with tab_analytics:
    st.subheader("📊 Analitik Layanan Informasi Akademik")
    st.caption("Pemantauan penggunaan, efisiensi Semantic Cache, topik populer, dan pertanyaan yang perlu ditindaklanjuti.")

    df_logs = get_all_logs()
    if df_logs.empty:
        st.info("Belum ada interaksi yang tercatat. Ajukan pertanyaan pada tab **Layanan Chat TISA** untuk melihat data analitik.")
    else:
        total_q = len(df_logs)
        cache_hits = int(df_logs["is_cache_hit"].sum())
        cache_pct = (cache_hits / total_q) * 100 if total_q else 0.0
        total_escalated = int(df_logs["is_escalated"].sum())

        # Estimasi biaya Gemini Flash-Lite ($0.075/1M input, $0.30/1M output, asumsi 1 USD = Rp 16.000)
        total_in = int(df_logs["input_tokens"].sum())
        total_out = int(df_logs["output_tokens"].sum())
        est_usd = (total_in / 1_000_000) * 0.075 + (total_out / 1_000_000) * 0.30
        est_idr = est_usd * 16_000

        kpi1, kpi2, kpi3, kpi4 = st.columns(4)
        kpi1.metric("Total Pertanyaan", f"{total_q}")
        kpi2.metric("Semantic Cache Hit", f"{cache_pct:.1f}%", f"{cache_hits} kueri hemat token")
        kpi3.metric("Eskalasi Tier-2", f"{total_escalated}")
        kpi4.metric("Estimasi Biaya API", f"${est_usd:.4f}", f"≈ Rp {est_idr:,.0f}")

        st.divider()
        st.markdown("#### 🔥 Topik Paling Sering Ditanyakan")
        topic_counts = df_logs["topic"].value_counts()
        st.bar_chart(topic_counts, color="#C8102E")

        st.divider()
        st.markdown("#### ⚠️ Perlu Tindak Lanjut (Dislike / Out-of-Scope)")
        followup_df = df_logs[(df_logs["feedback"] == "down") | (df_logs["is_out_of_scope"] == 1)].copy()
        if followup_df.empty:
            st.success("Belum ada pertanyaan dengan feedback negatif (Dislike) maupun Out-of-Scope.")
        else:
            followup_view = followup_df[
                ["created_at", "query", "topic", "scope_filter", "feedback", "is_out_of_scope"]
            ].rename(
                columns={
                    "created_at": "Waktu",
                    "query": "Pertanyaan",
                    "topic": "Topik",
                    "scope_filter": "Cakupan",
                    "feedback": "Feedback",
                    "is_out_of_scope": "Out-of-Scope",
                }
            )
            followup_view["Feedback"] = followup_view["Feedback"].fillna("-")
            followup_view["Out-of-Scope"] = followup_view["Out-of-Scope"].map({1: "Ya", 0: "Tidak"})
            st.dataframe(followup_view, use_container_width=True, hide_index=True)

        with st.expander("📋 Lihat Riwayat Seluruh Interaksi"):
            all_view = df_logs[
                ["created_at", "query", "topic", "latency_sec", "is_cache_hit", "feedback"]
            ].rename(
                columns={
                    "created_at": "Waktu",
                    "query": "Pertanyaan",
                    "topic": "Topik",
                    "latency_sec": "Latensi (dtk)",
                    "is_cache_hit": "Cache Hit",
                    "feedback": "Feedback",
                }
            )
            all_view["Cache Hit"] = all_view["Cache Hit"].map({1: "Ya", 0: "Tidak"})
            all_view["Feedback"] = all_view["Feedback"].fillna("-")
            st.dataframe(all_view, use_container_width=True, hide_index=True)

        excel_buffer = io.BytesIO()
        df_logs.to_excel(
            excel_buffer,
            index=False,
            sheet_name="interaction_logs",
            engine="openpyxl",
        )
        excel_buffer.seek(0)
        st.download_button(
            label="📥 Unduh Laporan Excel (.xlsx)",
            data=excel_buffer.getvalue(),
            file_name="laporan_analitik_tisa.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )

# Input pertanyaan pengguna (diletakkan di luar st.tabs agar kompatibel penuh dengan Streamlit)
chat_prompt = st.chat_input(
    "Tulis pertanyaan akademik Anda (maks. 1–2 pertanyaan per pesan untuk hasil paling akurat)..."
)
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
        msg_wait = f"Mohon tunggu {wait_sec} detik sebelum mengirim pertanyaan berikutnya."
        st.toast(f"⏳ {msg_wait}", icon="⏳")
        with tab_chat:
            st.warning(f"⏳ {msg_wait}")
    # Validasi 2: Maksimal 5 pesan per 60 detik
    elif len(recent_ts) >= MAX_MESSAGES_PER_MINUTE:
        wait_quota = round(60 - (current_time - recent_ts[0]), 1)
        msg_quota = f"Batas maksimal {MAX_MESSAGES_PER_MINUTE} pesan per menit tercapai. Tunggu {wait_quota} detik."
        st.toast(f"🚫 {msg_quota}", icon="🚫")
        with tab_chat:
            st.warning(f"🚫 {msg_quota}")
    else:
        st.session_state.request_timestamps.append(current_time)
        st.session_state.messages.append({"role": "user", "content": prompt, "meta": None})

        with tab_chat:
            with st.chat_message("user", avatar=USER_AVATAR):
                st.markdown(prompt)

            with st.chat_message("assistant", avatar=AI_AVATAR):
                with st.spinner("Menelusuri regulasi akademik..."):
                    result = engine.ask(
                        query=prompt,
                        top_k=top_k,
                        scope_filter=scope_filter
                    )

                is_oos = (
                    "tidak ditemukan dalam dokumen pedoman akademik" in result["answer"].lower()
                    or "tidak ditemukan potongan regulasi yang relevan" in result["answer"].lower()
                )
                log_id = log_interaction(
                    query=prompt,
                    scope_filter=scope_filter,
                    is_cache_hit=result.get("is_cache_hit", False),
                    is_escalated=result.get("is_escalated", False),
                    is_out_of_scope=is_oos,
                    latency_sec=result["latency_sec"],
                    input_tokens=result["input_tokens"],
                    output_tokens=result["output_tokens"],
                )

                st.markdown(result["answer"])
                meta_payload = {
                    "log_id": log_id,
                    "feedback": None,
                    "latency_sec": result["latency_sec"],
                    "input_tokens": result["input_tokens"],
                    "output_tokens": result["output_tokens"],
                    "is_cache_hit": result.get("is_cache_hit", False),
                    "sources": result["sources"]
                }
                render_message_meta(meta_payload, msg_idx=len(st.session_state.messages))

        st.session_state.messages.append({
            "role": "assistant",
            "content": result["answer"],
            "meta": meta_payload
        })
        st.session_state.scroll_to_bottom = True
        st.rerun()

# Auto-scroll ke pesan terbaru setelah pertanyaan dikirim
if st.session_state.scroll_to_bottom:
    st.session_state.scroll_to_bottom = False
    components.html(
        """
        <script>
        (function() {
            const scrollDown = () => {
                const doc = window.parent.document;
                const selectors = [
                    'section[data-testid="stMain"]',
                    'div[data-testid="stAppViewContainer"]',
                    'section.main'
                ];
                for (const sel of selectors) {
                    const el = doc.querySelector(sel);
                    if (el && el.scrollHeight > el.clientHeight) {
                        el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' });
                    }
                }
                const chatMsgs = doc.querySelectorAll('div[data-testid="stChatMessage"]');
                if (chatMsgs.length > 0) {
                    chatMsgs[chatMsgs.length - 1].scrollIntoView({ behavior: 'smooth', block: 'end' });
                }
            };
            setTimeout(scrollDown, 120);
            setTimeout(scrollDown, 350);
        })();
        </script>
        """,
        height=0
    )
elif not st.session_state.has_scrolled_top_on_load:
    st.session_state.has_scrolled_top_on_load = True
    components.html(
        """
        <script>
        (function() {
            const scrollTop = () => {
                const doc = window.parent.document;
                if (doc.activeElement && doc.activeElement.tagName === 'TEXTAREA') {
                    doc.activeElement.blur();
                }
                const selectors = [
                    'section[data-testid="stMain"]',
                    'div[data-testid="stAppViewContainer"]',
                    'section.main'
                ];
                for (const sel of selectors) {
                    const el = doc.querySelector(sel);
                    if (el) {
                        el.scrollTo({ top: 0, behavior: 'instant' });
                    }
                }
                window.parent.scrollTo(0, 0);
            };
            setTimeout(scrollTop, 60);
            setTimeout(scrollTop, 250);
        })();
        </script>
        """,
        height=0
    )
