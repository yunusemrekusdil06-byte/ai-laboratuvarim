"""Council final-answer contract using the real agent and runtime router."""
import importlib
from pathlib import Path
from unittest.mock import Mock, patch

import pytest


EXPECTED = {
    "yalin": ("groq/qwen/qwen3.8-27b", "gemini/gemini-3.5-flash-lite"),
    "alaz": ("groq/openai/gpt-oss-120b", "gemini/gemini-3-flash-preview"),
    "kun": ("openrouter/nvidia/nemotron-3.5-super-vl:free",
            "nvidia/nvidia/nemotron-3-ultra-550b-a55b"),
}


@pytest.fixture
def council(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "gokboru"))
    with patch("sqlite3.connect", side_effect=AssertionError("no database")), patch(
        "socket.socket.connect", side_effect=AssertionError("no network")
    ):
        core = importlib.import_module("app.agent_core")
        providers = importlib.import_module("app.providers")
        monkeypatch.setattr(providers, "load_all_env_keys", Mock(side_effect=AssertionError("real keys")))
        monkeypatch.setattr(providers.urllib.request, "urlopen", Mock(side_effect=AssertionError("network")))
        rt = providers.ModelRouter({
            provider + "_API_KEY": "synthetic"
            for provider in ("GROQ", "GEMINI", "NVIDIA", "OPENROUTER")
        })
        db = Mock()
        db.get_chat.return_value = {"title": "Sentetik sohbet"}
        db.get_profile_meta.return_value = {}
        db.get_messages.return_value = [{"role": "user", "content": "Önceki örnek"}]
        db.list_documents.return_value = []
        db.get_core_profile.return_value = {}
        db.list_memories.return_value = []
        db.list_lessons.return_value = []
        db.add_message.side_effect = [11, 12]
        agent = core.GokboruAgent(db=db, router=rt, decision_gate=Mock())
        monkeypatch.setattr(core, "_register_or_reject_duplicate", Mock(return_value=True))
        monkeypatch.setattr(core, "collect_google_academic_context", Mock(return_value=("", [], [])))
        monkeypatch.setattr(agent, "_plan_tools_with_llm", Mock(return_value=core.ToolPlan()))
        yield core, providers, rt, agent, db


@pytest.mark.parametrize("tier", EXPECTED)
@pytest.mark.parametrize("critic_state", ["success", "empty", "error"])
def test_council_keeps_draft_and_final_in_selected_tier(council, monkeypatch, tier, critic_state):
    _, p, rt, agent, db = council
    calls = []
    primary, backup = EXPECTED[tier]

    def stream(pid, **kw):
        pair = pid + "/" + kw["model"]
        synthesis = "Hakem eleştirisi:" in kw["messages"][-1]["content"]
        calls.append((pair, synthesis))
        if synthesis and pair == primary:
            raise p.ProviderError("synthetic quota", 429)
        yield "token", "Nihai sentetik yanıt." if synthesis else "Sentetik taslak."
        yield "usage", {"output_tokens": 3, "thought_tokens": 0}

    for pid, provider in rt.providers.items():
        def fake(*, _pid=pid, **kw):
            return stream(_pid, **kw)
        monkeypatch.setattr(provider, "stream_chat", fake)

    def critic(*args, **kwargs):
        # Deliberately alter the router's mutable metadata; the draft reply must
        # retain the actual draft route, not a later auxiliary call's route.
        rt.last_route_meta = {"tier": "foreign", "provider": "critic", "model": "not-the-answer"}
        if critic_state == "error":
            raise RuntimeError("synthetic critic failure")
        return ("critic/synthetic", "Sentetik eleştiri." if critic_state == "success" else "")

    monkeypatch.setattr(rt, "complete_second_opinion", Mock(side_effect=critic))
    events = list(agent.stream_reply(chat_id=1, user_message="Örnek açıklama",
                                     tier=tier, mode="council", auto_extract_memory=False))
    done = [value for kind, value in events if kind == "done"]
    assert len(done) == 1
    final = done[0]
    expected_model = backup if critic_state == "success" else primary
    expected_calls = [(primary, False)]
    if critic_state == "success":
        expected_calls += [(primary, True), (backup, True)]
    assert calls == expected_calls
    assert final["tier"] == final["route_meta"]["tier"] == tier
    assert final["raw_model"] == final["telemetry"]["model"] == expected_model
    assert final["route_meta"]["provider"] + "/" + final["route_meta"]["model"] == expected_model
    expected_text = "Nihai sentetik yanıt." if critic_state == "success" else "Sentetik taslak."
    assert final["final_content"] == expected_text
    assert "".join(value for kind, value in events if kind == "token") == expected_text
    unavailable = [value for kind, value in events if kind == "status"
                   and "Hakem doğrulaması yapılamadı" in value.get("label", "")]
    assert bool(unavailable) == (critic_state != "success")
    assert db.add_message.call_count == 2
    saved = db.add_message.call_args
    assert saved.args[1:3] == ("assistant", expected_text)
    assert saved.kwargs["meta"]["raw_model"] == expected_model


