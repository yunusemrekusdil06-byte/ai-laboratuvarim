"""Reject incompatible explicit model choices before user data or tools are touched."""
import importlib
from pathlib import Path
from unittest.mock import Mock, patch

import pytest


@pytest.fixture
def setup(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "gokboru"))
    core = importlib.import_module("app.agent_core")
    providers = importlib.import_module("app.providers")
    monkeypatch.setattr(providers, "load_all_env_keys", Mock(side_effect=AssertionError("real keys")))
    with patch("socket.socket.connect", side_effect=AssertionError("network")):
        router = providers.ModelRouter({
            "GROQ_API_KEY": "synthetic", "GEMINI_API_KEY": "synthetic",
            "CLOUDFLARE_API_TOKEN": "synthetic", "CLOUDFLARE_ACCOUNT_ID": "synthetic",
        })
        db = Mock()
        db.get_chat.side_effect = AssertionError("DB touched")
        agent = core.GokboruAgent(db=db, router=router, decision_gate=Mock(enabled=True))
        yield router, agent, db


@pytest.mark.parametrize("tier,override,message", [
    ("kun", "groq/openai/gpt-oss-120b", "Sentetik"),
    ("alaz", "unknown", "Sentetik"),
    ("kun", "nvidia/nvidia/nemotron-3-ultra-550b-a55b", "Sentetik"),
    ("alaz", "groq/", "Sentetik"),
    ("alaz", "groq/openai/gpt-oss-120b", "/kun Sentetik"),
])
def test_invalid_manual_selection_rejected_before_db_or_tools(setup, tier, override, message):
    _, agent, db = setup
    with pytest.raises(ValueError, match="model"):
        list(agent.stream_reply(1, message, tier=tier, model_override=override))
    db.get_chat.assert_not_called()
    db.add_message.assert_not_called()
    agent.decision_gate.plan_tools.assert_not_called()


@pytest.mark.parametrize("override", [
    "cloudflare", "cloudflare/@cf/meta/llama-3.3-70b-instruct-fp8-fast",
])
def test_configured_cloudflare_can_be_manually_selected(setup, override):
    router, _, _ = setup
    chain = router.plan_candidate_chain([{"role": "user", "content": "Sentetik"}],
                                        tier="alaz", model_override=override)
    assert chain[0] == ("cloudflare", "@cf/meta/llama-3.3-70b-instruct-fp8-fast")


def test_trailing_slash_not_provider_wildcard(setup):
    router, _, _ = setup
    with pytest.raises(ValueError, match="model"):
        router.plan_candidate_chain([{"role": "user", "content": "Sentetik"}],
                                    tier="alaz", model_override="groq/")
