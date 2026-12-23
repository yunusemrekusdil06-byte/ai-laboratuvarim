"""Reject unknown explicit routing selectors before a chat can run."""
import importlib
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest


@pytest.fixture
def modules(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "gokboru"))
    main = importlib.import_module("app.main")
    core = importlib.import_module("app.agent_core")
    return main, core


@pytest.mark.parametrize("fields", [
    {"tier": "kunn"}, {"tier": ""}, {"tier": " "},
    {"mode": "depp"}, {"mode": ""}, {"mode": " "},
    {"tier": "unexpected", "mode": "deep"},
])
def test_invalid_selector_rejected_by_http_schema(modules, fields):
    main, _ = modules
    reached = Mock()
    api = FastAPI()

    @api.post("/synthetic")
    def endpoint(body: main.ChatMessageRequest):
        reached()
        return {"mode": body.mode, "tier": body.tier}

    with TestClient(api) as client:
        result = client.post("/synthetic", json={"message": "Sentetik", **fields})
    assert result.status_code == 422
    reached.assert_not_called()


@pytest.mark.parametrize("fields,expected", [
    ({}, ("fast", None)),
    ({"mode": "deep", "tier": None}, ("deep", None)),
    ({"mode": " DEEP ", "tier": " KUN "}, ("deep", "kun")),
    ({"mode": "fast", "tier": "yalin"}, ("fast", "yalin")),
])
def test_valid_schema_normalizes_without_changing_choice(modules, fields, expected):
    main, _ = modules
    body = main.ChatMessageRequest(message="Sentetik", **fields)
    assert (body.mode, body.tier) == expected


@pytest.mark.parametrize("mode,tier", [("depp", "kun"), ("fast", "kunn"), ("fast", "")])
def test_invalid_internal_request_rejected_before_db_and_router(modules, mode, tier):
    _, core = modules
    db = Mock()
    db.get_chat.side_effect = AssertionError("DB touched")
    router = Mock(keys={})
    agent = core.GokboruAgent(db=db, router=router, decision_gate=Mock())
    with patch("socket.socket.connect", side_effect=AssertionError("network")):
        with pytest.raises(ValueError):
            list(agent.stream_reply(1, "Sentetik", mode=mode, tier=tier))
    db.get_chat.assert_not_called()
    router.stream_smart.assert_not_called()


def test_explicit_slash_override_is_retained(modules):
    _, core = modules
    text, mode, forced, tier = core.parse_slash_command("/konsey Sentetik", "fast", "yalin")
    assert (text, mode, forced, tier) == ("Sentetik", "council", {}, "kun")
