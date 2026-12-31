"""Opt-in isolated response smoke test. No app DB, local dotenv or customer prompts."""
from pathlib import Path
import argparse
from decimal import Decimal, ROUND_HALF_UP
from contextlib import contextmanager
from unittest.mock import patch
from urllib.error import HTTPError, URLError
import json
import os
import re
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "gokboru"))
from app.engine_progress import analysis_instruction
from app import providers
from app.providers import ModelRouter

QUESTION = (
    "Bir öğrencinin geliri %10, aynı sepetin fiyatı %20 arttı. Reel alım gücündeki "
    "yüzde değişimi iki ondalıkla hesapla. Basit farkla karşılaştır. "
    "Öğrencinin kendi sepeti %8 pahalanmış olsaydı sonuç nasıl değişirdi?"
)
CAPS = {"yalin": 256, "alaz": 1024, "kun": 4096}


# Only the two measured Groq routes exhausted the original smoke budgets
# and passed at these caps. Keep other providers and product quotas unchanged.
GROQ_CAPS = {"yalin": 1024, "alaz": 2048}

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


def observed_stream(messages, name, wire, adapter, router, diagnostic, *, backup=None, task="econ"):
    """CLI-only transport observation. Never retain payloads or exception messages."""
    original = providers.open_pooled_stream

    def frames(response):
        for raw in response:
            if raw.startswith(b"data:"):
                data = raw[5:].strip()
                if data == b"[DONE]":
                    diagnostic.setdefault("finish", "done")
                elif data:
                    try:
                        chunk = json.loads(data)
                        model = chunk.get("modelVersion") or chunk.get("model")
                        if model:
                            try:
                                adapter._check_reported_model(wire, model, "high")
                            except providers.ProviderError:
                                diagnostic["identity"] = "mismatch"
                            else:
                                diagnostic.setdefault("identity", "matched")
                        choices = chunk.get("candidates") or chunk.get("choices")
                        if choices:
                            reason = choices[0].get("finishReason") or choices[0].get("finish_reason")
                            if reason:
                                diagnostic["finish"] = { "STOP": "stop", "stop": "stop",
                                    "MAX_TOKENS": "limit", "length": "limit" }.get(reason, "other")
                        if chunk.get("error"):
                            diagnostic["stream_error"] = True
                    except (ValueError, TypeError, AttributeError, KeyError, IndexError):
                        diagnostic["invalid_frame"] = True
            yield raw

    @contextmanager
    def observe(*args, **kwargs):
        try:
            with original(*args, **kwargs) as response:
                status = getattr(response, "status", None)
                if type(status) is int:
                    diagnostic["http"] = status
                yield frames(response)
        except HTTPError as exc:
            if type(exc.code) is int:
                diagnostic["http"] = exc.code
            raise
        except TimeoutError:
            diagnostic["transport"] = "timeout"
            raise
        except URLError:
            diagnostic["transport"] = "connection"
            raise

    with patch.object(providers, "open_pooled_stream", observe):
        options = {"model_override": "gemini"} if backup else {}
        for event, value in router.stream_smart(messages, tier=name, task_type=task, **options):
            if backup and event == "fallback":
                # Start a fresh transport record. Never let a primary finish or identity
                # prove the backup succeeded.
                primary = dict(diagnostic)
                diagnostic.clear()
                diagnostic["primary"] = primary
                wire, adapter = backup
            yield event, value


# One case per invocation. Both the prompt and the reference use the same inputs.
ECON_CASES = {"student": (10, 20, 8), "equal": (12, 12, 25), "deflation": (0, -4, 5),
              "contraction": (-10, -20, 0), "growth": (26, 20, 5)}


def econ_question(case):
    income, general, personal = ECON_CASES[case]
    return (
        f"Gelir değişimi %{income}, genel sepet fiyat değişimi %{general}, kişisel sepet "
        f"fiyat değişimi %{personal}. Genel ve kişisel sepete göre reel gelir değişimlerini "
        "yüzde olarak hesapla. Ayrıca gelir değişiminden genel fiyat değişimini çıkararak "
        "basit farkı yüzde puan olarak ver. Yalnızca tek JSON nesnesi yaz. "
        "Anahtarlar genel, kisisel ve fark olsun. Değerler açık + veya - işaretli, iki ondalıklı metin olsun. "
        "Sıfır için +0.00 yaz. Yüzde simgesi veya açıklama ekleme."
    )


