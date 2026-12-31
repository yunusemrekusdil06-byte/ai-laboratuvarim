from pathlib import Path
import sys
from unittest.mock import MagicMock
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "gokboru"))
from app import agent_core as core


@pytest.mark.parametrize("tier", ["yalin", "alaz", "kun"])
@pytest.mark.parametrize("structured", [False, True])
@pytest.mark.parametrize("question", [
    "Reel alım gücünü hesapla: gelir %12, genel sepet %12, kişisel sepet %25",
    "Maaşım %12 arttı, fiyatlar %12 arttı, kişisel sepetim %25 arttı. Alım gücüm nasıl değişti?",
])
def test_income_chat(monkeypatch, tier, structured, question):
    monkeypatch.setattr(core, "_register_or_reject_duplicate", lambda *a: True)
    agent = MagicMock()
    agent.db.get_chat.return_value = {"title": "Yeni Sohbet"}
    agent.db.list_documents.return_value = []
    agent.db.get_core_profile.return_value = ""
    agent.db.list_memories.return_value = []
    agent.db.list_lessons.return_value = []
    agent.db.get_messages.return_value = []
    agent.router.stream_smart.side_effect = AssertionError("unexpected inference")
    if structured:
        question = "JSON: " + question
    events = list(core.GokboruAgent._stream_reply_locked(agent, 42, question, tier=tier))
    done = dict(events)["done"]
    if structured:
        import json
        assert json.loads(done["final_content"]) == {"genel": "+0.00", "kisisel": "-10.40", "fark": "+0.00"}
        assert "".join(value for kind, value in events if kind == "token") == done["final_content"]
    else:
        assert "%-10,40" in done["final_content"]
    assert done["final_content"] == agent.db.finalize_assistant_draft.call_args.args[1]
    assert done["telemetry"]["model_calls"] == []
    assert done["route_meta"]["attempts"] == 0
    agent._plan_tools_with_llm.assert_not_called()
    agent._generate_smart_title.assert_not_called()
    agent._post_turn_cognition.assert_not_called()


@pytest.mark.parametrize("tier", ["yalin", "alaz", "kun"])
def test_chat_correction_history(monkeypatch, tier):
    from scripts.verify_engine14 import correction_history, OPEN_CASES
    monkeypatch.setattr(core, "_register_or_reject_duplicate", lambda *a: True)
    agent = MagicMock()
    agent.db.get_chat.return_value = {"title": "Çalıştay"}
    agent.db.list_documents.return_value = []
    agent.db.get_core_profile.return_value = ""
    agent.db.list_memories.return_value = []
    agent.db.list_lessons.return_value = []
    agent.db.get_messages.return_value = correction_history()
    agent._plan_tools_with_llm.return_value = core.ToolPlan()
    agent.router.stream_smart.return_value = [("model", "fixture"), ("token", "Tamam.")]
    monkeypatch.setattr(core, "refine_with_bilge_translate", lambda text, keys: (text, False))
    events = list(core.GokboruAgent._stream_reply_locked(agent, 42, OPEN_CASES["context"], tier=tier,
                                                        auto_extract_memory=False))
    messages = agent.router.stream_smart.call_args.kwargs["messages"]
    assert events[-1][0] == "done"
    assert "Mavi" in messages[-5]["content"] and "Çınar" in messages[-3]["content"]
    assert "pazartesi" not in messages[-2]["content"]
    assert messages[-1]["content"] == OPEN_CASES["context"]
