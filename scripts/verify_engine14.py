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


def run(live=False):
    secret = os.environ.get("GOKBORU_TEST_GEMINI_API_KEY", "").strip() if live else ""
    if live and not secret:
        raise SystemExit("Ayrı deneme anahtarı bulunamadı. İstek gönderilmedi.")
    router = ModelRouter({"GEMINI_API_KEY": secret or "offline"})
    router.providers = {"gemini": router.gemini}
    if router.gemini.key_pool.count != 1:
        raise SystemExit("Tek deneme anahtarı gerekli.")
    for tier, limit in CAPS.items():
        messages = [{"role": "system", "content": analysis_instruction(tier)},
                    {"role": "user", "content": QUESTION}]
        pairs = router.plan_candidate_chain(messages, tier=tier, task_type="econ")
        if len(pairs) != 1:
            raise SystemExit("Tek uygun model bulunamadı.")
        row = dict(tier=tier, requested="/".join(pairs[0]), cap=limit, live=live)
        if live:
            router.config["tiers"][tier]["max_output_tokens"] = limit
            start = time.monotonic()
            answer = []
            try:
                for kind, value in router.stream_smart(messages, tier=tier, task_type="econ"):
                    if kind == "token":
                        if not answer:
                            row["first_token_seconds"] = round(time.monotonic() - start, 3)
                        answer.append(value)
                    elif kind == "route_meta":
                        row["usage"] = value["usage"]
                        row["routed_tier"] = value["resolved_tier"]
                row["seconds"] = round(time.monotonic() - start, 3)
                row["answer"] = "".join(answer)
                if row.get("routed_tier") != tier or not row["answer"].strip():
                    raise ValueError("incomplete")
            except Exception:
                raise SystemExit(f"{tier} tamamlanamadı. Kalan çağrılar durduruldu.") from None
        print(json.dumps(row, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Use the dedicated test key. May incur charges.")
    run(parser.parse_args().live)