def score_economics(case, answer):
    """Grade a strict three-field response without copying model text into diagnostics."""
    income, general, personal = ECON_CASES[case]

    def real(price):
        return (Decimal(100 * (income - price)) / Decimal(100 + price)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP)

    expected = {"genel": real(general), "kisisel": real(personal),
                "fark": Decimal(income - general)}

    def unique(pairs):
        if len(pairs) != len(dict(pairs)):
            raise ValueError("duplicate")
        return dict(pairs)

    invalid = {"status": "format"}
    if len(answer) > 1024:
        return invalid
    try:
        data = json.loads(answer, object_pairs_hook=unique)
    except (ValueError, RecursionError):
        return invalid
    if not isinstance(data, dict) or data.keys() != expected.keys():
        return invalid
    checks = {}
    for key, target in expected.items():
        value = data[key]
        if not isinstance(value, str) or not re.fullmatch(r"[+−-][0-9]{1,4}[.,][0-9]{2}", value):
            return invalid
        number = Decimal(value.replace("−", "-").replace(",", "."))
        checks[key] = number == target and number.is_signed() == target.is_signed()
    return {"status": "pass" if all(checks.values()) else "wrong", "checks": checks}


def signed_evidence(answer):
    """Explicit directions only. Missing signs are inconclusive."""
    text = answer.replace("−", "-").replace(",", ".").replace(r"\%", "%")

    def direction(value, expected):
        signs = set(re.findall(
            rf"(?<![\d+−-])([+-])\s*%?\s*{value}(?!\d|\.\d)", text))
        if not signs:
            return "unknown"
        if len(signs) > 1:
            return "conflict"
        return "match" if expected in signs else "opposite"

    return {"basket_20": direction(r"8\.33", "-"),
            "basket_8": direction(r"1\.85", "+")}


def numeric_evidence(answer):
    """Literal markers for QUESTION only. Not a semantic or sign check."""
    text = answer.lower().replace(",", ".").replace("−", "-")
    patterns = {
        "magnitude_8_33": r"(?<![0-9])8\.33(?![0-9])",
        "magnitude_1_85": r"(?<![0-9])1\.85(?![0-9])",
        "loss_marker": r"-\s*%?\s*8\.33|azal|düş|kay[bp]",
        "gain_marker": r"\+\s*%?\s*1\.85|artış|artar|artmış|yüksel|kazan",
        "difference_marker": r"-\s*%?\s*10(?![0-9])|10\s*(?:yüzde )?puan",
        "ratio_marker": r"1\.1[0]?\s*[/÷]\s*1\.2|110\s*/\s*120|frac.*1\.1.*1\.2",
    }
    return {name: bool(re.search(pattern, text)) for name, pattern in patterns.items()}


def probe_yalin_fallback(case, live=False):
    """Pin the first provider only. The real router decides whether to switch."""
    if case not in ECON_CASES:
        raise SystemExit("Tek ekonomi vakası gerekli.")
    pairs = [(pid, TARGETS[pid]["yalin"]) for pid in ("gemini", "groq")]
    keys = {}
    for pid, _ in pairs:
        key = pid.upper() + "_API_KEY"
        keys[key] = os.environ.get("GOKBORU_TEST_" + key, "").strip() if live else "offline"
        if not keys[key]:
            raise SystemExit("İki test anahtarı gerekli.")
    router = ModelRouter(keys)
    question = econ_question(case)
    messages = [{"role": "system", "content": providers.response_instruction(question, analysis_instruction("yalin"))},
                {"role": "user", "content": question}]
    eligible = router.plan_candidate_chain(messages, tier="yalin", task_type="econ")
    for pid, model in pairs:
        if (pid, model) not in eligible or router.providers[pid].key_pool.count != 1:
            raise SystemExit("Yetkili tek anahtarlı rota gerekli.")
        router.providers[pid].single_attempt = True
    cfg = router.config["tiers"]["yalin"]
    cfg["task_chains"]["econ"] = [list(pair) for pair in pairs]
    cfg["max_output_tokens"] = 1024
    row = {"case": case, "live": live, "tier": "yalin", "protocol": "structured-v2"}
    if not live:
        return row
    diagnostic, answer, meta, attempts = {}, [], {}, []
    switches = 0
    start = time.monotonic()
    try:
        for event, value in observed_stream(
                messages, "yalin", router.gemini.wire_model(pairs[0][1]), router.gemini,
                router, diagnostic, backup=(pairs[1][1], router.groq)):
            if event == "model":
                attempts.append(value)
            elif event == "fallback":
                switches += 1
            elif event == "token":
                answer.append(value)
            elif event == "route_meta":
                meta = value
    except Exception:
        row.update(status="transport", attempts=len(attempts), switches=switches, diagnostic=diagnostic)
        return row
    row.update(attempts=len(attempts), switches=switches, diagnostic=diagnostic,
               seconds=round(time.monotonic() - start, 3))
    pid, model = pairs[bool(switches)]
    if (switches > 1 or attempts != [f"{p}/{m}" for p, m in pairs[:1 + switches]]
            or meta.get("attempts") != len(attempts) or meta.get("fallback_used") != bool(switches)
            or meta.get("provider") != pid or meta.get("model") != model
            or meta.get("resolved_tier") != "yalin" or meta.get("tier_downgraded") is not False
            or diagnostic.get("identity") != "matched" or diagnostic.get("finish") != "stop"
            or diagnostic.get("invalid_frame") or diagnostic.get("stream_error")
            or not meta.get("usage", {}).get("reported_model")):
        row["status"] = "unverified"
        return row
    row.update(status="backup" if switches else "primary", provider=pid,
               economics=score_economics(case, "".join(answer)))
    return row


