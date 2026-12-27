"""
GÖKBÖRÜ AI v3.0 — Çoklu Kullanıcı İzolasyonlu Veritabanı, PIN Koruması ve Bilişsel Hafıza
Dosya: gokboru/app/db.py (Faz 3.5 — Part 1 / Eksiksiz Tam Sürüm)

Faz 3.5 — Part 1 Güncellemeleri:
1. Yunus Emre Kuşdil'in eksiksiz kişisel profili, ders/proje bilgileri ve kırmızı çizgi
   protokolleri YALNIZCA user_id='yunus' oturumuna izole olarak yüklenir; eski kısa Faz 3
   tohum metinleri kullanıcının özel düzenlemelerini ezmeden otomatik yükseltilir.
2. 'Hafızama kaydet / Kalıcı norm yap' komutu için mükerrer kayıt önleyen upsert_lesson()
   metodu eklendi.
3. Tahmin Günlüğü (eski adıyla Brier Skoru) için sade Türkçe kalibrasyon özeti eklendi.
4. Çoklu kullanıcı (15-16+ beta), tuzlu PBKDF2-SHA256 PIN kilidi, SQLite WAL + busy_timeout
   ve Canlı Beta Telemetri tabloları eksiksiz korunur.

Test Etme:
    python gokboru/app/db.py
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

try:
    from app.db_guard import assert_safe_db_path
    from app.turso_sync import pull_if_missing as _turso_pull_if_missing
    from app.turso_sync import schedule_push as _turso_schedule_push
except ImportError:
    from db_guard import assert_safe_db_path  # type: ignore
    from turso_sync import pull_if_missing as _turso_pull_if_missing  # type: ignore
    from turso_sync import schedule_push as _turso_schedule_push  # type: ignore


DEFAULT_PROFILES_SEED: List[Dict[str, Any]] = [
    {
        "id": "yunus",
        "name": "Yunus Emre Kuşdil",
        "initials": "YK",
        "role": "Yönetici • İktisat • Nörofinans • Yazılım",
        "greeting_name": "Yunus Bey",
        "default_city": "İzmir",
        "is_admin": 1,
    },
]

# Eski Faz 3 kısa tohum metinleri — yalnızca birebir bunlarla eşleşen kayıtlar yeni zengin profile yükseltilir
_LEGACY_YUNUS_CORE_V3: Dict[str, str] = {
    "kimlik_ve_egitim": (
        "Yunus Emre Kuşdil — Dokuz Eylül Üniversitesi (DEÜ) İİBF İktisat 3. sınıf öğrencisi. "
        "Akademik hedef: GNO 2.18'den 3.25+ seviyesine çıkarmak. Ders çalışma disiplini: "
        "Part-Part ilerleme, her bölümde teknik İngilizce terimlerin Türkçe açıklamasıyla birlikte verilmesi."
    ),
    "projeler_ve_hedefler": (
        "Aktif bağımsız projeler: (1) GÖKBÖRÜ AI (çoklu-motorlu analitik yapay zekâ, TÜBİTAK & BİLGE uyumlu), "
        "(2) EconChess (davranışsal makroekonomi ve oyun teorisi simülasyon motoru), "
        "(3) ÜRET-EM (tarımsal kalkınma ve üretim modeli). "
        "KIRMIZI ÇİZGİ: EconChess ile ÜRET-EM tamamen bağımsızdır; hiçbir bağlamda birleştirilemez."
    ),
    "calisma_tarzi_ve_kurallar": (
        "Cihazlar: Samsung Galaxy Tab S9 ve Samsung Galaxy A36. "
        "Güncel uluslararası araştırmalarda arka planda İngilizce sorgu ile çapraz doğrulama yapılmalı. "
        "Akademik metinlerde NATURAL_ACADEMIC_WRITING_V1 (doğal lisans araştırmacısı ritmi, mekanik yapay zekâ "
        "kapanışlarından uzak, değişken cümle uzunlukları) ve rigorous-academic-redteam-workflow ilkeleri uygulanır."
    ),
    "ekstra_notlar": (
        "Geçmiş deneyim: EBSO ve DeFacto tecrübesi. Odak alanları: İktisat, Nörofinans, Ekonometri ve Yapay Zekâ Sistem Mimarisi."
    ),
}

# Yalnızca user_id='yunus' hesabına izole olarak işlenen eksiksiz çekirdek profil (Faz 3.5)
YUNUS_ISOLATED_CORE_PROFILE: Dict[str, str] = {
    "kimlik_ve_egitim": (
        "Yunus Emre Kuşdil — Dokuz Eylül Üniversitesi (DEÜ) İİBF İktisat Bölümü 3. sınıf öğrencisi (İzmir). "
        "Akademik hedef: Genel Not Ortalamasını (GNO) 2.18 seviyesinden 3.25+ bandına yükseltmek. "
        "Odak dersler ve çalışma alanları: Makroekonomi, Mikroekonomi, Para Teorisi ve Politikası, "
        "Ekonometri, İstatistik (olasılık ve sürekli rassal değişkenler), Nörofinans, Davranışsal İktisat, "
        "İşletme ve Kamu Maliyesi. "
        "Ders çalışma disiplini: Konuları Part-Part (adım adım) işlemek, onay almadan sonraki parta geçmemek; "
        "ders ve akademik bağlamlarda teknik kavramların İngilizce karşılıklarını Türkçe açıklamasıyla vermek."
    ),
    "projeler_ve_hedefler": (
        "Aktif ve tamamen bağımsız projeler:\n"
        "1) GÖKBÖRÜ AI: Yunus Emre Kuşdil tarafından geliştirilen çoklu-motorlu analitik yapay zekâ platformu "
        "(TÜBİTAK 2242 / 3005-A & BİLGE uyumlu; ileri hedefte Arka Bahçe Ajan Arenası ve Veri Hazinesi).\n"
        "2) EconChess: Davranışsal makroekonomi, para politikası ve oyun teorisi simülasyon motoru "
        "(ileride gömülü Gökbörü Copilot widget'ı ve Mentor-Çırak laboratuvarı ile ortak geliştirilecek).\n"
        "3) ÜRET-EM: Tarımsal kalkınma, yerel üretim ve değer zinciri odaklı bağımsız iktisadi model.\n"
        "4) Nörofinans & Karar Kalibrasyonu: Aşırı güven (overconfidence), kayıptan kaçınma ve stres altında karar alma analizleri.\n"
        "5) Akademik Yayın & TÜBİTAK Çalışmaları: Literatür taraması, ampirik veri analizi ve red-team denetimli makale üretimi.\n"
        "KESİN KIRMIZI ÇİZGİ: EconChess ile ÜRET-EM tamamen ayrı ve bağımsız iki projedir; hiçbir bağlamda birleştirilemez."
    ),
    "calisma_tarzi_ve_kurallar": (
        "Cihaz ekosistemi: Samsung Galaxy Tab S9 (ana çalışma, okuma ve Codespaces kodlama tableti) ve Samsung Galaxy A36.\n"
        "İletişim ve üretim disiplini: Lafı uzatmadan doğrudan öze girmek; kod üretiminde kısaltma/kesme yapmadan "
        "baştan sona eksiksiz ve test edilmiş dosya vermek; hata ihtimalini göndermeden önce denetlemek.\n"
        "Uluslararası Araştırma Kuralı: Güncel yabancı haber, kişi, rapor ve literatür sorularında arka planda "
        "İngilizce sorguyla çapraz doğrulama yapmak; kaynakta olmayan DOI, makale veya API'yi asla uydurmamak."
    ),
    "yazilim_ve_arastirma_protokolu": (
        "Akademik Yazım Standardı (NATURAL_ACADEMIC_WRITING_V1): Doğal bir lisans iktisat araştırmacısının ritmiyle yazmak; "
        "değişken cümle uzunlukları kullanmak; mekanik yapay zekâ kapanışlarından ('Dolayısıyla', 'Bu bağlamda', 'Özetle', "
        "'Nihayetinde') ve boş dolgu sıfatlarından ('bütüncül', 'niteliksel sıçrama') kaçınmak.\n"
        "Eleştirel Denetim Standardı (rigorous-academic-redteam-workflow): Dalkavukluk yapmadan varsayımları, veri sınırlarını "
        "ve metodolojik zayıflıkları şeffafça sınamak.\n"
        "Veri & Laboratuvar Vizyonu: Her proje turundan temiz davranışsal/mühendislik verisi biriktirmek ve dar alanlarda "
        "yüksek isabetli uzman ajanlar yetiştirmek."
    ),
    "ekstra_notlar": (
        "Geçmiş saha ve iş deneyimi: EBSO (Ege Bölgesi Sanayi Odası) ve DeFacto tecrübesi. "
        ""
        "Öncelikli ilgi alanları: İktisat, Nörofinans, Ekonometri, Yapay Zekâ Sistem Mimarisi ve Çoklu Ajan (Multi-Agent) sistemleri."
    ),
}

YUNUS_ISOLATED_REDLINE_RULES: Tuple[str, ...] = (
    "EconChess (davranışsal makroekonomi simülasyon motoru) ile ÜRET-EM (tarımsal kalkınma modeli) tamamen bağımsız iki projedir; asla birbirine karıştırma veya birleştirme.",
    "Ders anlatımında ve karmaşık görevlerde Part-Part ilerle; kullanıcı onay vermeden sonraki parta atlama.",
    "Akademik metinlerde mekanik kapanış kalıpları ('Dolayısıyla', 'Bu bağlamda', 'Özetle', 'Nihayetinde') ve boş dolgu sıfatları kullanma; doğal akademik üslup (NATURAL_ACADEMIC_WRITING_V1) kur.",
    "Teknik terimlerin İngilizce parantez içi karşılıklarını yalnızca dersler ve akademik/teknik konular işlenirken ver; gündelik sohbette zorla İngilizce parantez kullanma.",
    "Güncel uluslararası araştırmalarda doğrulanmamış bilgi, uydurma DOI, olmayan API veya eski veri üretme; emin değilsen açıkça belirt.",
)

SHARED_SCOPE = "shared"
DEFAULT_PROFILE_ID = "yunus"
VALID_ROLES = {"user", "assistant", "system"}
VALID_MEMORY_CATEGORIES = {"project", "course", "decision", "task", "preference", "claim", "general"}
VALID_MEMORY_STATUSES = {"active", "resolved", "archived"}
_PROFILE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,31}$")


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _turkish_lower(text: str) -> str:
    return text.replace("İ", "i").replace("I", "ı").lower()


def _slugify_user_id(raw: str) -> str:
    tr_map = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
    cleaned = raw.strip().translate(tr_map).lower()
    cleaned = re.sub(r"[^a-z0-9_-]+", "_", cleaned).strip("_-")
    return cleaned[:32]


def _hash_pin(pin: str) -> str:
    clean = (pin or "").strip()
    if len(clean) < 4 or len(clean) > 32:
        raise ValueError("PIN veya parola en az 4, en fazla 32 karakter olmalıdır.")
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", clean.encode("utf-8"), salt.encode("utf-8"), 120_000).hex()
    return f"pbkdf2_sha256${salt}${digest}"


def _verify_pin_hash(pin: str, stored_hash: str) -> bool:
    if not stored_hash:
        return True
    parts = stored_hash.split("$")
    if len(parts) != 3 or parts[0] != "pbkdf2_sha256":
        return False
    _, salt, expected_hex = parts
    actual_hex = hashlib.pbkdf2_hmac(
        "sha256", (pin or "").strip().encode("utf-8"), salt.encode("utf-8"), 120_000
    ).hex()
    return hmac.compare_digest(actual_hex, expected_hex)


def validate_profile_id(profile_id: Optional[str], allow_shared: bool = False) -> str:
    """Kullanıcı/profil kimliğini güvenli slug biçiminde doğrular."""
    pid = (profile_id or DEFAULT_PROFILE_ID).strip().lower()
    if allow_shared and pid == SHARED_SCOPE:
        return SHARED_SCOPE
    if pid == SHARED_SCOPE and not allow_shared:
        raise ValueError("'shared' kapsamı bu işlem için geçerli bir kullanıcı profili değildir.")
    if not _PROFILE_ID_RE.match(pid):
        raise ValueError(
            f"Geçersiz profil kimliği: '{pid}'. Yalnızca küçük harf, rakam, '_' veya '-' (2-32 karakter) kullanılabilir."
        )
    return pid


class DatabaseManager:
    """Gökbörü AI v3.0 çoklu kullanıcı izolasyonlu SQLite veri, hafıza ve telemetri yöneticisi."""

    def __init__(self, db_path: str = "gokboru.db") -> None:
        self.db_path = assert_safe_db_path(db_path)
        self._is_memory = db_path == ":memory:"
        self._mem_conn: Optional[sqlite3.Connection] = None

        if not self._is_memory:
            parent_dir = Path(db_path).parent
            if str(parent_dir) not in ("", "."):
                parent_dir.mkdir(parents=True, exist_ok=True)
            existing = Path(self.db_path).is_file()
            _turso_pull_if_missing(self.db_path)
            if existing and Path(str(self.db_path)+".snapshot-head").is_file():
                _turso_schedule_push(self.db_path)
        else:
            self._mem_conn = self._create_connection()

        self._init_schema()
        self._seed_default_users()
        self._seed_yunus_isolated_profile()
        self.cleanup_latex_ban_lessons()

    def _create_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA busy_timeout = 5000;")
        if not self._is_memory:
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute("PRAGMA synchronous = NORMAL;")
        return conn

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = self._mem_conn if self._is_memory and self._mem_conn is not None else self._create_connection()
        changed = False
        try:
            yield conn
            changed = conn.total_changes > 0
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            if not self._is_memory:
                conn.close()
        if changed and not self._is_memory:
            _turso_schedule_push(self.db_path)

    def close(self) -> None:
        if self._mem_conn is not None:
            self._mem_conn.close()
            self._mem_conn = None

    def _table_columns(self, conn: sqlite3.Connection, table_name: str) -> set:
        rows = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
        return {r["name"] for r in rows}

    def _init_schema(self) -> None:
        schema_sql = """
        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            initials TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'Beta Kullanıcısı',
            greeting_name TEXT NOT NULL,
            default_city TEXT NOT NULL DEFAULT 'İzmir',
            pin_hash TEXT NOT NULL DEFAULT '',
            is_admin INTEGER NOT NULL DEFAULT 0,
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS notebooks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            profile_id TEXT NOT NULL DEFAULT 'yunus',
            name TEXT NOT NULL,
            description TEXT DEFAULT '',
            is_shared INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            UNIQUE(profile_id, name)
        );

        CREATE TABLE IF NOT EXISTS notebook_pages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            notebook_id INTEGER NOT NULL,
            profile_id TEXT NOT NULL DEFAULT 'yunus',
            title TEXT NOT NULL,
            content TEXT NOT NULL DEFAULT '',
            auto_generated INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (notebook_id) REFERENCES notebooks(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS chats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            profile_id TEXT NOT NULL DEFAULT 'yunus',
            notebook_id INTEGER,
            title TEXT NOT NULL,
            is_pinned INTEGER NOT NULL DEFAULT 0,
            rolling_summary TEXT NOT NULL DEFAULT '',
            parent_chat_id INTEGER,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (notebook_id) REFERENCES notebooks(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id INTEGER NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            meta_json TEXT DEFAULT '{}',
            created_at TEXT NOT NULL,
            FOREIGN KEY (chat_id) REFERENCES chats(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS core_profile (
            profile_id TEXT NOT NULL DEFAULT 'yunus',
            key TEXT NOT NULL,
            value TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (profile_id, key)
        );

        CREATE TABLE IF NOT EXISTS memories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            profile_id TEXT NOT NULL DEFAULT 'yunus',
            category TEXT NOT NULL DEFAULT 'general',
            topic TEXT NOT NULL,
            content TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'active',
            importance INTEGER NOT NULL DEFAULT 3,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS lessons_learned (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            profile_id TEXT NOT NULL DEFAULT 'yunus',
            rule_text TEXT NOT NULL,
            source_note TEXT DEFAULT '',
            active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS documents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            profile_id TEXT NOT NULL DEFAULT 'yunus',
            chat_id INTEGER,
            notebook_id INTEGER,
            filename TEXT NOT NULL,
            file_type TEXT NOT NULL,
            mime_type TEXT DEFAULT 'text/plain',
            raw_path TEXT DEFAULT '',
            content TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (chat_id) REFERENCES chats(id) ON DELETE CASCADE,
            FOREIGN KEY (notebook_id) REFERENCES notebooks(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS document_chunks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            document_id INTEGER NOT NULL,
            chunk_index INTEGER NOT NULL,
            location_label TEXT DEFAULT '',
            content TEXT NOT NULL,
            FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS predictions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            profile_id TEXT NOT NULL DEFAULT 'yunus',
            topic TEXT NOT NULL,
            prediction_text TEXT NOT NULL,
            probability REAL NOT NULL,
            target_date TEXT DEFAULT '',
            outcome INTEGER,
            brier_score REAL,
            resolution_note TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            resolved_at TEXT DEFAULT ''
        );

        CREATE TABLE IF NOT EXISTS study_cards (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            profile_id TEXT NOT NULL DEFAULT 'yunus',
            notebook_id INTEGER,
            concept TEXT NOT NULL,
            question TEXT NOT NULL,
            answer TEXT NOT NULL,
            stability REAL NOT NULL DEFAULT 1.0,
            difficulty REAL NOT NULL DEFAULT 5.0,
            reps INTEGER NOT NULL DEFAULT 0,
            lapses INTEGER NOT NULL DEFAULT 0,
            next_review_at TEXT NOT NULL,
            last_reviewed_at TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            FOREIGN KEY (notebook_id) REFERENCES notebooks(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS knowledge_edges (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            profile_id TEXT NOT NULL DEFAULT 'yunus',
            source_node TEXT NOT NULL,
            relation TEXT NOT NULL,
            target_node TEXT NOT NULL,
            weight INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            UNIQUE(profile_id, source_node, relation, target_node)
        );

        CREATE TABLE IF NOT EXISTS async_jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            profile_id TEXT NOT NULL DEFAULT 'yunus',
            notebook_id INTEGER,
            query TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'queued',
            progress_note TEXT DEFAULT 'Sıraya alındı',
            result_page_id INTEGER,
            error_text TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            finished_at TEXT DEFAULT ''
        );

        CREATE TABLE IF NOT EXISTS telemetry_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            profile_id TEXT NOT NULL DEFAULT 'yunus',
            event_type TEXT NOT NULL,
            severity TEXT NOT NULL DEFAULT 'info',
            model_used TEXT DEFAULT '',
            mode TEXT DEFAULT '',
            latency_ms INTEGER DEFAULT 0,
            summary TEXT NOT NULL DEFAULT '',
            details_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS beta_feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            profile_id TEXT NOT NULL DEFAULT 'yunus',
            category TEXT NOT NULL DEFAULT 'bug',
            message TEXT NOT NULL,
            context_json TEXT NOT NULL DEFAULT '{}',
            status TEXT NOT NULL DEFAULT 'open',
            created_at TEXT NOT NULL
        );
        """
        with self._connect() as conn:
            conn.executescript(schema_sql)
            self._migrate_existing_tables(conn)
            conn.executescript(
                """
                CREATE INDEX IF NOT EXISTS idx_users_active ON users(is_active, is_admin DESC, created_at ASC);
                CREATE INDEX IF NOT EXISTS idx_notebooks_profile ON notebooks(profile_id, is_shared, id);
                CREATE INDEX IF NOT EXISTS idx_pages_notebook ON notebook_pages(notebook_id, updated_at DESC);
                CREATE INDEX IF NOT EXISTS idx_chats_profile ON chats(profile_id, is_pinned DESC, updated_at DESC);
                CREATE INDEX IF NOT EXISTS idx_messages_chat ON messages(chat_id, id);
                CREATE INDEX IF NOT EXISTS idx_memories_profile ON memories(profile_id, status, importance DESC);
                CREATE INDEX IF NOT EXISTS idx_lessons_profile ON lessons_learned(profile_id, active);
                CREATE INDEX IF NOT EXISTS idx_docs_profile ON documents(profile_id, notebook_id, chat_id);
                CREATE INDEX IF NOT EXISTS idx_chunks_doc ON document_chunks(document_id, chunk_index);
                CREATE INDEX IF NOT EXISTS idx_cards_due ON study_cards(profile_id, next_review_at);
                CREATE INDEX IF NOT EXISTS idx_jobs_profile ON async_jobs(profile_id, status, id DESC);
                CREATE INDEX IF NOT EXISTS idx_telemetry_time ON telemetry_events(created_at DESC, event_type);
                CREATE INDEX IF NOT EXISTS idx_feedback_status ON beta_feedback(status, id DESC);
                """
            )

    def _migrate_existing_tables(self, conn: sqlite3.Connection) -> None:
        nb_cols = self._table_columns(conn, "notebooks")
        if "profile_id" not in nb_cols:
            conn.execute("ALTER TABLE notebooks ADD COLUMN profile_id TEXT NOT NULL DEFAULT 'yunus'")
        if "is_shared" not in nb_cols:
            conn.execute("ALTER TABLE notebooks ADD COLUMN is_shared INTEGER NOT NULL DEFAULT 0")

        chat_cols = self._table_columns(conn, "chats")
        if "profile_id" not in chat_cols:
            conn.execute("ALTER TABLE chats ADD COLUMN profile_id TEXT NOT NULL DEFAULT 'yunus'")
        if "rolling_summary" not in chat_cols:
            conn.execute("ALTER TABLE chats ADD COLUMN rolling_summary TEXT NOT NULL DEFAULT ''")
        if "parent_chat_id" not in chat_cols:
            conn.execute("ALTER TABLE chats ADD COLUMN parent_chat_id INTEGER")

        doc_cols = self._table_columns(conn, "documents")
        if "profile_id" not in doc_cols:
            conn.execute("ALTER TABLE documents ADD COLUMN profile_id TEXT NOT NULL DEFAULT 'yunus'")
        if "mime_type" not in doc_cols:
            conn.execute("ALTER TABLE documents ADD COLUMN mime_type TEXT DEFAULT 'text/plain'")
        if "raw_path" not in doc_cols:
            conn.execute("ALTER TABLE documents ADD COLUMN raw_path TEXT DEFAULT ''")

        if "profile_id" not in self._table_columns(conn, "memories"):
            conn.execute("ALTER TABLE memories ADD COLUMN profile_id TEXT NOT NULL DEFAULT 'yunus'")
        msg_cols = self._table_columns(conn, "messages")
        if "status" not in msg_cols:
            conn.execute("ALTER TABLE messages ADD COLUMN status TEXT NOT NULL DEFAULT 'completed'")
        if "target_user_message_id" not in msg_cols:
            conn.execute("ALTER TABLE messages ADD COLUMN target_user_message_id INTEGER")

    def _seed_default_users(self) -> None:
        now = _utc_now()
        with self._connect() as conn:
            cur_del = conn.execute("DELETE FROM users WHERE id = 'samet'")
            removed_legacy = (cur_del.rowcount or 0) > 0
            for u in DEFAULT_PROFILES_SEED:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO users
                    (id, name, initials, role, greeting_name, default_city, pin_hash, is_admin, is_active, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, '', ?, 1, ?)
                    """,
                    (u["id"], u["name"], u["initials"], u["role"], u["greeting_name"], u["default_city"], u["is_admin"], now),
                )
        if removed_legacy:
            try:
                _turso_schedule_push(self.db_path)
            except Exception:
                pass

    def _seed_yunus_isolated_profile(self) -> None:
        """
        Yunus Emre Kuşdil'in eksiksiz çekirdek profilini ve kırmızı çizgi protokollerini
        YALNIZCA profile_id='yunus' için izole kayıt olarak yükler.
        Eski Faz 3 kısa metinleri varsa otomatik olarak Faz 3.5 eksiksiz sürüme yükseltir;
        ancak kullanıcının elle yaptığı özel değişiklikleri asla ezmez.
        """
        now = _utc_now()
        with self._connect() as conn:
            for key, value in YUNUS_ISOLATED_CORE_PROFILE.items():
                row = conn.execute(
                    "SELECT value FROM core_profile WHERE profile_id = 'yunus' AND key = ?",
                    (key,),
                ).fetchone()
                if row is None:
                    conn.execute(
                        """
                        INSERT INTO core_profile (profile_id, key, value, updated_at)
                        VALUES ('yunus', ?, ?, ?)
                        """,
                        (key, value, now),
                    )
                else:
                    existing_val = str(row["value"] or "").strip()
                    legacy_val = _LEGACY_YUNUS_CORE_V3.get(key, "").strip()
                    if not existing_val or (legacy_val and existing_val == legacy_val):
                        conn.execute(
                            """
                            UPDATE core_profile
                            SET value = ?, updated_at = ?
                            WHERE profile_id = 'yunus' AND key = ?
                            """,
                            (value, now, key),
                        )

            existing_rules = {
                _turkish_lower(str(r["rule_text"] or ""))
                for r in conn.execute("SELECT rule_text FROM lessons_learned WHERE profile_id = 'yunus'").fetchall()
            }
            for rule in YUNUS_ISOLATED_REDLINE_RULES:
                if _turkish_lower(rule) not in existing_rules:
                    conn.execute(
                        """
                        INSERT INTO lessons_learned (profile_id, rule_text, source_note, active, created_at)
                        VALUES ('yunus', ?, 'Yunus Çekirdek Kırmızı Çizgi', 1, ?)
                        """,
                        (rule, now),
                    )
                    existing_rules.add(_turkish_lower(rule))

    def cleanup_latex_ban_lessons(self) -> int:
        deleted = 0
        with self._connect() as conn:
            rows = conn.execute("SELECT id, rule_text FROM lessons_learned").fetchall()
            to_delete: List[int] = []
            for r in rows:
                low = _turkish_lower(str(r["rule_text"] or ""))
                if "latex" in low or "\\frac" in low or "\\sqrt" in low:
                    to_delete.append(int(r["id"]))
            for lid in to_delete:
                cur = conn.execute("DELETE FROM lessons_learned WHERE id = ?", (lid,))
                deleted += cur.rowcount
        return deleted

    # =========================================================================
    # 0. ÇOKLU KULLANICI YÖNETİMİ VE PIN KORUMASI (15-16+ BETA ÖLÇEĞİ)
    # =========================================================================

    @staticmethod
    def _serialize_user(row: sqlite3.Row) -> Dict[str, Any]:
        return {
            "id": row["id"],
            "name": row["name"],
            "initials": row["initials"],
            "role": row["role"],
            "greeting_name": row["greeting_name"],
            "default_city": row["default_city"],
            "is_admin": bool(row["is_admin"]),
            "has_pin": bool(row["pin_hash"]),
            "created_at": row["created_at"],
        }

    def list_profiles(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM users WHERE is_active = 1 ORDER BY is_admin DESC, created_at ASC, id ASC"
            ).fetchall()
            return [self._serialize_user(r) for r in rows]

    def get_user(self, profile_id: str) -> Optional[Dict[str, Any]]:
        pid = validate_profile_id(profile_id)
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE id = ? AND is_active = 1", (pid,)).fetchone()
            return self._serialize_user(row) if row else None

    def get_profile_meta(self, profile_id: str) -> Dict[str, Any]:
        pid = validate_profile_id(profile_id)
        user = self.get_user(pid)
        if user:
            return user
        raise ValueError(f"Kayıtlı kullanıcı bulunamadı: {pid}")

    def create_user(
        self,
        name: str,
        user_id: Optional[str] = None,
        role: str = "Beta Kullanıcısı",
        greeting_name: Optional[str] = None,
        default_city: str = "İzmir",
        pin: Optional[str] = None,
        is_admin: bool = False,
    ) -> Dict[str, Any]:
        clean_name = (name or "").strip()
        if len(clean_name) < 2:
            raise ValueError("Kullanıcı adı en az 2 karakter olmalıdır.")

        slug = _slugify_user_id(user_id or clean_name)
        pid = validate_profile_id(slug)

        parts = [p for p in clean_name.split() if p]
        initials = (parts[0][0] + (parts[-1][0] if len(parts) > 1 else parts[0][1:2])).upper()[:2]
        greet = (greeting_name or parts[0]).strip()
        pin_hash = _hash_pin(pin) if (pin and pin.strip()) else ""

        with self._connect() as conn:
            exists = conn.execute("SELECT id FROM users WHERE id = ?", (pid,)).fetchone()
            if exists:
                raise ValueError(f"'{pid}' kimliğine sahip bir kullanıcı zaten var.")
            conn.execute(
                """
                INSERT INTO users
                (id, name, initials, role, greeting_name, default_city, pin_hash, is_admin, is_active, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (
                    pid,
                    clean_name[:80],
                    initials,
                    (role or "Beta Kullanıcısı").strip()[:80],
                    greet[:40],
                    (default_city or "İzmir").strip()[:40],
                    pin_hash,
                    1 if is_admin else 0,
                    _utc_now(),
                ),
            )
            row = conn.execute("SELECT * FROM users WHERE id = ?", (pid,)).fetchone()
            return self._serialize_user(row)

    def verify_user_pin(self, profile_id: str, pin: str) -> bool:
        pid = validate_profile_id(profile_id)
        with self._connect() as conn:
            row = conn.execute("SELECT pin_hash FROM users WHERE id = ? AND is_active = 1", (pid,)).fetchone()
            if not row:
                raise ValueError("Kullanıcı bulunamadı.")
            return _verify_pin_hash(pin, str(row["pin_hash"] or ""))

    def set_user_pin(
        self,
        profile_id: str,
        new_pin: Optional[str],
        current_pin: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Kullanıcının PIN kilidini koyar, değiştirir veya (new_pin='' ise) kaldırır."""
        pid = validate_profile_id(profile_id)
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE id = ? AND is_active = 1", (pid,)).fetchone()
            if not row:
                raise ValueError("Kullanıcı bulunamadı.")
            existing_hash = str(row["pin_hash"] or "")
            if existing_hash and not _verify_pin_hash(current_pin or "", existing_hash):
                raise ValueError("Mevcut PIN hatalı.")

            new_hash = _hash_pin(new_pin) if (new_pin and new_pin.strip()) else ""
            conn.execute("UPDATE users SET pin_hash = ? WHERE id = ?", (new_hash, pid))
            return {"profile_id": pid, "has_pin": bool(new_hash)}

    def delete_user(self, profile_id: str) -> bool:
        pid = validate_profile_id(profile_id)
        if pid == DEFAULT_PROFILE_ID:
            raise ValueError("Ana yönetici profili silinemez.")
        with self._connect() as conn:
            cur = conn.execute("UPDATE users SET is_active = 0 WHERE id = ?", (pid,))
            return cur.rowcount > 0

    # =========================================================================
    # 1. NOT DEFTERLERİ VE YAŞAYAN NOT SAYFALARI (ORTAK ALAN DESTEKLİ)
    # =========================================================================

    def create_notebook(
        self,
        name: str,
        description: str = "",
        profile_id: str = DEFAULT_PROFILE_ID,
        is_shared: bool = False,
    ) -> int:
        pid = SHARED_SCOPE if is_shared else validate_profile_id(profile_id)
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("Not defteri adı boş olamaz.")
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO notebooks (profile_id, name, description, is_shared, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (pid, clean_name, description.strip(), 1 if is_shared else 0, _utc_now()),
            )
            return int(cur.lastrowid)

    def list_notebooks(self, profile_id: str = DEFAULT_PROFILE_ID) -> List[Dict[str, Any]]:
        pid = validate_profile_id(profile_id)
        sql = """
        SELECT n.*,
               (SELECT COUNT(*) FROM documents d
                WHERE d.notebook_id = n.id AND d.chat_id IS NULL) AS doc_count,
               (SELECT COUNT(*) FROM notebook_pages p
                WHERE p.notebook_id = n.id) AS page_count
        FROM notebooks n
        WHERE n.profile_id = ? OR n.is_shared = 1
        ORDER BY n.is_shared DESC, n.id ASC
        """
        with self._connect() as conn:
            return [dict(r) for r in conn.execute(sql, (pid,)).fetchall()]

    def delete_notebook(self, notebook_id: int, profile_id: str = DEFAULT_PROFILE_ID) -> bool:
        pid = validate_profile_id(profile_id)
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM notebooks WHERE id = ? AND (profile_id = ? OR is_shared = 1)",
                (notebook_id, pid),
            )
            return cur.rowcount > 0

    def upsert_notebook_page(
        self,
        notebook_id: int,
        title: str,
        content: str,
        profile_id: str = DEFAULT_PROFILE_ID,
        page_id: Optional[int] = None,
        auto_generated: bool = False,
    ) -> int:
        pid = validate_profile_id(profile_id, allow_shared=True)
        clean_title = title.strip() or "Adsız Not"
        now = _utc_now()
        with self._connect() as conn:
            if page_id is not None:
                cur = conn.execute(
                    """
                    UPDATE notebook_pages
                    SET title = ?, content = ?, updated_at = ?
                    WHERE id = ? AND notebook_id = ?
                    """,
                    (clean_title, content, now, page_id, notebook_id),
                )
                if cur.rowcount > 0:
                    return page_id
            cur = conn.execute(
                """
                INSERT INTO notebook_pages (notebook_id, profile_id, title, content, auto_generated, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (notebook_id, pid, clean_title, content, 1 if auto_generated else 0, now, now),
            )
            return int(cur.lastrowid)

    def list_notebook_pages(self, notebook_id: int) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM notebook_pages WHERE notebook_id = ? ORDER BY updated_at DESC, id DESC",
                (notebook_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def delete_notebook_page(self, page_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM notebook_pages WHERE id = ?", (page_id,))
            return cur.rowcount > 0

    # =========================================================================
    # 2. SOHBETLER, KAYAN ÖZET, DALLANDIRMA VE MESAJ DÜZENLEME TEMİZLİĞİ
    # =========================================================================

    def create_chat(
        self,
        title: str = "Yeni Sohbet",
        notebook_id: Optional[int] = None,
        profile_id: str = DEFAULT_PROFILE_ID,
        parent_chat_id: Optional[int] = None,
    ) -> int:
        pid = validate_profile_id(profile_id)
        now = _utc_now()
        clean_title = title.strip() or "Yeni Sohbet"
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO chats (profile_id, notebook_id, title, is_pinned, rolling_summary, parent_chat_id, created_at, updated_at)
                VALUES (?, ?, ?, 0, '', ?, ?, ?)
                """,
                (pid, notebook_id, clean_title, parent_chat_id, now, now),
            )
            return int(cur.lastrowid)

    def get_chat(self, chat_id: int, profile_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            if profile_id is not None:
                pid = validate_profile_id(profile_id)
                row = conn.execute(
                    "SELECT * FROM chats WHERE id = ? AND profile_id = ?",
                    (chat_id, pid),
                ).fetchone()
            else:
                row = conn.execute("SELECT * FROM chats WHERE id = ?", (chat_id,)).fetchone()
            return dict(row) if row else None

    def list_chats(
        self,
        notebook_id: Optional[int] = None,
        profile_id: str = DEFAULT_PROFILE_ID,
    ) -> List[Dict[str, Any]]:
        pid = validate_profile_id(profile_id)
        with self._connect() as conn:
            if notebook_id is not None:
                rows = conn.execute(
                    """
                    SELECT * FROM chats
                    WHERE profile_id = ? AND notebook_id = ?
                    ORDER BY is_pinned DESC, updated_at DESC, id DESC
                    """,
                    (pid, notebook_id),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT * FROM chats
                    WHERE profile_id = ?
                    ORDER BY is_pinned DESC, updated_at DESC, id DESC
                    """,
                    (pid,),
                ).fetchall()
            return [dict(r) for r in rows]

    def update_rolling_summary(self, chat_id: int, summary: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE chats SET rolling_summary = ?, updated_at = ? WHERE id = ?",
                (summary.strip(), _utc_now(), chat_id),
            )

    def fork_chat(
        self,
        source_chat_id: int,
        profile_id: str = DEFAULT_PROFILE_ID,
        up_to_message_id: Optional[int] = None,
        new_title: Optional[str] = None,
    ) -> int:
        pid = validate_profile_id(profile_id)
        src = self.get_chat(source_chat_id, profile_id=pid)
        if not src:
            raise ValueError("Dallandırılacak kaynak sohbet bulunamadı.")

        title = (new_title or f"Dal: {src['title']}").strip()[:100]
        new_chat_id = self.create_chat(
            title=title,
            notebook_id=src.get("notebook_id"),
            profile_id=pid,
            parent_chat_id=source_chat_id,
        )
        if src.get("rolling_summary"):
            self.update_rolling_summary(new_chat_id, src["rolling_summary"])

        msgs = self.get_messages(source_chat_id)
        for m in msgs:
            self.add_message(new_chat_id, m["role"], m["content"], meta=m.get("meta"))
            if up_to_message_id is not None and m["id"] == up_to_message_id:
                break
        return new_chat_id

    def toggle_pin_chat(self, chat_id: int, is_pinned: bool, profile_id: str = DEFAULT_PROFILE_ID) -> bool:
        pid = validate_profile_id(profile_id)
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE chats SET is_pinned = ? WHERE id = ? AND profile_id = ?",
                (1 if is_pinned else 0, chat_id, pid),
            )
            return cur.rowcount > 0

    def rename_chat(self, chat_id: int, new_title: str, profile_id: Optional[str] = None) -> bool:
        clean_title = new_title.strip()
        if not clean_title:
            raise ValueError("Sohbet başlığı boş olamaz.")
        with self._connect() as conn:
            if profile_id is not None:
                pid = validate_profile_id(profile_id)
                cur = conn.execute(
                    "UPDATE chats SET title = ?, updated_at = ? WHERE id = ? AND profile_id = ?",
                    (clean_title, _utc_now(), chat_id, pid),
                )
            else:
                cur = conn.execute(
                    "UPDATE chats SET title = ?, updated_at = ? WHERE id = ?",
                    (clean_title, _utc_now(), chat_id),
                )
            return cur.rowcount > 0

    def delete_chat(self, chat_id: int, profile_id: str = DEFAULT_PROFILE_ID) -> bool:
        pid = validate_profile_id(profile_id)
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM chats WHERE id = ? AND profile_id = ?", (chat_id, pid))
            return cur.rowcount > 0

    def add_message(
        self,
        chat_id: int,
        role: str,
        content: str,
        meta: Optional[Dict[str, Any]] = None,
    ) -> int:
        if role not in VALID_ROLES:
            raise ValueError(f"Geçersiz rol: {role}")
        if not content or not content.strip():
            raise ValueError("Mesaj içeriği boş olamaz.")

        now = _utc_now()
        meta_str = json.dumps(meta or {}, ensure_ascii=False)
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO messages (chat_id, role, content, meta_json, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (chat_id, role, content, meta_str, now),
            )
            conn.execute("UPDATE chats SET updated_at = ? WHERE id = ?", (now, chat_id))
            return int(cur.lastrowid)

    def add_assistant_draft(
        self,
        chat_id: int,
        target_user_message_id: int,
        meta: Optional[Dict[str, Any]] = None,
    ) -> int:
        """Faz 48: Kullanıcı mesajıyla atomik eşleşen streaming asistan taslak satırı açar."""
        now = _utc_now()
        meta_obj = dict(meta or {})
        meta_obj["status"] = "streaming"
        meta_obj["target_user_message_id"] = int(target_user_message_id)
        meta_str = json.dumps(meta_obj, ensure_ascii=False)
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO messages (chat_id, role, content, meta_json, created_at, status, target_user_message_id)
                VALUES (?, 'assistant', '', ?, ?, 'streaming', ?)
                """,
                (chat_id, meta_str, now, int(target_user_message_id)),
            )
            conn.execute("UPDATE chats SET updated_at = ? WHERE id = ?", (now, chat_id))
            return int(cur.lastrowid)

    def finalize_assistant_draft(
        self,
        message_id: int,
        content: str,
        status: str = "completed",
        meta: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """Faz 48: Streaming taslağını completed veya interrupted olarak kesinleştirir."""
        safe_status = status if status in ("completed", "interrupted", "streaming", "failed") else "interrupted"
        safe_content = (content or "").strip()
        if not safe_content:
            safe_content = (
                "Yanıt akışı tamamlanmadan kesildi; tekrar deneyebilirsiniz."
                if safe_status == "interrupted"
                else "Yanıt üretilemedi."
            )
        now = _utc_now()
        with self._connect() as conn:
            row = conn.execute("SELECT chat_id, meta_json, target_user_message_id FROM messages WHERE id = ?", (message_id,)).fetchone()
            if not row:
                return False
            try:
                merged_meta = json.loads(row["meta_json"] or "{}")
            except Exception:
                merged_meta = {}
            if meta:
                merged_meta.update(meta)
            merged_meta["status"] = safe_status
            if row["target_user_message_id"] is not None:
                merged_meta["target_user_message_id"] = int(row["target_user_message_id"])
            conn.execute(
                """
                UPDATE messages
                SET content = ?, meta_json = ?, status = ?
                WHERE id = ?
                """,
                (safe_content, json.dumps(merged_meta, ensure_ascii=False), safe_status, message_id),
            )
            conn.execute("UPDATE chats SET updated_at = ? WHERE id = ?", (now, int(row["chat_id"])))
            return True

    def delete_messages_from(
        self,
        chat_id: int,
        message_id: int,
        profile_id: Optional[str] = None,
    ) -> int:
        chat_row = self.get_chat(chat_id, profile_id=profile_id)
        if not chat_row:
            raise ValueError("Bu profile ait sohbet bulunamadı.")

        with self._connect() as conn:
            target = conn.execute(
                "SELECT id FROM messages WHERE id = ? AND chat_id = ?",
                (message_id, chat_id),
            ).fetchone()
            if not target:
                raise ValueError("Düzenlenecek mesaj bu sohbette bulunamadı.")

            cur = conn.execute(
                "DELETE FROM messages WHERE chat_id = ? AND id >= ?",
                (chat_id, message_id),
            )
            conn.execute("UPDATE chats SET updated_at = ? WHERE id = ?", (_utc_now(), chat_id))
            return int(cur.rowcount)

    def get_messages(self, chat_id: int, limit: Optional[int] = None) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            if limit is not None and limit > 0:
                rows = conn.execute(
                    """
                    SELECT * FROM (
                        SELECT * FROM messages WHERE chat_id = ? ORDER BY id DESC LIMIT ?
                    ) ORDER BY id ASC
                    """,
                    (chat_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM messages WHERE chat_id = ? ORDER BY id ASC",
                    (chat_id,),
                ).fetchall()

        results: List[Dict[str, Any]] = []
        for r in rows:
            item = dict(r)
            try:
                item["meta"] = json.loads(item.pop("meta_json") or "{}")
            except json.JSONDecodeError:
                item["meta"] = {}
            results.append(item)
        return results

    # =========================================================================
    # 3. HAFIZA, ÇEKİRDEK PROFİL VE HATA/KURAL ANAYASASI (TAM İZOLE)
    # =========================================================================

    def set_core_profile(self, key: str, value: str, profile_id: str = DEFAULT_PROFILE_ID) -> None:
        pid = validate_profile_id(profile_id)
        clean_key = key.strip()
        if not clean_key:
            raise ValueError("Profil anahtarı boş olamaz.")
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO core_profile (profile_id, key, value, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(profile_id, key) DO UPDATE
                SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (pid, clean_key, value.strip(), _utc_now()),
            )

    def get_core_profile(self, profile_id: str = DEFAULT_PROFILE_ID) -> Dict[str, str]:
        pid = validate_profile_id(profile_id)
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT key, value FROM core_profile WHERE profile_id = ? ORDER BY key ASC",
                (pid,),
            ).fetchall()
            return {r["key"]: r["value"] for r in rows}

    def add_memory(
        self,
        topic: str,
        content: str,
        category: str = "general",
        importance: int = 3,
        status: str = "active",
        profile_id: str = DEFAULT_PROFILE_ID,
    ) -> int:
        pid = validate_profile_id(profile_id)
        if category not in VALID_MEMORY_CATEGORIES:
            category = "general"
        if status not in VALID_MEMORY_STATUSES:
            status = "active"
        if not topic.strip() or not content.strip():
            raise ValueError("Hafıza başlığı ve içeriği boş olamaz.")

        now = _utc_now()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO memories (profile_id, category, topic, content, status, importance, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (pid, category, topic.strip(), content.strip(), status, max(1, min(5, int(importance))), now, now),
            )
            return int(cur.lastrowid)

    def list_memories(
        self,
        status: Optional[str] = "active",
        category: Optional[str] = None,
        query: Optional[str] = None,
        limit: int = 60,
        profile_id: str = DEFAULT_PROFILE_ID,
    ) -> List[Dict[str, Any]]:
        pid = validate_profile_id(profile_id)
        clauses = ["profile_id = ?"]
        params: List[Any] = [pid]
        if status:
            clauses.append("status = ?")
            params.append(status)
        if category:
            clauses.append("category = ?")
            params.append(category)

        sql = f"SELECT * FROM memories WHERE {' AND '.join(clauses)} ORDER BY importance DESC, updated_at DESC, id DESC"
        with self._connect() as conn:
            rows = [dict(r) for r in conn.execute(sql, params).fetchall()]

        if query and query.strip():
            q_norm = _turkish_lower(query.strip())
            rows = [
                r for r in rows
                if q_norm in _turkish_lower(r["topic"]) or q_norm in _turkish_lower(r["content"])
            ]
        return rows[:limit]

    def update_memory(
        self,
        memory_id: int,
        topic: Optional[str] = None,
        content: Optional[str] = None,
        status: Optional[str] = None,
        importance: Optional[int] = None,
        profile_id: str = DEFAULT_PROFILE_ID,
    ) -> bool:
        pid = validate_profile_id(profile_id)
        updates: List[str] = []
        params: List[Any] = []
        if topic is not None:
            updates.append("topic = ?")
            params.append(topic.strip())
        if content is not None:
            updates.append("content = ?")
            params.append(content.strip())
        if status is not None:
            if status not in VALID_MEMORY_STATUSES:
                raise ValueError(f"Geçersiz durum: {status}")
            updates.append("status = ?")
            params.append(status)
        if importance is not None:
            updates.append("importance = ?")
            params.append(max(1, min(5, int(importance))))
        if not updates:
            return False

        updates.append("updated_at = ?")
        params.extend([_utc_now(), memory_id, pid])
        with self._connect() as conn:
            cur = conn.execute(
                f"UPDATE memories SET {', '.join(updates)} WHERE id = ? AND profile_id = ?",
                params,
            )
            return cur.rowcount > 0

    def delete_memory(self, memory_id: int, profile_id: str = DEFAULT_PROFILE_ID) -> bool:
        pid = validate_profile_id(profile_id)
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM memories WHERE id = ? AND profile_id = ?", (memory_id, pid))
            return cur.rowcount > 0

    def add_lesson(
        self,
        rule_text: str,
        source_note: str = "",
        profile_id: str = DEFAULT_PROFILE_ID,
    ) -> int:
        pid = validate_profile_id(profile_id)
        clean = rule_text.strip()
        if not clean:
            raise ValueError("Kural metni boş olamaz.")
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO lessons_learned (profile_id, rule_text, source_note, active, created_at)
                VALUES (?, ?, ?, 1, ?)
                """,
                (pid, clean, source_note.strip(), _utc_now()),
            )
            return int(cur.lastrowid)

    def upsert_lesson(
        self,
        rule_text: str,
        source_note: str = "Doğrudan kullanıcı normu",
        profile_id: str = DEFAULT_PROFILE_ID,
    ) -> Tuple[int, bool]:
        """
        Kalıcı kural/norm ekler; aynı kural profilde zaten varsa mükerrer oluşturmaz.
        Dönüş: (lesson_id, yeni_eklendi_mi)
        """
        pid = validate_profile_id(profile_id)
        clean = re.sub(r"\s+", " ", (rule_text or "").strip())
        if len(clean) < 4:
            raise ValueError("Kural metni en az 4 karakter olmalıdır.")
        target_norm = _turkish_lower(clean)

        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, rule_text, active FROM lessons_learned WHERE profile_id = ?",
                (pid,),
            ).fetchall()
            for r in rows:
                if _turkish_lower(str(r["rule_text"] or "").strip()) == target_norm:
                    if not r["active"]:
                        conn.execute("UPDATE lessons_learned SET active = 1 WHERE id = ?", (r["id"],))
                    return int(r["id"]), False

            cur = conn.execute(
                """
                INSERT INTO lessons_learned (profile_id, rule_text, source_note, active, created_at)
                VALUES (?, ?, ?, 1, ?)
                """,
                (pid, clean[:500], (source_note or "").strip()[:200], _utc_now()),
            )
            return int(cur.lastrowid), True

    def list_lessons(self, profile_id: str = DEFAULT_PROFILE_ID, active_only: bool = True) -> List[Dict[str, Any]]:
        pid = validate_profile_id(profile_id)
        where = "profile_id = ? AND active = 1" if active_only else "profile_id = ?"
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM lessons_learned WHERE {where} ORDER BY id DESC",
                (pid,),
            ).fetchall()
            return [dict(r) for r in rows]

    def delete_lesson(self, lesson_id: int, profile_id: str = DEFAULT_PROFILE_ID) -> bool:
        pid = validate_profile_id(profile_id)
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM lessons_learned WHERE id = ? AND profile_id = ?",
                (lesson_id, pid),
            )
            return cur.rowcount > 0

    # =========================================================================
    # 4. BELGELER (TAM PDF / GÖRSEL / KOD + RAG PARÇALARI)
    # =========================================================================

    def save_document(
        self,
        filename: str,
        file_type: str,
        content: str,
        chunks: List[Tuple[str, str]],
        chat_id: Optional[int] = None,
        notebook_id: Optional[int] = None,
        profile_id: str = DEFAULT_PROFILE_ID,
        mime_type: str = "text/plain",
        raw_path: str = "",
    ) -> int:
        pid = validate_profile_id(profile_id, allow_shared=True)
        if not filename.strip():
            raise ValueError("Dosya adı boş olamaz.")

        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO documents (profile_id, chat_id, notebook_id, filename, file_type, mime_type, raw_path, content, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (pid, chat_id, notebook_id, filename.strip(), file_type.strip(), mime_type, raw_path, content, _utc_now()),
            )
            doc_id = int(cur.lastrowid)

            chunk_rows = [
                (doc_id, idx, label, chunk_text)
                for idx, (label, chunk_text) in enumerate(chunks)
                if chunk_text.strip()
            ]
            if chunk_rows:
                conn.executemany(
                    """
                    INSERT INTO document_chunks (document_id, chunk_index, location_label, content)
                    VALUES (?, ?, ?, ?)
                    """,
                    chunk_rows,
                )
            return doc_id

    def list_documents(
        self,
        chat_id: Optional[int] = None,
        notebook_id: Optional[int] = None,
        profile_id: str = DEFAULT_PROFILE_ID,
        notebook_permanent_only: bool = False,
        include_content: bool = False,
    ) -> List[Dict[str, Any]]:
        pid = validate_profile_id(profile_id)
        clauses = ["(profile_id = ? OR profile_id = 'shared')"]
        params: List[Any] = [pid]

        if chat_id is not None and notebook_id is not None:
            clauses.append("(chat_id = ? OR (notebook_id = ? AND chat_id IS NULL))")
            params.extend([chat_id, notebook_id])
        elif chat_id is not None:
            clauses.append("chat_id = ?")
            params.append(chat_id)
        elif notebook_id is not None:
            clauses.append("notebook_id = ?")
            params.append(notebook_id)
            if notebook_permanent_only:
                clauses.append("chat_id IS NULL")

        cols = "id, profile_id, chat_id, notebook_id, filename, file_type, mime_type, raw_path, created_at"
        if include_content:
            cols += ", content"

        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT {cols} FROM documents WHERE {' AND '.join(clauses)} ORDER BY id DESC",
                params,
            ).fetchall()
            return [dict(r) for r in rows]

    def delete_document(self, doc_id: int, profile_id: str = DEFAULT_PROFILE_ID) -> bool:
        pid = validate_profile_id(profile_id)
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM documents WHERE id = ? AND (profile_id = ? OR profile_id = 'shared')",
                (doc_id, pid),
            )
            return cur.rowcount > 0

    def get_document_chunks(
        self,
        chat_id: Optional[int] = None,
        notebook_id: Optional[int] = None,
        profile_id: str = DEFAULT_PROFILE_ID,
    ) -> List[Dict[str, Any]]:
        pid = validate_profile_id(profile_id)
        clauses = ["(d.profile_id = ? OR d.profile_id = 'shared')"]
        params: List[Any] = [pid]

        if chat_id is not None and notebook_id is not None:
            clauses.append("(d.chat_id = ? OR (d.notebook_id = ? AND d.chat_id IS NULL))")
            params.extend([chat_id, notebook_id])
        elif chat_id is not None:
            clauses.append("d.chat_id = ?")
            params.append(chat_id)
        elif notebook_id is not None:
            clauses.append("d.notebook_id = ?")
            params.append(notebook_id)

        sql = f"""
        SELECT c.id, c.document_id, d.filename, d.file_type, d.mime_type, d.raw_path,
               c.chunk_index, c.location_label, c.content
        FROM document_chunks c
        JOIN documents d ON d.id = c.document_id
        WHERE {' AND '.join(clauses)}
        ORDER BY c.document_id ASC, c.chunk_index ASC
        """
        with self._connect() as conn:
            return [dict(r) for r in conn.execute(sql, params).fetchall()]

    # =========================================================================
    # 5. TAHMİN GÜNLÜĞÜ (BRIER KALİBRASYONU), SINAV KARTI, KAVRAM AĞI & UYURKEN ARA
    # =========================================================================

    def add_prediction(
        self,
        topic: str,
        prediction_text: str,
        probability: float,
        target_date: str = "",
        profile_id: str = DEFAULT_PROFILE_ID,
    ) -> int:
        pid = validate_profile_id(profile_id)
        prob = max(0.0, min(1.0, float(probability)))
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO predictions (profile_id, topic, prediction_text, probability, target_date, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (pid, topic.strip(), prediction_text.strip(), prob, target_date.strip(), _utc_now()),
            )
            return int(cur.lastrowid)

    def resolve_prediction(
        self,
        prediction_id: int,
        outcome: int,
        resolution_note: str = "",
        profile_id: str = DEFAULT_PROFILE_ID,
    ) -> Dict[str, Any]:
        pid = validate_profile_id(profile_id)
        o_val = 1 if int(outcome) == 1 else 0
        with self._connect() as conn:
            row = conn.execute(
                "SELECT probability FROM predictions WHERE id = ? AND profile_id = ?",
                (prediction_id, pid),
            ).fetchone()
            if not row:
                raise ValueError("Tahmin kaydı bulunamadı.")
            brier = round((float(row["probability"]) - o_val) ** 2, 4)
            conn.execute(
                """
                UPDATE predictions
                SET outcome = ?, brier_score = ?, resolution_note = ?, resolved_at = ?
                WHERE id = ? AND profile_id = ?
                """,
                (o_val, brier, resolution_note.strip(), _utc_now(), prediction_id, pid),
            )
            return {"id": prediction_id, "outcome": o_val, "brier_score": brier}

    def list_predictions_with_stats(self, profile_id: str = DEFAULT_PROFILE_ID) -> Dict[str, Any]:
        pid = validate_profile_id(profile_id)
        with self._connect() as conn:
            rows = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM predictions WHERE profile_id = ? ORDER BY id DESC",
                    (pid,),
                ).fetchall()
            ]
        resolved = [r for r in rows if r["brier_score"] is not None]
        avg_brier = round(sum(r["brier_score"] for r in resolved) / len(resolved), 4) if resolved else None
        avg_conf = round(sum(r["probability"] for r in resolved) / len(resolved), 3) if resolved else None
        avg_hit = round(sum(r["outcome"] for r in resolved) / len(resolved), 3) if resolved else None
        overconfidence = round(avg_conf - avg_hit, 3) if (avg_conf is not None and avg_hit is not None) else None
        hit_rate_pct = round(avg_hit * 100.0, 1) if avg_hit is not None else None

        if avg_brier is None:
            cal_summary = "Henüz sonuçlanan tahmin yok; ilk öngörünü ekleyip sonucu işaretlediğinde isabet puanın hesaplanır."
        elif avg_brier <= 0.12:
            cal_summary = "Çok yüksek tahmin isabeti! Güven yüzden ile gerçekleşen sonuçlar çok iyi örtüşüyor."
        elif avg_brier <= 0.22:
            cal_summary = "İyi düzeyde kalibrasyon; tahminlerin rastgele şanstan belirgin biçimde daha isabetli."
        else:
            cal_summary = "Tahmin sapması yüksek; verdiğin güven yüzdelerini biraz daha temkinli ayarlayabilirsin."

        return {
            "predictions": rows,
            "stats": {
                "total": len(rows),
                "resolved": len(resolved),
                "avg_brier_score": avg_brier,
                "hit_rate_pct": hit_rate_pct,
                "overconfidence_gap": overconfidence,
                "calibration_summary": cal_summary,
            },
        }

    def add_study_card(
        self,
        concept: str,
        question: str,
        answer: str,
        notebook_id: Optional[int] = None,
        profile_id: str = DEFAULT_PROFILE_ID,
    ) -> int:
        pid = validate_profile_id(profile_id)
        now = datetime.now(timezone.utc)
        next_due = (now + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO study_cards
                (profile_id, notebook_id, concept, question, answer, stability, difficulty, reps, lapses, next_review_at, created_at)
                VALUES (?, ?, ?, ?, ?, 1.0, 5.0, 0, 0, ?, ?)
                """,
                (pid, notebook_id, concept.strip(), question.strip(), answer.strip(), next_due, _utc_now()),
            )
            return int(cur.lastrowid)

    def review_study_card(
        self,
        card_id: int,
        rating: int,
        profile_id: str = DEFAULT_PROFILE_ID,
    ) -> Dict[str, Any]:
        pid = validate_profile_id(profile_id)
        r_val = max(1, min(4, int(rating)))
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM study_cards WHERE id = ? AND profile_id = ?",
                (card_id, pid),
            ).fetchone()
            if not row:
                raise ValueError("Çalışma kartı bulunamadı.")

            stab = float(row["stability"])
            diff = float(row["difficulty"])
            reps = int(row["reps"])
            lapses = int(row["lapses"])

            if r_val == 1:
                lapses += 1
                stab = max(0.5, stab * 0.4)
                diff = min(10.0, diff + 1.0)
                interval_days = 0.5
            elif r_val == 2:
                reps += 1
                stab = max(1.0, stab * 1.35)
                diff = min(10.0, diff + 0.3)
                interval_days = stab
            elif r_val == 3:
                reps += 1
                stab = max(2.0, stab * (2.2 - diff * 0.06))
                diff = max(1.0, diff - 0.15)
                interval_days = stab
            else:
                reps += 1
                stab = max(4.0, stab * (3.0 - diff * 0.08))
                diff = max(1.0, diff - 0.4)
                interval_days = stab

            now = datetime.now(timezone.utc)
            next_due = (now + timedelta(days=interval_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
            conn.execute(
                """
                UPDATE study_cards
                SET stability = ?, difficulty = ?, reps = ?, lapses = ?, next_review_at = ?, last_reviewed_at = ?
                WHERE id = ? AND profile_id = ?
                """,
                (round(stab, 2), round(diff, 2), reps, lapses, next_due, _utc_now(), card_id, pid),
            )
            return {"id": card_id, "next_review_at": next_due, "stability_days": round(stab, 2)}

    def list_study_cards(self, profile_id: str = DEFAULT_PROFILE_ID, due_only: bool = False) -> List[Dict[str, Any]]:
        pid = validate_profile_id(profile_id)
        now_iso = _utc_now()
        with self._connect() as conn:
            if due_only:
                rows = conn.execute(
                    "SELECT * FROM study_cards WHERE profile_id = ? AND next_review_at <= ? ORDER BY next_review_at ASC",
                    (pid, now_iso),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM study_cards WHERE profile_id = ? ORDER BY next_review_at ASC",
                    (pid,),
                ).fetchall()
            return [dict(r) for r in rows]

    def add_knowledge_edge(
        self,
        source_node: str,
        relation: str,
        target_node: str,
        profile_id: str = DEFAULT_PROFILE_ID,
    ) -> None:
        pid = validate_profile_id(profile_id)
        s = source_node.strip()
        r = relation.strip() or "ilişkili"
        t = target_node.strip()
        if not s or not t or _turkish_lower(s) == _turkish_lower(t):
            return
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO knowledge_edges (profile_id, source_node, relation, target_node, weight, created_at)
                VALUES (?, ?, ?, ?, 1, ?)
                ON CONFLICT(profile_id, source_node, relation, target_node)
                DO UPDATE SET weight = weight + 1
                """,
                (pid, s, r, t, _utc_now()),
            )

    def get_knowledge_graph(self, profile_id: str = DEFAULT_PROFILE_ID) -> Dict[str, Any]:
        pid = validate_profile_id(profile_id)
        with self._connect() as conn:
            edges = [
                dict(r)
                for r in conn.execute(
                    "SELECT source_node, relation, target_node, weight FROM knowledge_edges WHERE profile_id = ? ORDER BY weight DESC LIMIT 120",
                    (pid,),
                ).fetchall()
            ]
        node_counts: Dict[str, int] = {}
        for e in edges:
            node_counts[e["source_node"]] = node_counts.get(e["source_node"], 0) + e["weight"]
            node_counts[e["target_node"]] = node_counts.get(e["target_node"], 0) + e["weight"]
        nodes = [{"id": name, "degree": deg} for name, deg in node_counts.items()]
        return {"nodes": nodes, "edges": edges}

    def create_async_job(
        self,
        query: str,
        profile_id: str = DEFAULT_PROFILE_ID,
        notebook_id: Optional[int] = None,
    ) -> int:
        pid = validate_profile_id(profile_id)
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO async_jobs (profile_id, notebook_id, query, status, progress_note, created_at)
                VALUES (?, ?, ?, 'queued', 'Araştırma kuyruğuna eklendi', ?)
                """,
                (pid, notebook_id, query.strip(), _utc_now()),
            )
            return int(cur.lastrowid)

    def update_async_job(
        self,
        job_id: int,
        status: str,
        progress_note: str = "",
        result_page_id: Optional[int] = None,
        error_text: str = "",
    ) -> None:
        finished_at = _utc_now() if status in ("done", "failed") else ""
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE async_jobs
                SET status = ?, progress_note = ?, result_page_id = COALESCE(?, result_page_id),
                    error_text = ?, finished_at = CASE WHEN ? != '' THEN ? ELSE finished_at END
                WHERE id = ?
                """,
                (status, progress_note, result_page_id, error_text, finished_at, finished_at, job_id),
            )

    def list_async_jobs(self, profile_id: str = DEFAULT_PROFILE_ID, limit: int = 20) -> List[Dict[str, Any]]:
        pid = validate_profile_id(profile_id)
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM async_jobs WHERE profile_id = ? ORDER BY id DESC LIMIT ?",
                (pid, limit),
            ).fetchall()
            return [dict(r) for r in rows]

    # =========================================================================
    # 6. CANLI BETA TELEMETRİ & GERİ BİLDİRİM KAYITLARI
    # =========================================================================

    def log_telemetry_event(
        self,
        profile_id: str,
        event_type: str,
        severity: str = "info",
        model_used: str = "",
        mode: str = "",
        latency_ms: int = 0,
        summary: str = "",
        details: Optional[Dict[str, Any]] = None,
    ) -> int:
        pid = validate_profile_id(profile_id)
        details_str = json.dumps(details or {}, ensure_ascii=False)
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO telemetry_events
                (profile_id, event_type, severity, model_used, mode, latency_ms, summary, details_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pid,
                    event_type.strip()[:60],
                    severity.strip()[:20],
                    model_used.strip()[:80],
                    mode.strip()[:30],
                    max(0, int(latency_ms)),
                    summary.strip()[:500],
                    details_str,
                    _utc_now(),
                ),
            )
            return int(cur.lastrowid)

    def list_telemetry_events(self, limit: int = 100, severity: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            if severity:
                rows = conn.execute(
                    "SELECT * FROM telemetry_events WHERE severity = ? ORDER BY id DESC LIMIT ?",
                    (severity, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM telemetry_events ORDER BY id DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        out: List[Dict[str, Any]] = []
        for r in rows:
            item = dict(r)
            try:
                item["details"] = json.loads(item.pop("details_json") or "{}")
            except json.JSONDecodeError:
                item["details"] = {}
            out.append(item)
        return out

    def add_beta_feedback(
        self,
        profile_id: str,
        message: str,
        category: str = "bug",
        context: Optional[Dict[str, Any]] = None,
    ) -> int:
        pid = validate_profile_id(profile_id)
        clean_msg = (message or "").strip()
        if len(clean_msg) < 3:
            raise ValueError("Geri bildirim metni en az 3 karakter olmalıdır.")
        cat = category.strip().lower() if category in ("bug", "idea", "ux", "quality") else "bug"
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO beta_feedback (profile_id, category, message, context_json, status, created_at)
                VALUES (?, ?, ?, ?, 'open', ?)
                """,
                (pid, cat, clean_msg[:2000], json.dumps(context or {}, ensure_ascii=False), _utc_now()),
            )
            return int(cur.lastrowid)

    def list_beta_feedback(self, status: Optional[str] = None, limit: int = 100) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            if status:
                rows = conn.execute(
                    "SELECT * FROM beta_feedback WHERE status = ? ORDER BY id DESC LIMIT ?",
                    (status, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM beta_feedback ORDER BY id DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        out: List[Dict[str, Any]] = []
        for r in rows:
            item = dict(r)
            try:
                item["context"] = json.loads(item.pop("context_json") or "{}")
            except json.JSONDecodeError:
                item["context"] = {}
            out.append(item)
        return out

    def resolve_beta_feedback(self, feedback_id: int, status: str = "resolved") -> bool:
        st = status if status in ("open", "resolved", "dismissed") else "resolved"
        with self._connect() as conn:
            cur = conn.execute("UPDATE beta_feedback SET status = ? WHERE id = ?", (st, feedback_id))
            return cur.rowcount > 0

    # =========================================================================
    # 7. PROFİL BAZLI HAFIZA YEDEKLEME VE GERİ YÜKLEME
    # =========================================================================

    def export_memory_bundle(self, profile_id: str = DEFAULT_PROFILE_ID) -> str:
        pid = validate_profile_id(profile_id)
        meta = self.get_profile_meta(pid)
        bundle = {
            "exported_at": _utc_now(),
            "version": "3.5",
            "profile_id": pid,
            "profile_name": meta["name"],
            "core_profile": self.get_core_profile(profile_id=pid),
            "memories": self.list_memories(status=None, limit=1000, profile_id=pid),
            "lessons_learned": self.list_lessons(profile_id=pid, active_only=False),
            "predictions": self.list_predictions_with_stats(profile_id=pid)["predictions"],
        }
        return json.dumps(bundle, ensure_ascii=False, indent=2)

    def import_memory_bundle(self, json_str: str, profile_id: str = DEFAULT_PROFILE_ID) -> Dict[str, int]:
        pid = validate_profile_id(profile_id)
        try:
            data = json.loads(json_str)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Geçersiz JSON formatı: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError("Hafıza paketi bir JSON nesnesi olmalıdır.")

        profile_count = 0
        for key, value in data.get("core_profile", {}).items():
            if isinstance(key, str) and key.strip() and value is not None:
                self.set_core_profile(key, str(value), profile_id=pid)
                profile_count += 1

        existing_topics = {
            _turkish_lower(m["topic"])
            for m in self.list_memories(status=None, limit=1000, profile_id=pid)
        }
        memory_count = 0
        for item in data.get("memories", []):
            if not isinstance(item, dict):
                continue
            topic = str(item.get("topic", "")).strip()
            content = str(item.get("content", "")).strip()
            if not topic or not content or _turkish_lower(topic) in existing_topics:
                continue
            self.add_memory(
                topic=topic,
                content=content,
                category=str(item.get("category", "general")),
                importance=int(item.get("importance", 3)),
                status=str(item.get("status", "active")),
                profile_id=pid,
            )
            existing_topics.add(_turkish_lower(topic))
            memory_count += 1

        lesson_count = 0
        for item in data.get("lessons_learned", []):
            rule = str(item.get("rule_text", "") if isinstance(item, dict) else item).strip()
            if len(rule) >= 4:
                _, created = self.upsert_lesson(rule, source_note="JSON İçe Aktarım", profile_id=pid)
                if created:
                    lesson_count += 1

        return {
            "core_profile_imported": profile_count,
            "memories_imported": memory_count,
            "lessons_imported": lesson_count,
        }


# =============================================================================
# DAHİLİ BİRİM TESTLERİ (FAZ 3.5 — PART 1 KABUL TESTİ)
# =============================================================================

def _run_self_tests() -> None:
    db = DatabaseManager(":memory:")
    try:
        # 1. Zengin Yunus izole profili & sıfır sızıntı doğrulaması
        yunus_prof = db.get_core_profile("yunus")
        samet_prof = db.get_core_profile("samet")
        assert len(yunus_prof) == 5, f"Beklenen 5 profil alanı, gelen: {len(yunus_prof)}"
        assert "yazilim_ve_arastirma_protokolu" in yunus_prof
        assert "EBSO" in yunus_prof["ekstra_notlar"] and "ÜRET-EM" in yunus_prof["projeler_ve_hedefler"]
        assert samet_prof == {}, "KRİTİK SIZINTI: Yunus profili Samet'e sızdı!"
        assert len(db.list_lessons("yunus")) >= 5 and len(db.list_lessons("samet")) == 0

        # 2. Eski Faz 3 kısa tohumundan otomatik yükseltme & özel kullanıcı düzenlemesini koruma testi
        db.set_core_profile("ekstra_notlar", _LEGACY_YUNUS_CORE_V3["ekstra_notlar"], profile_id="yunus")
        db.set_core_profile("kimlik_ve_egitim", "Özel elle düzenlenmiş metin", profile_id="yunus")
        db._seed_yunus_isolated_profile()
        refreshed = db.get_core_profile("yunus")
        assert "EBSO" in refreshed["ekstra_notlar"], "Eski Faz 3 alanı yükseltilemedi!"
        assert refreshed["kimlik_ve_egitim"] == "Özel elle düzenlenmiş metin", "Kullanıcının özel metni ezildi!"

        # 3. Çoklu Beta Kullanıcısı + PIN Koruması Testi
        ali = db.create_user(name="Ali Yılmaz", role="İktisat Beta Testçisi", pin="1923")
        assert ali["id"] == "ali_yilmaz" and ali["has_pin"] is True
        assert db.verify_user_pin("ali_yilmaz", "1923") is True
        assert db.verify_user_pin("ali_yilmaz", "0000") is False
        assert db.get_core_profile("ali_yilmaz") == {}

        # 4. upsert_lesson mükerrer önleme + LaTeX yasak temizliği testi
        l1, c1 = db.upsert_lesson("Kısa ve net örneklerle anlat.", profile_id="samet")
        l2, c2 = db.upsert_lesson("kısa ve net örneklerle anlat.", profile_id="samet")
        assert c1 is True and c2 is False and l1 == l2
        db.add_lesson("Ham LaTeX (\\frac) kullanma.", profile_id="samet")
        assert db.cleanup_latex_ban_lessons() == 1

        # 5. Hafıza izolasyonu + Mesaj düzenleme temizliği
        m_id = db.add_memory("Özel Makro Notu", "Yalnızca Yunus görür", category="course", importance=5, profile_id="yunus")
        assert db.update_memory(m_id, content="Güncellendi", profile_id="yunus") is True
        assert db.update_memory(m_id, content="Yetkisiz", profile_id="samet") is False

        c_y = db.create_chat("Yunus Sohbet", profile_id="yunus")
        db.add_message(c_y, "user", "Soru 1")
        db.add_message(c_y, "assistant", "Yanıt 1")
        m3 = db.add_message(c_y, "user", "Soru 2")
        db.add_message(c_y, "assistant", "Yanıt 2")
        assert db.delete_messages_from(c_y, m3, profile_id="yunus") == 2

        # 6. Tahmin Günlüğü (Brier) istatistik ve Türkçe özet doğrulaması
        p_id = db.add_prediction("TCMB Faiz", "Sabit kalır", 0.80, profile_id="yunus")
        res = db.resolve_prediction(p_id, 1, profile_id="yunus")
        assert abs(res["brier_score"] - 0.04) < 1e-6
        p_stats = db.list_predictions_with_stats("yunus")["stats"]
        assert p_stats["hit_rate_pct"] == 100.0
        assert "Çok yüksek tahmin isabeti" in p_stats["calibration_summary"]

        # 7. Telemetri ve Geri Bildirim Testi
        assert db.log_telemetry_event("ali_yilmaz", "turn_ok", latency_ms=900) > 0
        assert db.add_beta_feedback("ali_yilmaz", "Test geri bildirimi", category="idea") > 0

        # 8. Yedekleme/İçe Aktarım Testi
        bundle = db.export_memory_bundle("yunus")
        assert '"version": "3.5"' in bundle

        print("FAZ 3.5 — PART 1 (db.py — TAM YUNUS PROFİLİ + KALICI NORM + TAHMİN GÜNLÜĞÜ) TÜM TESTLER GEÇTİ (8/8)!")
    finally:
        db.close()


if __name__ == "__main__":
    _run_self_tests()