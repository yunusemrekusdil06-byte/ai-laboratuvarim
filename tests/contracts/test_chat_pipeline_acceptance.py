"""Offline integration: real SSE worker, agent, router, provider decoder and SQLite.

No production app factory, credentials, provider traffic, or user data.
Only the provider HTTP response is simulated; the production test allowlist stays closed.
"""
import importlib
import io
import json
import os
from pathlib import Path
import urllib.error
from urllib.parse import urlsplit
from unittest.mock import patch

import pytest


ROUTES = {
    "yalin": ("groq", "qwen/qwen3.8-27b"),
    "alaz": ("groq", "openai/gpt-oss-120b"),
    "kun": ("openrouter", "nvidia/nemotron-3.5-super-vl:free"),
}
HOSTS = {"api.groq.com": "groq", "integrate.api.nvidia.com": "nvidia",
         "generativelanguage.googleapis.com": "gemini", "openrouter.ai": "openrouter"}
ANSWER = "Merhaba, size nasıl yardımcı olabilirim?"


@pytest.fixture
def pipeline(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "gokboru"))
    with patch.dict(os.environ, {"GOKBORU_DB_MODE": "test",
                                "GOKBORU_TEST_DB_ROOT": str(tmp_path),
                                "HOME": str(tmp_path), "PATH": os.defpath,
                                "MPLBACKEND": "Agg"}, clear=True), patch(
        "socket.socket.connect", side_effect=AssertionError("No network")
    ) as connect, patch("socket.socket.connect_ex", side_effect=AssertionError("No network")) as connect_ex, patch(
        "socket.getaddrinfo", side_effect=AssertionError("No DNS")
    ) as dns:
        main = importlib.import_module("app.main")
        core = importlib.import_module("app.agent_core")
        providers = importlib.import_module("app.providers")
        for module in (main, core, providers):
            monkeypatch.setattr(module, "load_all_env_keys",
                                lambda: pytest.fail("Credential loader forbidden"))
        with patch.object(main.DatabaseManager, "_seed_default_users"), patch.object(
                main.DatabaseManager, "_seed_yunus_isolated_profile"):
            db = main.DatabaseManager(str(tmp_path / "synthetic.db"))
        try:
            db.create_user("Sentetik Kullanıcı", user_id="synthetic")
            db.create_user("Diğer Kullanıcı", user_id="other")
            rt = providers.ModelRouter({p + "_API_KEY": "synthetic"
                                        for p in ("GROQ", "GEMINI", "NVIDIA", "OPENROUTER")})
            agent = core.GokboruAgent(db=db, router=rt)
            monkeypatch.setattr(core, "_RECENT_SUBMISSIONS", {})
            # Greetings exercise the real planner's no-tool shortcut.
            yield main, db, agent, providers
            assert not connect.called and not connect_ex.called and not dns.called
        finally:
            db.close()


def run(pipeline, tier, scenario, profile="synthetic"):
    main, db, agent, providers = pipeline
    chat = db.create_chat(title="Sentetik sohbet", profile_id="synthetic")
    calls = []
    unexpected = []

    def response(req, timeout):
        host = urlsplit(req.full_url).hostname
        pid = HOSTS.get(host)
        data = json.loads(req.data)
        if pid not in HOSTS.values():
            unexpected.append(host)
            raise AssertionError("Unexpected transport")
        model = data.get("model") or urlsplit(req.full_url).path.split("/models/")[-1].split(":")[0]
        calls.append((pid, model))
        if (scenario == "fallback" and pid == "groq") or (scenario == "kun_fallback" and pid == "openrouter"):
            raise urllib.error.HTTPError(req.full_url, 429, "synthetic", {}, None)
        if pid == "gemini":
            chunk = {"candidates": [{"content": {"parts": [{"text": ANSWER}]},
                                     "finishReason": "STOP"}]}
        else:
            choice = {"delta": {"content": ANSWER}}
            if scenario != "interrupted":
                choice["finish_reason"] = "stop"
            chunk = {"choices": [choice]}
        wire = "data: " + json.dumps(chunk) + "\n\n"
        if scenario == "kun_terminal_metadata":
            wire += "data: " + json.dumps({"choices": [{"index": 0, "delta": {"content": None}, "finish_reason": "stop"}],
                                           "usage": {"completion_tokens": 6}}) + "\n\ndata: [DONE]\n\n"
        return io.BytesIO(wire.encode())

    body = main.ChatMessageRequest(message="Merhaba", profile_id=profile,
                                   tier=tier, auto_extract_memory=False)
    with patch.object(providers.urllib.request, "urlopen", side_effect=response):
        frames = list(main._chat_stream_events(
            gokboru=agent, database=db, body=body, chat_id=chat, pid=profile,
            clean_msg=body.message, mode=body.mode, tier=body.tier, model_override=None))
    assert not unexpected
    events = [json.loads(f[6:]) for f in frames if f.startswith("data: ")]
    return events, db.get_messages(chat), calls, db.list_telemetry_events()


