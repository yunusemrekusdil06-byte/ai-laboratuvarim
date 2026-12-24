from __future__ import annotations

import json
from pathlib import Path

from gokboru.app import providers


_FORBIDDEN_IN_KUN = {
    "gemini-3.5-flash-lite",
    "qwen/qwen3.8-27b",
    "@cf/meta/llama-3.3-70b-instruct-fp8-fast",
    "nvidia/nemotron-3.5-lightning-30b-a3b",
}


def test_kun_has_high_thinking_budget_and_no_fast_lite_bypass() -> None:
    cfg = providers.load_models_config()
    kun = cfg["tiers"]["kun"]

    assert int(kun["thinking_budget"]) >= 8192
    assert str(kun["thinking_level"]).upper() == "HIGH"
    assert str(kun["reasoning_effort"]).lower() == "high"
    assert bool(kun["enable_thinking"]) is True
    assert int(kun["http_timeout_sec"]) >= 90
    assert int(kun["max_thought_sec"]) >= 60

    for task_name, chain in (kun.get("task_chains") or {}).items():
        for prov_id, model_id in chain:
            assert model_id not in _FORBIDDEN_IN_KUN, (
                f"Kün task '{task_name}' must not bypass to fast/lite model {prov_id}/{model_id}"
            )

    for prov_id in ("gemini", "groq"):
        for model_id in providers.DEFAULT_MODEL_CHAINS[prov_id]["kun"]:
            assert model_id not in _FORBIDDEN_IN_KUN, (
                f"DEFAULT_MODEL_CHAINS[{prov_id}]['kun'] contains forbidden fast/lite model {model_id}"
            )


def test_alaz_primary_models_separated_from_yalin() -> None:
    models_json = Path(__file__).resolve().parents[2] / "gokboru" / "config" / "models.json"
    cfg = json.loads(models_json.read_text(encoding="utf-8"))

    yalin_gen = cfg["tiers"]["yalin"]["task_chains"]["general"][0]
    alaz_gen = cfg["tiers"]["alaz"]["task_chains"]["general"][0]
    kun_gen = cfg["tiers"]["kun"]["task_chains"]["general"][0]

    assert yalin_gen != alaz_gen, "Alaz primary general model must differ from Yalın"
    assert alaz_gen != kun_gen, "Kün primary general model must differ from Alaz"
    assert yalin_gen != kun_gen, "Kün primary general model must differ from Yalın"