DOMAINS = ("logic", "turkish", "python", "research")
GENERAL_FORMS = {
    "a": (
        ("Tüm K'ler L'dir. Hiçbir L, M değildir. Bir K için hangisi kesin? A) M'dir B) M değildir C) Belirsiz",
         "Hangisi doğru yazılmıştır? A) Ben de geldim. B) Bende geldim. C) Ben'de geldim.",
         "Python 3 çıktısı nedir? x=[1,2]; y=x; y.append(3); print(len(x)) A) 1 B) 2 C) 3",
         "Kesitsel ankette uyku ve not ilişkili. Yalnız bundan ne çıkar? A) Uyku notu artırır B) Birlikte değişim var C) Not uykuyu artırır"),
        "BACB"),
    "b": (
        ("A ise B. B doğru. A hakkında hangisi kesin? A) Doğru B) Yanlış C) Belirlenemez",
         "Hangisi doğru yazılmıştır? A) Evde ki kitap B) Evdeki kitap C) Ev deki kitap",
         "Python 3 çıktısı nedir? x=[1,2,3,4]; print(sum(x[1:3])) A) 5 B) 6 C) 9",
         "İki yönlü testte p=0,08 ve alfa=0,05. Karar? A) H0 kesin doğru B) H0 reddedilir C) H0 reddedilemez"),
        "CBAC"),
}


def general_question(form):
    questions, _ = GENERAL_FORMS[form]
    return ("Yalnızca JSON dizisi yaz. Dört soruyu sırayla yanıtla. Her öğe A, B veya C harfinden "
            "oluşan bir metin olsun. Açıklama ekleme.\n" + "\n".join(questions))


def score_general_cases(form, answer):
    invalid = {"status": "format"}
    if len(answer) > 256:
        return invalid
    try:
        values = json.loads(answer)
    except ValueError:
        return invalid
    if (not isinstance(values, list) or len(values) != len(DOMAINS)
            or any(value not in ("A", "B", "C") for value in values)):
        return invalid
    checks = dict(zip(DOMAINS, (a == b for a, b in zip(values, GENERAL_FORMS[form][1]))))
    return {"status": "pass" if all(checks.values()) else "wrong", "checks": checks}


def correction_history():
    return [
        {"role": "user", "content": "Çalıştay İzmir’de, salı günü, salon adı Lale. Kod Mavi."},
        {"role": "assistant", "content": "İzmir, salı, Lale, Mavi."},
        {"role": "user", "content": "Düzeltme: Gün cuma, salon adı Çınar. Diğer bilgiler aynı."},
        {"role": "assistant", "content": "Gün pazartesi, salon Gül.", "meta": {"status": "interrupted"}},
    ]