@pytest.mark.parametrize("tier", ROUTES)
def test_three_tiers_persist_same_completed_answer(pipeline, tier):
    events, rows, calls, telemetry = run(pipeline, tier, "success")
    assert calls == [ROUTES[tier]]
    assert [e["type"] for e in events].count("done") == 1
    assert events[-1]["type"] == "done"
    done = events[-1]["payload"]
    assert not any(e["type"] == "error" for e in events)
    assert [r["role"] for r in rows] == ["user", "assistant"]
    assert done["user_message_id"] == rows[0]["id"]
    assert done["message_id"] == rows[1]["id"]
    assert done["tier"] == rows[0]["meta"]["tier"] == tier
    assert done["raw_model"] == rows[1]["meta"]["raw_model"] == "/".join(ROUTES[tier])
    assert done["final_content"] == rows[1]["content"] == ANSWER
    assert "".join(e["payload"] for e in events if e["type"] == "token") == ANSWER
    assert telemetry[0]["event_type"] == "turn_ok"


def test_quota_fallback_persists_actual_same_tier_route(pipeline):
    events, rows, calls, telemetry = run(pipeline, "yalin", "fallback")
    assert calls == [ROUTES["yalin"], ("gemini", "gemini-3.5-flash-lite")]
    done = events[-1]["payload"]
    assert events[-1]["type"] == "done"
    assert done["raw_model"] == rows[1]["meta"]["raw_model"] == "gemini/gemini-3.5-flash-lite"
    assert done["tier"] == "yalin"
    assert done["final_content"] == rows[1]["content"] == ANSWER
    assert any(e["type"] == "status" and e["payload"].get("tool") == "fallback" for e in events)
    assert any(t["event_type"] == "provider_fallback" for t in telemetry)


def test_interrupted_provider_does_not_commit_assistant(pipeline):
    events, rows, calls, telemetry = run(pipeline, "alaz", "interrupted")
    assert calls == [ROUTES["alaz"]]
    assert events[-1]["type"] == "error"
    assert not any(e["type"] == "done" for e in events)
    assert [r["role"] for r in rows] == ["user"]
    assert telemetry[0]["event_type"] == "stream_error"


def test_foreign_profile_cannot_read_or_write_chat(pipeline):
    events, rows, calls, telemetry = run(pipeline, "alaz", "success", profile="other")
    assert not calls and not rows
    assert events[-1]["type"] == "error"
    assert not any(e["type"] == "done" for e in events)
    assert telemetry[0]["event_type"] == "stream_error"


def test_kun_post_stop_metadata_commits_answer(pipeline):
    events, rows, calls, telemetry = run(pipeline, "kun", "kun_terminal_metadata")
    assert calls == [ROUTES["kun"]]
    assert [e["type"] for e in events].count("done") == 1
    assert events[-1]["type"] == "done"
    assert rows[1]["content"] == events[-1]["payload"]["final_content"] == ANSWER
    assert rows[1]["meta"]["raw_model"] == "/".join(ROUTES["kun"])
    assert telemetry[0]["event_type"] == "turn_ok"


def test_kun_primary_quota_uses_only_same_tier_backup(pipeline):
    events, rows, calls, telemetry = run(pipeline, "kun", "kun_fallback")
    backup = ("nvidia", "nvidia/nemotron-3-ultra-550b-a55b")
    assert calls == [ROUTES["kun"], backup]
    assert events[-1]["type"] == "done"
    assert rows[1]["meta"]["raw_model"] == events[-1]["payload"]["raw_model"] == "/".join(backup)
    assert events[-1]["payload"]["tier"] == "kun"
    assert rows[1]["content"] == ANSWER
    assert any(t["event_type"] == "provider_fallback" for t in telemetry)
