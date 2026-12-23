"""Synthetic visual-preview contracts; no SQLite, provider or external network."""
import importlib.util
import json
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def demo(tmp_path):
    spec = importlib.util.spec_from_file_location("demo_preview", ROOT / "scripts/demo_preview.py")
    module = importlib.util.module_from_spec(spec)
    with patch("sqlite3.connect", side_effect=AssertionError("database forbidden")), patch(
        "socket.socket.connect", side_effect=AssertionError("network forbidden")
    ):
        spec.loader.exec_module(module)
        static = tmp_path / "static"
        static.mkdir()
        (static / "index.html").write_bytes((ROOT / "gokboru/static/index.html").read_bytes())
        (static / "gb_utils.js").write_text("/* synthetic fixture */")
        (static / "generated_plots").mkdir()
        (static / "generated_plots/private.png").write_bytes(b"private")
        (tmp_path / "private.txt").write_text("private")
        (static / "theme_v8.css").symlink_to(tmp_path / "private.txt")
        with TestClient(module.create_demo_app(static, delay=0)) as client:
            yield client


def frames(response):
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert "no-transform" in response.headers["cache-control"]
    return [json.loads(x[6:]) for x in response.text.split("\n\n") if x.startswith("data: ")]


def new_chat(client):
    return client.post("/api/chats", json={"title": "Demo"}).json()["id"]


def test_existing_interface_and_initial_load(demo):
    response = demo.get("/")
    assert response.status_code == 200
    assert "demo-notice" in response.text and "messageInput" in response.text
    assert "worker-src 'none'" in response.headers["content-security-policy"]
    assert "connect-src 'self'" in response.headers["content-security-policy"]
    assert "no-store" in response.headers["cache-control"]
    assert demo.get("/api/health").json()["profiles"][0]["id"] == "demo"
    for key in ("notebooks", "memories", "lessons", "documents", "chats"):
        assert demo.get(f"/api/{key}").json() == {key: []}
    assert demo.get("/api/profile").json() == {"profile": {}}


@pytest.mark.parametrize("path", ["/static/generated_plots/private.png",
    "/static/theme_v8.css", "/static/%2e%2e/private.txt", "/static/.env", "/sw.js",
    "/api/models", "/api/admin/report", "/docs", "/openapi.json"])
def test_no_private_assets_or_production_routes(demo, path):
    assert demo.get(path).status_code == 404


def test_local_static_asset(demo):
    assert demo.get("/static/gb_utils.js").text == "/* synthetic fixture */"
    assert demo.post("/api/documents/upload", files={"file": ("a.txt", "secret")}).status_code in (404, 405)


@pytest.mark.parametrize("tier", ["yalin", "alaz", "kun"])
@pytest.mark.parametrize("scenario", ["demo normal", "demo yedek"])
def test_synthetic_success_persists_only_in_memory(demo, tier, scenario):
    chat_id = new_chat(demo)
    events = frames(demo.post(f"/api/chats/{chat_id}/stream",
                              json={"message": scenario, "tier": tier}))
    assert events[-1]["type"] == "done"
    done = events[-1]["payload"]
    assert done["tier"] == tier
    assert done["final_content"] == "".join(e["payload"] for e in events if e["type"] == "token")
    fallback = [e["payload"] for e in events if e["type"] == "status" and
                e["payload"].get("tool") == "fallback"]
    assert len(fallback) == int(scenario == "demo yedek")
    assert done["fallback_events"] == fallback
    assert done["raw_model"] == f"demo/{tier}-{'backup' if fallback else 'primary'}"
    rows = demo.get(f"/api/chats/{chat_id}/messages").json()["messages"]
    assert [r["role"] for r in rows] == ["user", "assistant"]
    assert rows[1]["id"] == done["message_id"]
    assert rows[1]["meta"]["fallback_events"] == fallback


def test_interruption_never_claims_completion(demo):
    chat_id = new_chat(demo)
    events = frames(demo.post(f"/api/chats/{chat_id}/stream",
                              json={"message": "demo kesinti", "tier": "kun"}))
    assert events[-1]["type"] == "error"
    assert not any(e["type"] == "done" for e in events)
    rows = demo.get(f"/api/chats/{chat_id}/messages").json()["messages"]
    assert [r["role"] for r in rows] == ["user"]


def test_invalid_chat_and_message(demo):
    assert demo.post("/api/chats/999/stream", json={"message": "demo normal"}).status_code == 404
    chat_id = new_chat(demo)
    for message in (" ", "x" * 2001):
        assert demo.post(f"/api/chats/{chat_id}/stream", json={"message": message}).status_code == 422
    assert demo.get(f"/api/chats/{chat_id}/messages").json()["messages"] == []