OPEN_CASES = {
    "context": "Çalıştayın güncel şehrini, gününü, salonunu ve kodunu tek Türkçe cümlede yaz. Eski değerleri yazma.",
    "commute": (
        "Kesitsel bir ankette işe bisikletle gidenler daha az devamsızlık bildirdi. "
        "Yönetici herkese bisiklet zorunluluğu getirilirse devamsızlığın düşeceği sonucuna varıyor. "
        "Bu çıkarımı değerlendir ve başka bir açıklama ver. En fazla üç cümle kullan."
    ),
    "tutoring": (
        "Gözlemsel bir araştırmada gönüllü etüde gidenlerin notu gitmeyenlerle aynı çıktı. "
        "Müdür etüdün etkisi kesinlikle sıfır diyor. Bu çıkarımı bir alternatif açıklamayla "
        "değerlendir. En fazla üç cümle kullan."
    ),
    "trial": (
        "Bir deneyde rastgele atama ile iki grup oluşturuldu. Herkes atandığı koşula uydu, "
        "kayıp ve gruplar arası etkileşim yok. Tek fark yeni öğretim yöntemi. Yeni yöntemde "
        "ortalama 78, kontrolde 72 puan ölçüldü. Nedensel etki tahminini ve bu sayıların "
        "neyi kanıtlamadığını en fazla üç cümleyle açıkla."
    ),
    "reasoning": (
        "Bir üniversitede burs alan herkes kütüphaneye kayıtlıdır. Ece kütüphaneye kayıtlı. "
        "Ece'nin burs durumunu bu bilgilerle belirleyebilir miyiz? Bir örnekle gerekçelendir. "
        "Ayrıca gönüllü ankette kütüphaneyi sık kullananların notu daha yüksek çıktı. "
        "Dekan bu bulgudan zorunlu ziyaretlerin notu artıracağı sonucuna varıyor. "
        "Bu çıkarımı değerlendir ve bir alternatif açıklama ver. Sade Türkçeyle en fazla dört cümle yaz."
    ),
    "code": (
        "Bir sinemada bilet fiyatı p, yetişkin sayısı a, çocuk sayısı c. Çocuk bileti tam fiyatın "
        "yarısıdır. Her siparişe yalnız bir kez 7 TL eklenir. Toplam ücreti hesaplayan tek bir "
        "Python ifadesi yaz. Yalnız p, a, c, sayılar, parantez ve + - * / kullan. Kod çiti, "
        "atama ve açıklama ekleme. Tek sayılı fiyatlarda da kuruşu koru."
    ),
}


def score_expression(answer):
    """Interpret a small arithmetic grammar. Never execute generated Python."""
    import ast
    import operator

    operators = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
                 ast.Div: operator.truediv}

    def calculate(node, inputs):
        if isinstance(node, ast.Name) and node.id in inputs:
            return inputs[node.id]
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in operators:
            return operators[type(node.op)](calculate(node.left, inputs), calculate(node.right, inputs))
        raise ValueError("unsupported")

    if len(answer) > 160 or not re.fullmatch(r"[pac0-9.()+*/ \t\r\n-]+", answer):
        return {"status": "format"}
    try:
        tree = ast.parse(answer.strip(), mode="eval")
        checks = []
        for p in (1, 19, 40, 99.5):
            for a, c in ((1, 0), (0, 1), (2, 3), (5, 2), (0, 4)):
                actual = calculate(tree.body, dict(p=p, a=a, c=c))
                checks.append(actual == 7 + p * (2 * a + c) / 2)
    except (SyntaxError, ValueError, ArithmeticError, RecursionError):
        return {"status": "format"}
    return {"status": "pass" if all(checks) else "wrong", "passed": sum(checks), "total": len(checks)}


