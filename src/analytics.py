import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
import pandas as pd

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "analytics.db"


@contextmanager
def _get_connection():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    try:
        yield conn
    finally:
        conn.close()


def init_db() -> None:
    """Inisialisasi tabel interaction_logs di SQLite lokal jika belum tersedia."""
    with _get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS interaction_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                query TEXT NOT NULL,
                topic TEXT NOT NULL,
                scope_filter TEXT NOT NULL,
                is_cache_hit INTEGER NOT NULL DEFAULT 0,
                is_escalated INTEGER NOT NULL DEFAULT 0,
                is_out_of_scope INTEGER NOT NULL DEFAULT 0,
                latency_sec REAL NOT NULL DEFAULT 0.0,
                input_tokens INTEGER NOT NULL DEFAULT 0,
                output_tokens INTEGER NOT NULL DEFAULT 0,
                feedback TEXT,
                feedback_note TEXT
            )
            """
        )
        conn.commit()


def detect_topic(query: str) -> str:
    """Klasifikasi topik pertanyaan berbasis kata kunci (0 token LLM)."""
    q = query.lower()
    topic_rules = [
        ("TAK", r"\b(?:tak|transkrip aktivitas)\b"),
        ("Yudisium", r"\b(?:yudisium|wisuda|ijazah|skpi)\b"),
        ("Cum Laude", r"\b(?:cum\s*laude|summa\s*cum\s*laude|predikat)\b"),
        ("Sidang TA", r"\b(?:sidang|tugas\s*akhir|ta|skripsi|luaran)\b"),
        ("Cuti / Nonaktif", r"\b(?:cuti|mangkir|nonaktif|drop\s*out|do|mengundurkan\s*diri|pemutusan\s*studi)\b"),
        ("SKS & Nilai", r"\b(?:sks|ips|ipk|nilai|beban\s*belajar|prs|ksm|toefl|eprt)\b"),
        ("Registrasi & Kalender", r"\b(?:registrasi|kalender|jadwal|perkuliahan|ktm|daftar\s*ulang|masa\s*studi)\b"),
    ]
    for topic, pattern in topic_rules:
        if re.search(pattern, q):
            return topic
    return "Lainnya"


def log_interaction(
    query: str,
    scope_filter: str,
    is_cache_hit: bool,
    is_escalated: bool,
    is_out_of_scope: bool,
    latency_sec: float,
    input_tokens: int,
    output_tokens: int,
) -> int:
    """Mencatat satu interaksi tanya-jawab ke SQLite dan mengembalikan log_id."""
    init_db()
    created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    topic = detect_topic(query)

    with _get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO interaction_logs (
                created_at, query, topic, scope_filter,
                is_cache_hit, is_escalated, is_out_of_scope,
                latency_sec, input_tokens, output_tokens,
                feedback, feedback_note
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL)
            """,
            (
                created_at,
                query,
                topic,
                scope_filter,
                int(bool(is_cache_hit)),
                int(bool(is_escalated)),
                int(bool(is_out_of_scope)),
                float(latency_sec),
                int(input_tokens),
                int(output_tokens),
            ),
        )
        conn.commit()
        return int(cursor.lastrowid)


def update_feedback(log_id: int, feedback: str, note: str = "") -> None:
    """Memperbarui umpan balik pengguna ('up' atau 'down') berdasarkan log_id."""
    if feedback not in ("up", "down"):
        raise ValueError("Feedback harus bernilai 'up' atau 'down'.")
    init_db()
    with _get_connection() as conn:
        conn.execute(
            "UPDATE interaction_logs SET feedback = ?, feedback_note = ? WHERE id = ?",
            (feedback, note, int(log_id)),
        )
        conn.commit()


def get_all_logs() -> pd.DataFrame:
    """Mengambil seluruh catatan interaksi sebagai DataFrame terurut dari terbaru."""
    init_db()
    with _get_connection() as conn:
        return pd.read_sql_query(
            "SELECT * FROM interaction_logs ORDER BY id DESC",
            conn,
        )


def clear_logs() -> None:
    """Menghapus seluruh isi tabel interaction_logs (untuk keperluan reset demo)."""
    init_db()
    with _get_connection() as conn:
        conn.execute("DELETE FROM interaction_logs")
        conn.commit()
