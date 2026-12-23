"""Regression contract: chart generation cannot silently change the reply tier."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
import importlib

import pytest


@pytest.mark.parametrize("tier,mode", [("yalin", "fast"), ("alaz", "fast"), ("kun", "deep")])
@pytest.mark.parametrize("chart_state", ["rendered", "failed", "not_requested"])
def test_chart_reply_preserves_selected_tier(monkeypatch, tier, mode, chart_state):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "gokboru"))
    with patch("sqlite3.connect", side_effect=AssertionError("no database")), patch(
        "socket.socket.connect", side_effect=AssertionError("no network")
    ):
        core = importlib.import_module("app.agent_core")
        db = Mock()
        db.get_chat.return_value = {"title": "Sentetik sohbet"}
        db.get_profile_meta.return_value = {}
        db.get_messages.return_value = [{"role": "user", "content": "Önceki örnek"}]
        db.list_documents.return_value = []
        db.get_core_profile.return_value = {}
        db.list_memories.return_value = []
        db.list_lessons.return_value = []
        db.add_message.side_effect = [11, 12]

        router = SimpleNamespace(keys={}, last_route_meta={})

        def stream_smart(**kwargs):
            # This fake reports the actual argument it received, not the expected tier.
            routed_tier = kwargs["tier"]
            router.last_route_meta = {"tier": routed_tier, "model": "synthetic/" + routed_tier}
            yield "model", "synthetic/" + routed_tier
            yield "token", "Sentetik açıklama."

        router.stream_smart = Mock(side_effect=stream_smart)
        agent = core.GokboruAgent(db=db, router=router, decision_gate=Mock())
        plan = core.ToolPlan(use_python=chart_state != "not_requested")
        chart = {"ok": chart_state == "rendered", "plots": ["/synthetic.svg"] if chart_state == "rendered" else [], "stdout": ""}
        with patch.object(core, "_register_or_reject_duplicate", return_value=True), patch.object(
            core, "collect_google_academic_context", return_value=("", [], [])
        ), patch.object(agent, "_plan_tools_with_llm", return_value=plan), patch.object(
            agent.chart_studio, "generate_chart_stream", return_value=iter([("result", chart)])
        ) as chart_stream:
            events = list(agent.stream_reply(chat_id=1, user_message="Örnek açıklama", tier=tier, mode=mode, auto_extract_memory=False))

    router.stream_smart.assert_called_once()
    assert router.stream_smart.call_args.kwargs["tier"] == tier
    assert chart_stream.call_count == int(chart_state != "not_requested")
    assert any(kind == "python_result" for kind, _ in events) == (chart_state == "rendered")
    done = [payload for kind, payload in events if kind == "done"]
    assert len(done) == 1
    assert done[0]["tier"] == done[0]["route_meta"]["tier"] == tier
    assert done[0]["raw_model"] == "synthetic/" + tier
    assert db.add_message.call_count == 2
