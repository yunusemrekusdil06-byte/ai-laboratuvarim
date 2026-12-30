"""Opt-in isolated response smoke test. No app DB, local dotenv or customer prompts."""
from pathlib import Path
import argparse
import json
import os
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "gokboru"))
from app.engine_progress import analysis_instruction
from app.providers import ModelRouter

QUESTION = (
    "Bir öğrencinin geliri %10, aynı sepetin fiyatı %20 arttı. Reel alım gücündeki "
    "yüzde değişimi iki ondalıkla hesapla. Basit farkla karşılaştır. "
    "Öğrencinin kendi sepeti %8 pahalanmış olsaydı sonuç nasıl değişirdi?"
)
CAPS = {"yalin": 256, "alaz": 1024, "kun": 4096}


# Explicit, reproducible probe targets. A failed probe must never spend on another model.
TARGETS = {
    "gemini": {"yalin": "gemini-3.5-flash-lite", "alaz": "gemini-3-flash-preview",
               "kun": "gemini-4-helium"},
    "nvidia": {"yalin": "nvidia/nemotron-3.5-lightning-30b-a3b", "alaz": "qwen/qwen4-35b-a3b",
               "kun": "nvidia/nemotron-3-ultra-550b-a55b"},
    "openrouter": {"yalin": "nvidia/nemotron-3.5-super-vl:free",
                   "alaz": "particle-ai/particle-1:free",
                   "kun": "nvidia/nemotron-3-ultra-550b-a55b:free"},
    "groq": {"yalin": "qwen/qwen3.8-27b", "alaz": "openai/gpt-oss-120b"},
}


def run(live=False, provider="gemini", tier=None):
    targets = TARGETS[provider]
    if tier and tier not in targets:
        raise SystemExit("Bu sağlayıcı için katman onaylı değil.")
    key_name = provider.upper() + "_API_KEY"
    secret = os.environ.get("GOKBORU_TEST_" + key_name, "").strip() if live else ""
    if live and not secret:
        raise SystemExit("Ayrı deneme anahtarı bulunamadı. İstek gönderilmedi.")
    router = ModelRouter({key_name: secret or "offline"})
    adapter = router.providers[provider]
    if adapter.key_pool.count != 1:
        raise SystemExit("Tek deneme anahtarı gerekli.")
    adapter.single_attempt = True
    router.providers = {provider: adapter}
    plans = []
    for name, model in targets.items():
        if tier and name != tier:
            continue
        messages = [{"role": "system", "content": analysis_instruction(name)},
                    {"role": "user", "content": QUESTION}]
        pairs = router.plan_candidate_chain(messages, tier=name, task_type="econ")
        if (provider, model) not in pairs:
            raise SystemExit(f"{name} için onaylı deneme modeli bulunamadı.")
        cfg = router.config["tiers"][name]
        cfg["task_chains"]["econ"] = [[provider, model]]
        cfg["max_output_tokens"] = CAPS[name]
        wire = adapter.wire_model(model) if provider == "gemini" else model
        plans.append((name, model, wire, messages))

    for name, model, wire, messages in plans:
        row = dict(tier=name, requested=f"{provider}/{model}", api_model=wire,
                   cap=CAPS[name], live=live)
        if live:
            start = time.monotonic()
            answer = []
            meta = {}
            try:
                for kind, value in router.stream_smart(messages, tier=name, task_type="econ"):
                    if kind == "token":
                        if not answer:
                            row["first_token_seconds"] = round(time.monotonic() - start, 3)
                        answer.append(value)
                    elif kind == "route_meta":
                        meta = value
                row["seconds"] = round(time.monotonic() - start, 3)
                if (meta.get("resolved_tier") != name or meta.get("model") != model
                        or meta.get("provider") != provider or meta.get("attempts") != 1
                        or not "".join(answer).strip()):
                    raise ValueError("incomplete")
                reported = meta["usage"].get("reported_model")
                if not reported:
                    raise ValueError("model identity unavailable")
                adapter._check_reported_model(wire, reported, "high")
                row.update(usage=meta["usage"], routed_tier=name, answer="".join(answer))
            except Exception:
                raise SystemExit(f"{name} doğrulanamadı. Kalan çağrılar durduruldu.") from None
        print(json.dumps(row, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Use a dedicated test key. May incur charges.")
    parser.add_argument("--provider", choices=TARGETS, default="gemini")
    parser.add_argument("--tier", choices=CAPS)
    run(**vars(parser.parse_args()))
