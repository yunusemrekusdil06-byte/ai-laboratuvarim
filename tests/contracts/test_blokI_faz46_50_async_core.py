"""Blok I (Faz 46–50) Sözleşme Testleri: Acil Kanamayı Durdurma.

Kapsam:
- Faz 46: scripts/verify_live_models.py --dry-run şeması ve anahtar maskeleme
- Faz 47: FastAPI lifespan paylaşımlı httpx.AsyncClient + havuzlu HTTP istemcisi
- Faz 48: chat_id kilidi + atomik asistan taslak satırı + kesintide interrupted kapanışı (sıfır yetim mesaj)
- Faz 49: SQLite WAL + busy_timeout=5000 ve SSE Cache-Control: no-cache, no-transform + X-Accel-Buffering: no
- Faz 50: inspect_chart_with_vision varsayılan kapalı (512 MB Render OOM kalkanı)
"""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "gokboru"))

from app import agent_core, chart_studio, chat_lock, http_client  # noqa: E402
from app.agent_core import GokboruAgent  # noqa: E402
from app.db import DatabaseManager  # noqa: E402
from app.main import create_app  # noqa: E402
from app.providers import ModelRouter  # noqa: E402


def test_faz46_verify_live_models_dry_run_and_masking(monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyFAKE_TEST_SECRET_KEY_1234567890")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_FAKE_TEST_GROQ_SECRET_9876543210")
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)

    proc = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "verify_live_models.py"), "--dry-run", "--json"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "FAKE_TEST_SECRET_KEY" not in proc.stdout
    assert "FAKE_TEST_GROQ_SECRET" not in proc.stdout
    data = json.loads(proc.stdout)
    assert data["schema_version"] == "verify_live_models_v1"
    assert data["dry_run"] is True
    by_name = {p["provider"]: p for p in data["providers"]}
    assert set(by_name.keys()) == {"gemini", "groq", "openrouter", "cloudflare"}
    assert by_name["gemini"]["ok"] is True
    assert by_name["groq"]["ok"] is True
    assert by_name["openrouter"]["configured"] is False


def test_faz47_lifespan_shared_httpx_client(tmp_path: Path) -> None:
    db = DatabaseManager(tmp_path / "faz47.db")
    app = create_app(db=db, uploads_dir=tmp_path / "uploads")
    with TestClient(app) as client:
        assert hasattr(app.state, "http_client")
        assert app.state.http_client is not None
        assert not app.state.http_client.is_closed
        resp = client.get("/api/health")
        assert resp.status_code == 200
    assert http_client._ASYNC_CLIENT is None


def test_faz48_atomic_draft_interrupted_and_chat_lock(tmp_path: Path, monkeypatch) -> None:
    chat_lock.clear_chat_locks()
    db = DatabaseManager(tmp_path / "faz48.db")
    chat_id = db.create_chat("Faz 48 Atomik Test")

    # 1) Kesinti / erken generator.close() senaryosunda yetim mesaj kalmamalı
    router = ModelRouter({})
    agent = GokboruAgent(db=db, router=router)

    def _boom_plan(*args, **kwargs):
        raise RuntimeError("Yapay bağlantı kopması")

    monkeypatch.setattr(agent, "_plan_tools_with_llm", _boom_plan)
    gen = agent.stream_reply(chat_id=chat_id, user_message="Carnot verimi nedir?", mode="fast", tier="yalin")
    first_ev = next(gen)
    assert first_ev[0] == "user_saved"
    assert first_ev[1].get("assistant_draft_id") is not None
    try:
        next(gen)
    except RuntimeError:
        pass

    msgs = db.get_messages(chat_id)
    assert len(msgs) == 2
    assert msgs[0]["role"] == "user"
    assert msgs[1]["role"] == "assistant"
    assert msgs[1]["status"] == "interrupted"
    assert msgs[1]["target_user_message_id"] == msgs[0]["id"]
    assert msgs[1]["content"].strip() != ""

    # 2) Aynı chat_id için kilit eşzamanlılığı sıralı tutmalı
    order = []

    def _worker(tag: str) -> None:
        with chat_lock.get_chat_thread_lock(chat_id):
            order.append(f"enter-{tag}")
            time.sleep(0.05)
            order.append(f"exit-{tag}")

    t1 = threading.Thread(target=_worker, args=("A",))
    t2 = threading.Thread(target=_worker, args=("B",))
    t1.start()
    time.sleep(0.01)
    t2.start()
    t1.join()
    t2.join()
    assert order in (["enter-A", "exit-A", "enter-B", "exit-B"], ["enter-B", "exit-B", "enter-A", "exit-A"])


def test_faz49_wal_pragma_and_sse_headers(tmp_path: Path, monkeypatch) -> None:
    db = DatabaseManager(tmp_path / "faz49.db")
    with db._connect() as conn:
        jm = conn.execute("PRAGMA journal_mode;").fetchone()[0]
        bt = conn.execute("PRAGMA busy_timeout;").fetchone()[0]
    assert str(jm).lower() == "wal"
    assert int(bt) >= 5000

    chat_id = db.create_chat("Faz 49 SSE Test")
    router = ModelRouter({})
    agent = GokboruAgent(db=db, router=router)

    def _fake_stream(*args, **kwargs):
        yield ("token", "Merhaba")
        yield ("done", {"message_id": 2, "user_message_id": 1, "final_content": "Merhaba", "model": "mock"})

    monkeypatch.setattr(agent, "stream_reply", _fake_stream)
    app = create_app(db=db, agent=agent, uploads_dir=tmp_path / "uploads")
    with TestClient(app) as client:
        resp = client.post(
            f"/api/chats/{chat_id}/stream",
            json={"message": "Selam", "mode": "fast", "tier": "yalin"},
        )
        assert resp.status_code == 200
        cc = resp.headers.get("cache-control", "").lower()
        assert "no-cache" in cc
        assert "no-transform" in cc
        assert resp.headers.get("x-accel-buffering", "").lower() == "no"


def test_faz50_vision_critic_disabled_by_default(monkeypatch) -> None:
    monkeypatch.delenv("ENABLE_CHART_VISION_CRITIC", raising=False)
    res = chart_studio.inspect_chart_with_vision(
        png_path=None,
        user_request="Arz ve talep dengesi çiz",
        png_bytes=b"\x89PNG\r\n\x1a\nfake",
    )
    assert res["skipped"] is True
    assert res["pass"] is True
    assert res["reason"] == "vision_critic_disabled_faz50"
