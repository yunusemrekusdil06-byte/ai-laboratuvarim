"""Faz 15 — Persistent Inline Chart Storage & Raw Python Code Sanitizer.

Fixes two major UX issues reported by Yunus Bey:
  1. Charts disappearing when reopening a chat -> persisted in SQLite `chat_charts`
     keyed by (chat_id, message_id) and returned cleanly on chat reload.
  2. Raw 'Grafik Python kodu' code blocks leaking into chat -> stripped cleanly
     when a rendered inline chart payload exists.
"""
from __future__ import annotations

import json
import re
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

DEFAULT_DB_PATH = Path(__file__).resolve().parents[1] / "data" / "charts_v4.db"

_RAW_CHART_CODE_RE = re.compile(
    r"(?is)(?:grafik\s+python\s+kodu\s*:?\s*)?```python\s*[^`]*?(?:matplotlib|pyplot|plt\.|plotly)[^`]*?```"
)


def strip_raw_chart_python_code(text: str) -> str:
    """Remove accidental raw matplotlib/plotly Python dumps from user-facing chat text."""
    if not text:
        return ""
    cleaned = _RAW_CHART_CODE_RE.sub("", text)
    cleaned = re.sub(r"(?im)^\s*grafik\s+python\s+kodu\s*:?\s*$", "", cleaned)
    return re.sub(r"\n{3,}", "\n\n", cleaned).strip()


class ChartPersistenceStore:
    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.db_path = Path(db_path or DEFAULT_DB_PATH)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS chat_charts (
                    chart_id TEXT PRIMARY KEY,
                    chat_id TEXT NOT NULL,
                    message_id TEXT NOT NULL,
                    title TEXT NOT NULL DEFAULT '',
                    chart_type TEXT NOT NULL DEFAULT 'svg',
                    spec_json TEXT NOT NULL DEFAULT '{}',
                    svg_markup TEXT NOT NULL DEFAULT '',
                    png_data_uri TEXT NOT NULL DEFAULT '',
                    created_at INTEGER NOT NULL
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_chat_charts_chat ON chat_charts(chat_id, created_at)")

    def save_chart(
        self,
        chat_id: str,
        message_id: str,
        *,
        title: str = "",
        chart_type: str = "svg",
        spec: Optional[Dict[str, Any]] = None,
        svg_markup: str = "",
        png_data_uri: str = "",
    ) -> Dict[str, Any]:
        cid = f"cht_{uuid.uuid4().hex[:12]}"
        now = int(time.time())
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO chat_charts (chart_id, chat_id, message_id, title, chart_type, spec_json, svg_markup, png_data_uri, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (cid, str(chat_id), str(message_id), title, chart_type, json.dumps(spec or {}, ensure_ascii=False), svg_markup, png_data_uri, now),
            )
        return {
            "chart_id": cid,
            "chat_id": str(chat_id),
            "message_id": str(message_id),
            "title": title,
            "chart_type": chart_type,
            "spec": spec or {},
            "svg_markup": svg_markup,
            "png_data_uri": png_data_uri,
            "created_at": now,
        }

    def list_charts_for_chat(self, chat_id: str) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM chat_charts WHERE chat_id = ? ORDER BY created_at ASC",
                (str(chat_id),),
            ).fetchall()
        out: List[Dict[str, Any]] = []
        for r in rows:
            try:
                spec = json.loads(r["spec_json"] or "{}")
            except Exception:
                spec = {}
            out.append(
                {
                    "chart_id": r["chart_id"],
                    "chat_id": r["chat_id"],
                    "message_id": r["message_id"],
                    "title": r["title"],
                    "chart_type": r["chart_type"],
                    "spec": spec,
                    "svg_markup": r["svg_markup"],
                    "png_data_uri": r["png_data_uri"],
                    "created_at": r["created_at"],
                }
            )
        return out


chart_store = ChartPersistenceStore()