@pytest.mark.parametrize("tier", EXPECTED)
def test_council_preserves_explicit_model_override(council, monkeypatch, tier):
    _, _, rt, agent, _ = council
    calls = []
    override = EXPECTED[tier][1]
    for pid, provider in rt.providers.items():
        def fake(*, _pid=pid, **kw):
            calls.append(_pid + "/" + kw["model"])
            yield "token", "Sentetik cevap."
        monkeypatch.setattr(provider, "stream_chat", fake)
    monkeypatch.setattr(rt, "complete_second_opinion", Mock(return_value=("critic", "Eleştiri")))
    events = list(agent.stream_reply(chat_id=1, user_message="Örnek açıklama",
                                     tier=tier, mode="council", model_override=override,
                                     auto_extract_memory=False))
    final = dict(events)["done"]
    assert calls == [override, override]
    assert final["raw_model"] == override
    assert final["tier"] == final["route_meta"]["tier"] == tier


@pytest.mark.parametrize("tier", EXPECTED)
def test_council_exhausted_synthesis_never_switches_tier(council, monkeypatch, tier):
    _, p, rt, agent, db = council
    calls = []
    for pid, provider in rt.providers.items():
        def fake(*, _pid=pid, **kw):
            synthesis = "Hakem eleştirisi:" in kw["messages"][-1]["content"]
            calls.append((_pid + "/" + kw["model"], synthesis))
            if synthesis:
                raise p.ProviderError("synthetic quota", 429)
            yield "token", "Sentetik taslak."
        monkeypatch.setattr(provider, "stream_chat", fake)
    monkeypatch.setattr(rt, "complete_second_opinion", Mock(return_value=("critic", "Eleştiri")))
    with pytest.raises(RuntimeError, match="başarısız"):
        list(agent.stream_reply(chat_id=1, user_message="Örnek açıklama",
                                tier=tier, mode="council", auto_extract_memory=False))
    primary, backup = EXPECTED[tier]
    assert calls == [(primary, False), (primary, True), (backup, True)]
    assert db.add_message.call_count == 1  # only user message; no false successful answer


def test_slash_council_selects_kun(council, monkeypatch):
    _, _, rt, agent, _ = council
    calls = []
    for pid, provider in rt.providers.items():
        def fake(*, _pid=pid, **kw):
            calls.append(_pid + "/" + kw["model"])
            yield "token", "Sentetik cevap."
        monkeypatch.setattr(provider, "stream_chat", fake)
    monkeypatch.setattr(rt, "complete_second_opinion", Mock(return_value=("critic", "Eleştiri")))
    events = list(agent.stream_reply(chat_id=1, user_message="/konsey Örnek açıklama",
                                     tier="yalin", mode="fast", auto_extract_memory=False))
    final = dict(events)["done"]
    assert calls == [EXPECTED["kun"][0], EXPECTED["kun"][0]]
    assert final["tier"] == final["route_meta"]["tier"] == "kun"


@pytest.mark.parametrize("tier", EXPECTED)
def test_council_real_critic_uses_same_tier_and_different_provider(council, monkeypatch, tier):
    _, _, rt, agent, _ = council
    calls = []
    primary, backup = EXPECTED[tier]

    for pid, provider in rt.providers.items():
        def stream(*, _pid=pid, **kw):
            calls.append(("stream", _pid + "/" + kw["model"]))
            yield "token", "Sentetik taslak veya yanıt."
        def complete(*, _pid=pid, **kw):
            calls.append(("critic", _pid + "/" + kw["model"]))
            return "Sentetik eleştiri"
        monkeypatch.setattr(provider, "stream_chat", stream)
        monkeypatch.setattr(provider, "complete_chat", complete)

    events = list(agent.stream_reply(chat_id=1, user_message="Örnek açıklama",
                                     tier=tier, mode="council", auto_extract_memory=False))
    assert calls == [("stream", primary), ("critic", backup), ("stream", primary)]
    assert dict(events)["done"]["tier"] == tier


@pytest.mark.parametrize("missing,index", [("openrouter", 1), ("nvidia", 0)])
def test_council_real_unavailable_critic_returns_draft_without_synthesis(council, monkeypatch, missing, index):
    _, _, rt, agent, _ = council
    rt.providers.pop(missing)
    calls = []
    for pid, provider in rt.providers.items():
        def stream(*, _pid=pid, **kw):
            calls.append(("stream", _pid + "/" + kw["model"]))
            yield "token", "Sentetik taslak."
        def complete(*, _pid=pid, **kw):
            calls.append(("critic", _pid + "/" + kw["model"]))
            return "Unwanted"
        monkeypatch.setattr(provider, "stream_chat", stream)
        monkeypatch.setattr(provider, "complete_chat", complete)
    events = list(agent.stream_reply(chat_id=1, user_message="Örnek açıklama",
                                     tier="kun", mode="council", auto_extract_memory=False))
    assert calls == [("stream", EXPECTED["kun"][index])]
    assert dict(events)["done"]["final_content"] == "Sentetik taslak."
    assert any(kind == "status" and "Hakem doğrulaması yapılamadı" in value.get("label", "")
               for kind, value in events)
