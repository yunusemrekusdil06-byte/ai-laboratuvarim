from __future__ import annotations

import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
GOKBORU_DIR = REPO_ROOT / "gokboru"
if str(GOKBORU_DIR) not in sys.path:
    sys.path.insert(0, str(GOKBORU_DIR))

from app.db import DatabaseManager  # noqa: E402
from app.turso_sync import (  # noqa: E402
    is_turso_configured,
    normalize_turso_http_url,
    pull_if_missing,
    push_snapshot,
    turso_status,
)


def test_render_yaml_is_valid_free_plan_with_zero_hardcoded_secrets():
    render_file = REPO_ROOT / "render.yaml"
    assert render_file.is_file()
    cfg = yaml.safe_load(render_file.read_text(encoding="utf-8"))
    services = cfg.get("services") or []
    assert len(services) == 1
    svc = services[0]
    assert svc["plan"] == "free"
    assert svc["healthCheckPath"] == "/api/health"
    assert "$PORT" in svc["startCommand"]

    env_map = {e["key"]: e for e in svc.get("envVars") or []}
    for secret_key in (
        "TURSO_DATABASE_URL",
        "TURSO_AUTH_TOKEN",
        "GEMINI_API_KEY",
        "CARTESIA_API_KEY",
        "ELEVENLABS_API_KEY",
    ):
        assert secret_key in env_map
        assert env_map[secret_key].get("sync") is False
        assert "value" not in env_map[secret_key]


def test_turso_url_normalization_and_disabled_when_unset():
    assert normalize_turso_http_url("libsql://gokboru-yunus.turso.io") == "https://gokboru-yunus.turso.io/v2/pipeline"
    assert normalize_turso_http_url("https://gokboru.turso.io/") == "https://gokboru.turso.io/v2/pipeline"
    assert is_turso_configured({}) is False
    st = turso_status({})
    assert st["configured"] is False


def test_turso_push_and_pull_roundtrip_preserves_memories_across_ephemeral_restart(tmp_path):
    src_db = tmp_path / "before_sleep.db"
    restored_db = tmp_path / "after_wake.db"

    db1 = DatabaseManager(str(src_db))
    db1.add_memory(
        category="project",
        topic="Turso Kalici Hafiza Testi",
        content="Render uyusa bile bu hafiza kaybolmaz.",
        profile_id="yunus",
    )

    cloud_store: dict[str, list[str]] = {}
    captured_auth: dict[str, str] = {}

    def fake_turso_transport(url: str, token: str, body: dict, timeout_s: float) -> dict:
        captured_auth["url"] = url
        captured_auth["token"] = token
        reqs = body.get("requests") or []
        results = []
        for req in reqs:
            if req.get("type") != "execute":
                continue
            stmt = req.get("stmt") or {}
            sql = str(stmt.get("sql") or "")
            if "INSERT INTO gokboru_cloud_snapshots" in sql:
                args = stmt.get("args") or []
                cloud_store["row"] = [a["value"] for a in args]
                results.append({"type": "ok", "response": {"type": "execute", "result": {"rows": []}}})
            elif "SELECT payload_b64" in sql:
                row = cloud_store.get("row")
                rows = [[{"type": "text", "value": v} for v in row]] if row else []
                results.append({"type": "ok", "response": {"type": "execute", "result": {"rows": rows}}})
            else:
                results.append({"type": "ok", "response": {"type": "execute", "result": {"rows": []}}})
        return {"results": results}

    fake_env = {
        "TURSO_DATABASE_URL": "libsql://gokboru-demo.turso.io",
        "TURSO_AUTH_TOKEN": "fake-turso-jwt-token",
    }

    assert push_snapshot(src_db, env=fake_env, transport=fake_turso_transport, force=True) is True
    assert captured_auth["url"] == "https://gokboru-demo.turso.io/v2/pipeline"
    assert captured_auth["token"] == "fake-turso-jwt-token"

    assert not restored_db.exists()
    assert pull_if_missing(restored_db, env=fake_env, transport=fake_turso_transport, force=True) is True
    assert restored_db.is_file()

    db2 = DatabaseManager(str(restored_db))
    mems = db2.list_memories(profile_id="yunus")
    assert any("Turso Kalici Hafiza Testi" in str(m.get("topic", "")) for m in mems)