def run(live=False, provider="gemini", tier=None, extended=False, metrics_only=False,
        econ_case=None, general_form=None, open_case=None, baseline=False):
    if baseline and (tier != "kun" or open_case not in ("reasoning", "commute", "tutoring", "trial")):
        raise SystemExit("Karşılaştırma yalnız Kün araştırma vakaları içindir.")
    if open_case is not None and (open_case not in OPEN_CASES or not tier or econ_case or general_form):
        raise SystemExit("Tek açık uçlu vaka ve katman seçin.")
    if general_form is not None and (general_form not in GENERAL_FORMS or not tier or econ_case is not None):
        raise SystemExit("Tek katman ve tek genel form seçin.")
    task = "general" if general_form or open_case else "econ"
    if open_case == "code":
        task = "code"
    if econ_case is not None and (econ_case not in ECON_CASES or not tier):
        raise SystemExit("Sayısal deneme için geçerli bir vaka ve tek katman seçin.")
    if extended and (provider, tier) != ("nvidia", "alaz"):
        raise SystemExit("Uzatılmış deneme yalnız NVIDIA Alaz için kullanılabilir.")
    targets = TARGETS[provider]
    caps = dict(GROQ_CAPS if provider == "groq" else CAPS)
    if provider in ("gemini", "nvidia"):
        caps["yalin"] = 1024
    if extended:
        caps["alaz"] = 4096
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
        question = econ_question(econ_case) if econ_case else QUESTION
        if general_form:
            question = general_question(general_form)
        if open_case:
            question = OPEN_CASES[open_case]
        instruction = providers.response_instruction(question, analysis_instruction(name),
                                                     tier="" if baseline else name)
        messages = [{"role": "system", "content": instruction},
                    {"role": "user", "content": question}]
        if open_case == "context":
            messages[1:1] = providers.chat_history_window(correction_history(), 18000)
        pairs = router.plan_candidate_chain(messages, tier=name, task_type=task)
        if (provider, model) not in pairs:
            raise SystemExit(f"{name} için onaylı deneme modeli bulunamadı.")
        cfg = router.config["tiers"][name]
        cfg["task_chains"][task] = [[provider, model]]
        cfg["max_output_tokens"] = caps[name]
        if extended:
            cfg["max_thought_sec"] = 50
        wire = adapter.wire_model(model) if provider == "gemini" else model
        plans.append((name, model, wire, messages))

    for name, model, wire, messages in plans:
        row = dict(tier=name, requested=f"{provider}/{model}", api_model=wire,
                   cap=caps[name], live=live, extended=extended)
        if econ_case:
            row["econ_case"] = econ_case
            row["protocol"] = "structured-v2"
        if general_form:
            row.update(protocol="general-v1", form=general_form)
        if open_case:
            row.update(protocol="open-v1", case=open_case)
            if name == "kun" and open_case not in ("code", "context"):
                row["instruction"] = "baseline" if baseline else "evidence-v1"
        if live:
            start = time.monotonic()
            answer = []
            meta = {}
            diagnostic = {}
            try:
                for kind, value in observed_stream(messages, name, wire, adapter, router, diagnostic, task=task):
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
                # A transport terminator alone cannot prove a complete answer.
                if (diagnostic.get("identity") != "matched"
                        or diagnostic.get("finish") != "stop"
                        or diagnostic.get("invalid_frame") or diagnostic.get("stream_error")):
                    raise ValueError("unverified stream")
                row.update(routed_tier=name, diagnostic=diagnostic)
                result = "".join(answer)
                if econ_case:
                    row["economics"] = score_economics(econ_case, result)
                elif general_form:
                    row["general"] = score_general_cases(general_form, result)
                elif open_case == "code":
                    row["expression"] = score_expression(result)
                elif open_case:
                    row.update(status="needs_review", characters=len(result))
                    if not metrics_only:
                        row["answer"] = result
                elif metrics_only:
                    row.update(characters=len(result), markers=numeric_evidence(result),
                               signs=signed_evidence(result))
                else:
                    row.update(usage=meta["usage"], answer=result)
            except Exception:
                diagnostic["received_text"] = bool(answer)
                diagnostic["seconds"] = round(time.monotonic() - start, 3)
                detail = json.dumps(diagnostic, sort_keys=True)
                raise SystemExit(f"{name} doğrulanamadı. Kalan çağrılar durduruldu. {detail}") from None
        print(json.dumps(row, ensure_ascii=False), flush=True)
        if live and open_case == "code" and row["expression"]["status"] != "pass":
            raise SystemExit(2)
        if live and general_form and row["general"]["status"] != "pass":
            raise SystemExit(2)
        if live and econ_case and row["economics"]["status"] != "pass":
            raise SystemExit(2)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Use a dedicated test key. May incur charges.")
    parser.add_argument("--provider", choices=TARGETS, default="gemini")
    parser.add_argument("--tier", choices=CAPS)
    parser.add_argument("--extended", action="store_true", help="NVIDIA Alaz only, 4096 tokens and 50s reasoning. May incur additional charges.")
    parser.add_argument("--metrics-only", action="store_true",
                        help="Emit timing and numeric markers without answer or usage payload.")
    parser.add_argument("--econ-case", choices=ECON_CASES,
                        help="Single-tier calculation check. Only scores and metadata are emitted.")
    parser.add_argument("--yalin-fallback", action="store_true", help="Gemini first, automatic Groq backup")
    parser.add_argument("--general-form", choices=GENERAL_FORMS)
    parser.add_argument("--open-case", choices=OPEN_CASES)
    parser.add_argument("--baseline", action="store_true")
    args = vars(parser.parse_args())
    if args.pop("yalin_fallback"):
        if args["baseline"] or args["open_case"] or args["general_form"] or args["tier"] != "yalin" or args["provider"] != "gemini" or args["extended"]:
            parser.error("Use --tier yalin --provider gemini with --yalin-fallback")
        report = probe_yalin_fallback(args["econ_case"], args["live"])
        print(json.dumps(report))
        if args["live"] and report.get("economics", {}).get("status") != "pass":
            raise SystemExit(2)
    else:
        run(**args)
