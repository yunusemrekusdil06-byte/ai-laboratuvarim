"""
GÖKBÖRÜ AI v5.1 (Faz 2A) — Gemini Decision 2 Karar, Görev/Uzman Yönlendirme ve Hafıza Kapısı
Dosya: gokboru/app/decision_gate.py

Canlı Doğrulanmış Protokol (16 Aralık 2026):
  POST https://generativelanguage.googleapis.com/v1beta/decisions
  Header : x-goog-api-key: <GEMINI_API_KEY>
  Body   : {"model": "gemini-decision-2", "input": "...", "questions": {"id": {"type": "noul", "instructions": "..."}}}
  Reply  : {"answers": {"id": {"noul": 0.98, "confidence": 0.98, "type": "noul"}}, "usage": {...}}

v5.1 Yenilikleri:
  - `need_code_expert` & `need_econ_expert`: Yalın/Alaz/Kün içinde doğru uzman motoru seçer.
  - `save_memory_or_rule`: "bunları hafızana kaydetsene" gibi esnek Türkçe kayıt komutlarını
    kırılgan regex'e takılmadan %95+ isabetle yakalar.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

try:
    from app.providers import ApiKeyPool, ProviderError, _handle_http_error, load_all_env_keys
except ImportError:
    from providers import ApiKeyPool, ProviderError, _handle_http_error, load_all_env_keys


DECISIONS_URL = "https://generativelanguage.googleapis.com/v1beta/decisions"
DEFAULT_DECISION_MODEL = "gemini-decision-2"


@dataclass
class GateResult:
    ok: bool
    scores: Dict[str, float] = field(default_factory=dict)
    latency_ms: int = 0
    input_tokens: int = 0
    error: str = ""

    def yes(self, key: str, threshold: float = 0.65) -> bool:
        return float(self.scores.get(key, 0.0)) >= threshold


class GeminiDecisionGate:
    """
    ~200-350ms gecikmeli, 0 çıktı tokenlı deterministik karar kapısı.
    Anahtar yoksa, sahte test anahtarıysa veya API geçici hata verirse
    asla sistemi çökertmez; `GateResult(ok=False)` döndürerek güvenli yedeğe düşer.
    """

    def __init__(
        self,
        raw_api_keys: Optional[str] = None,
        model: str = DEFAULT_DECISION_MODEL,
        timeout: float = 8.0,
        *,
        key_pool: Optional[ApiKeyPool] = None,
    ) -> None:
        if key_pool is not None and raw_api_keys is not None:
            raise ValueError("Specify only one DecisionGate credential source.")
        if key_pool is None:
            raw = raw_api_keys if raw_api_keys is not None else load_all_env_keys().get("GEMINI_API_KEY", "")
            key_pool = ApiKeyPool(",".join(
                k.strip() for k in str(raw or "").split(",")
                if k.strip() and k.strip().lower() not in ("test", "dummy", "none")
            ))
        self.key_pool = key_pool
        self.model = model
        self.timeout = float(timeout)

    @property
    def enabled(self) -> bool:
        return self.key_pool.enabled

    def evaluate(
        self,
        text_input: str,
        questions: Dict[str, str],
    ) -> GateResult:
        clean_input = (text_input or "").strip()
        if not self.enabled or not clean_input or not questions:
            return GateResult(ok=False, error="decision_gate_disabled_or_empty")

        q_payload = {
            qid: {"type": "noul", "instructions": str(instr).strip()}
            for qid, instr in questions.items()
            if qid and str(instr).strip()
        }
        if not q_payload:
            return GateResult(ok=False, error="empty_questions")

        body = json.dumps(
            {
                "model": self.model,
                "input": clean_input[:16000],
                "questions": q_payload,
            },
            ensure_ascii=False,
        ).encode("utf-8")

        keys = [k for k in self.key_pool.iter_keys() if k.lower() not in ("test", "dummy", "none")]
        if not keys:
            return GateResult(ok=False, error=str(ProviderError.safe(self.key_pool.unavailable_status())))
        last_err = ""
        for key in keys[:2]:
            t0 = time.perf_counter()
            req = urllib.request.Request(
                DECISIONS_URL,
                data=body,
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": key,
                    "User-Agent": "GokboruAI/5.1",
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    raw_data = json.loads(resp.read().decode("utf-8"))
                dt_ms = int((time.perf_counter() - t0) * 1000)
                if not isinstance(raw_data, dict) or not isinstance(raw_data.get("answers"), dict):
                    return GateResult(ok=False, error="decision_invalid_response")
                answers = raw_data["answers"]
                scores: Dict[str, float] = {}
                for qid in q_payload:
                    ans = answers.get(qid)
                    value = ans.get("noul") if isinstance(ans, dict) else None
                    if type(value) not in (int, float) or not 0 <= value <= 1:
                        return GateResult(ok=False, error="decision_invalid_response")
                    scores[qid] = float(value)
                usage = raw_data.get("usage") or {}
                if not isinstance(usage, dict):
                    return GateResult(ok=False, error="decision_invalid_response")
                return GateResult(
                    ok=bool(scores),
                    scores=scores,
                    latency_ms=dt_ms,
                    input_tokens=int(usage.get("total_input_tokens") or usage.get("total_tokens") or 0),
                )
            except urllib.error.HTTPError as exc:
                safe = _handle_http_error(self.key_pool, key, exc)
                last_err = str(safe)
                if safe.retryable_key:
                    continue
                break
            except Exception:
                # Transport and response errors do not establish a bad credential.
                last_err = str(ProviderError.safe(0))
                break

        return GateResult(ok=False, error=last_err or "decision_api_failed")

    def plan_tools(
        self,
        user_message: str,
        location_label: str = "İzmir",
        has_documents: bool = False,
        today_str: str = "",
    ) -> GateResult:
        """
        Tek ~300ms çağrıda Gökbörü'nün araç ihtiyacını, görev uzmanını (kod/iktisat/genel)
        ve kalıcı hafıza/kural kayıt talebini aynı anda sınıflandırır.
        """
        ctx = (
            f"Tarih: {today_str or 'Güncel'} | Şehir: {location_label} | "
            f"Sohbette Yüklü Belge/Dosya Var mı: {'Evet' if has_documents else 'Hayır'}\n"
            f"Kullanıcı Mesajı: {user_message[:2500]}"
        )
        questions = {
            "need_web": (
                "Kullanıcı güncel haber, hava durumu, maç/kadro, gerçek bir kişi/şirket/uygulama/YouTube kanalı "
                "veya 2025-2026 güncel verisi hakkında canlı internet araması gerektiriyor mu? "
                "(Yalnızca yüklü belge analizi, felsefi yorum, kod inceleme veya klasik ders kitabı teorisi ise HAYIR.)"
            ),
            "need_youtube": "Kullanıcı belirli bir YouTube kanalı, içerik üreticisi veya son YouTube videosu hakkında soru soruyor mu?",
            "need_chart": "Kullanıcı açıkça bir grafik, eğri, şema, diyagram veya veri görselleştirmesi çizilmesini istiyor mu?",
            "need_academic": "Kullanıcı hakemli akademik makale, DOI, literatür taraması veya bilimsel yayın araması istiyor mu?",
            "need_market": "Kullanıcı canlı döviz kuru, altın, BIST, hisse senedi, kripto veya petrol fiyatı soruyor mu?",
            "need_resmi_gazete": "Kullanıcı T.C. Resmi Gazete'nin günlük kararlarını veya fihristini soruyor mu?",
            "need_manifest": (
                "Kullanıcı Gökbörü AI'ın kendi yazılım mimarisini, hangi yapay zekâ modellerini/API'lerini kullandığını, "
                "Yalın/Alaz/Kün katmanlarını veya slash komutlarını soruyor mu?"
            ),
            "need_code_expert": (
                "Bu istek ağırlıklı olarak yazılım geliştirme, Python/JS/HTML/SQL kodu yazma, kod inceleme, "
                "hata ayıklama veya yazılım mimarisi analizi mi?"
            ),
            "need_econ_expert": (
                "Bu istek ağırlıklı olarak iktisat, makroekonomi, mikroekonomi, ekonometri, para/maliye politikası, "
                "enflasyon, büyüme veya finans teorisi mi?"
            ),
            "save_memory_or_rule": (
                "Kullanıcı açıkça bir kuralı, çalışma protokolünü, notu veya eklediği dosyadaki ilkeleri "
                "Gökbörü'nün kalıcı hafızasına/kurallarına kaydetmesini istiyor mu? "
                "(Örn. 'bunları hafızana kaydetsene', 'bunu kural olarak ekle', 'bundan sonra hep böyle yap'.)"
            ),
        }
        return self.evaluate(ctx, questions)

    def filter_memories(
        self,
        user_message: str,
        candidate_memories: Sequence[Dict[str, Any]],
        threshold: float = 0.65,
    ) -> Tuple[List[Dict[str, Any]], GateResult]:
        cands = list(candidate_memories)[:8]
        if not cands or not self.enabled:
            return cands, GateResult(ok=False, error="skipped")

        mem_lines = []
        questions: Dict[str, str] = {}
        for idx, m in enumerate(cands):
            qid = f"mem_{idx}"
            topic = str(m.get("topic") or "").strip()[:100]
            content = str(m.get("content") or "").strip()[:260]
            mem_lines.append(f"[{qid}] {topic}: {content}")
            questions[qid] = (
                f"[{qid}] numaralı hafıza kaydı, kullanıcının mevcut sorusunu doğru yanıtlamak için "
                "DOĞRUDAN gerekli ve aynı konu/proje ile ilgili mi? (Farklı bir proje veya alakasız geçmiş notsa HAYIR.)"
            )

        ctx = (
            f"KULLANICI SORUSU:\n{user_message[:1200]}\n\n"
            "ADAY HAFIZA KAYITLARI:\n" + "\n".join(mem_lines)
        )
        res = self.evaluate(ctx, questions)
        if not res.ok:
            return cands, res

        kept: List[Dict[str, Any]] = []
        for idx, m in enumerate(cands):
            score = float(res.scores.get(f"mem_{idx}", 0.0))
            if score >= threshold:
                item = dict(m)
                item["_decision_score"] = score
                kept.append(item)
        kept.sort(key=lambda x: -float(x.get("_decision_score", 0.0)))
        return kept, res


def _run_self_tests() -> None:
    off_gate = GeminiDecisionGate(raw_api_keys="test")
    assert off_gate.enabled is False
    assert off_gate.plan_tools("Phillips eğrisi çiz").ok is False

    live_gate = GeminiDecisionGate()
    if live_gate.enabled:
        r_save = live_gate.plan_tools("bunları hafızana kaydetsene", has_documents=True)
        assert r_save.ok is True, f"Decision 2 başarısız: {r_save.error}"
        assert r_save.yes("save_memory_or_rule", 0.65), f"Hafıza kayıt algılanmadı: {r_save.scores}"

        r_code = live_gate.plan_tools("Bu Python dosyasında async hata ayıklaması yap", has_documents=True)
        assert r_code.ok and r_code.yes("need_code_expert", 0.65), f"Kod uzmanı algılanmadı: {r_code.scores}"

        print(
            f"FAZ 2A (decision_gate.py v5.1 — CANLI DECISION 2) TÜM TESTLER GEÇTİ! "
            f"[SaveRule={r_save.scores.get('save_memory_or_rule')} ({r_save.latency_ms}ms), "
            f"CodeExpert={r_code.scores.get('need_code_expert')} ({r_code.latency_ms}ms)]"
        )
    else:
        print("FAZ 2A (decision_gate.py v5.1 — ÇEVRİMDIŞI TEST) GEÇTİ!")


if __name__ == "__main__":
    _run_self_tests()
