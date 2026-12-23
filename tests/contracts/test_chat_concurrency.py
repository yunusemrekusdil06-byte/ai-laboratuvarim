"""Active-turn exclusivity in the real agent, without keys, network or database."""
import importlib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest


@pytest.fixture
def core_agent(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "gokboru"))
    core = importlib.import_module("app.agent_core")
    monkeypatch.setattr(core, "_RECENT_SUBMISSIONS", {})
    db = Mock()
    db.get_chat.return_value = {"title": "Synthetic title"}
    db.get_profile_meta.return_value = {}
    db.get_messages.return_value = []
    db.add_message.return_value = 17
    with patch("sqlite3.connect", side_effect=AssertionError("database")), patch(
        "socket.socket.connect", side_effect=AssertionError("network")
    ):
        agent = core.GokboruAgent(db=db, router=SimpleNamespace(keys={}), decision_gate=Mock())
        yield core, agent, db


@pytest.mark.parametrize("second", ["Birinci mesaj", "Farklı mesaj"])
def test_same_chat_rejects_second_turn_even_after_cooldown(core_agent, monkeypatch, second):
    core, agent, db = core_agent
    clock = Mock(return_value=100.0)
    monkeypatch.setattr(core.time, "monotonic", clock)
    first = agent.stream_reply(1, "Birinci mesaj")
    try:
        assert next(first)[0] == "user_saved"
        clock.return_value = 200.0
        other = agent.stream_reply(1, second)
        try:
            assert next(other)[0] == "error"
        finally:
            other.close()
        assert db.add_message.call_count == 1
    finally:
        first.close()
    retry = agent.stream_reply(1, "Yeni mesaj")
    try:
        assert next(retry)[0] == "user_saved"
    finally:
        retry.close()


def test_other_chat_is_not_globally_blocked(core_agent):
    _, agent, _ = core_agent
    first = agent.stream_reply(1, "Birinci mesaj")
    second = agent.stream_reply(2, "İkinci mesaj")
    try:
        assert next(first)[0] == "user_saved"
        assert next(second)[0] == "user_saved"
    finally:
        first.close()
        second.close()


def test_exception_releases_active_turn(core_agent):
    _, agent, db = core_agent
    db.get_chat.side_effect = RuntimeError("synthetic")
    with pytest.raises(RuntimeError):
        next(agent.stream_reply(1, "Birinci mesaj"))
    db.get_chat.side_effect = None
    retry = agent.stream_reply(1, "İkinci mesaj")
    try:
        assert next(retry)[0] == "user_saved"
    finally:
        retry.close()


def test_dedup_does_not_confuse_distinct_long_messages(core_agent):
    core, _, _ = core_agent
    prefix = "a" * 400
    assert core._register_or_reject_duplicate(9, prefix + "X")
    assert core._register_or_reject_duplicate(9, prefix + "Y")
    assert not core._register_or_reject_duplicate(9, prefix + "X")
