"""
GÖKBÖRÜ AI v3.0 — Çoklu Sağlayıcı (BaseProvider), API Anahtar Havuzu (Key Pool),
Gökbörü Yalın / Alaz / Kün Katmanları, Abacus Tarzı Auto-Router & BİLGE AI Adaptörü.
Dosya: gokboru/app/providers.py (Faz 4 — Part 1 / Eksiksiz Tam Sürüm)

Öne Çıkan Özellikler:
1. ApiKeyPool: Virgülle ayrılmış (key1,key2,key3) veya numaralı (_1, _2) API anahtarlarını
   iş parçacığı güvenli (thread-safe) döndürür; HTTP 429/kota hatasında ilgili anahtarı
   geçici soğumaya alıp anında sıradaki sağlıklı anahtara geçer.
2. Standart BaseProvider Mimarisi:
   - GeminiProvider (1M bağlam, çoklu ortam PDF/görsel, düşünme/thought ayrımı, geniş çıktı bütçesi)
   - OpenAICompatibleProvider (Groq, OpenRouter, BİLGE AI, Cerebras, Mistral AI, GitHub Models)
3. Gökbörü Yalın / Alaz / Kün Katmanları + mevcut fast/deep/council/devil modlarıyla tam uyum.
4. Abacus AI Tarzı Otomatik Yönlendirici (Auto-Router) + Manuel Model Seçici (model_override).
5. Whisper STT (havuz destekli) ve metin temizleyicili doğal hızlı Edge-TTS / Podcast motoru.

Test Etme:
    python gokboru/app/providers.py
"""

from __future__ import annotations

import base64
import io
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Sequence, Tuple


# =============================================================================
# 1. VERİ MODELLERİ VE SABİTLER
# =============================================================================

@dataclass
class AttachmentPart:
    """Çoklu ortam (görsel / PDF) eki temsilcisi."""
    mime_type: str
    data_bytes: bytes
    filename: str = ""


# Gökbörü katman tanımları (Yalın / Alaz / Kün)
TIER_DEFINITIONS: Dict[str, Dict[str, Any]] = {
    "yalin": {
        "id": "yalin",
        "label": "Gökbörü Yalın",
        "subtitle": "Ultra hızlı yanıt • Düşük gecikme",
        "default_mode": "fast",
        "max_output_tokens": 4096,
        "provider_order": ["groq", "cerebras", "gemini", "mistral", "bilge", "github", "openrouter"],
    },
    "alaz": {
        "id": "alaz",
        "label": "Gökbörü Alaz",
        "subtitle": "Dengeli muhakeme • Araç & web analizi",
        "default_mode": "fast",
        "max_output_tokens": 8192,
        "provider_order": ["groq", "gemini", "bilge", "mistral", "openrouter", "cerebras", "github"],
    },
    "kun": {
        "id": "kun",
        "label": "Gökbörü Kün",
        "subtitle": "Zirve akıl • Derin düşünme & 1M belge sentezi",
        "default_mode": "deep",
        "max_output_tokens": 16384,
        "provider_order": ["gemini", "groq", "openrouter", "bilge", "github", "mistral", "cerebras"],
    },
}

MODE_TO_DEFAULT_TIER: Dict[str, str] = {
    "fast": "yalin",
    "deep": "kun",
    "council": "kun",
    "devil": "alaz",
}

DEFAULT_MODEL_CHAINS: Dict[str, Dict[str, List[str]]] = {
    "gemini": {
        "yalin": ["gemini-2.5-flash", "gemini-2.0-flash"],
        "alaz": ["gemini-2.5-flash", "gemini-2.0-flash"],
        "kun": ["gemini-2.5-pro", "gemini-2.5-flash", "gemini-2.0-flash"],
    },
    "groq": {
        "yalin": ["llama-3.3-70b-versatile", "openai/gpt-oss-20b", "llama-3.1-8b-instant"],
        "alaz": ["openai/gpt-oss-120b", "llama-3.3-70b-versatile", "qwen/qwen3-32b"],
        "kun": ["openai/gpt-oss-120b", "qwen/qwen3-32b", "llama-3.3-70b-versatile"],
    },
    "openrouter": {
        "yalin": ["meta-llama/llama-3.3-70b-instruct:free", "google/gemma-3-27b-it:free"],
        "alaz": ["deepseek/deepseek-r1:free", "meta-llama/llama-3.3-70b-instruct:free"],
        "kun": ["deepseek/deepseek-r1:free", "qwen/qwen3-235b-a22b:free", "meta-llama/llama-3.3-70b-instruct:free"],
    },
    "bilge": {
        "yalin": ["bilge-27b"],
        "alaz": ["bilge-27b"],
        "kun": ["bilge-27b"],
    },
    "cerebras": {
        "yalin": ["llama3.1-8b", "llama-3.3-70b"],
        "alaz": ["llama-3.3-70b"],
        "kun": ["llama-3.3-70b"],
    },
    "mistral": {
        "yalin": ["mistral-small-latest"],
        "alaz": ["mistral-small-latest", "mistral-large-latest"],
        "kun": ["mistral-large-latest", "mistral-small-latest"],
    },
    "github": {
        "yalin": ["gpt-4o-mini"],
        "alaz": ["gpt-4o", "gpt-4o-mini"],
        "kun": ["gpt-4o", "DeepSeek-R1"],
    },
}

VOICE_MAP: Dict[str, str] = {
    "ahmet": "tr-TR-AhmetNeural",
    "emel": "tr-TR-EmelNeural",
}


# =============================================================================
# 2. .ENV YÜKLEYİCİ VE ÇOKLU API ANAHTAR HAVUZU (KEY POOL)
# =============================================================================

def _parse_dotenv_file(env_path: Path) -> Dict[str, str]:
    parsed: Dict[str, str] = {}
    if not env_path.is_file():
        return parsed
    try:
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            if k:
                parsed[k] = v
    except Exception:
        pass
    return parsed


def load_all_env_keys(extra_env_paths: Optional[Sequence[Path]] = None) -> Dict[str, str]:
    """
    Ortam değişkenlerini ve proje kökündeki .env dosyalarını birleştirerek okur.
    Numaralı anahtarları (ör. GEMINI_API_KEY_1, GEMINI_API_KEY_2) da otomatik olarak
    ana anahtar listesine (virgülle ayrılmış) ekler.
    """
    app_dir = Path(__file__).resolve().parent
    candidate_paths: List[Path] = [
        app_dir.parent / ".env",
        app_dir.parent.parent / ".env",
        Path.cwd() / ".env",
    ]
    if extra_env_paths:
        candidate_paths.extend(extra_env_paths)

    merged: Dict[str, str] = {}
    for p in candidate_paths:
        for k, v in _parse_dotenv_file(p).items():
            if v and k not in merged:
                merged[k] = v

    # Ortam değişkenleri (.env üzerinde önceliklidir)
    for k, v in os.environ.items():
        if v:
            merged[k] = v

    # Anahtar havuzu birleştirme: KEY + KEYS + KEY_1..KEY_10
    pool_bases = (
        "GEMINI_API_KEY",
        "GROQ_API_KEY",
        "OPENROUTER_API_KEY",
        "TAVILY_API_KEY",
        "BILGE_API_KEY",
        "CEREBRAS_API_KEY",
        "MISTRAL_API_KEY",
        "GITHUB_MODELS_API_KEY",
    )
    result: Dict[str, str] = {}
    for base in pool_bases:
        collected: List[str] = []
        for var_name in (base, f"{base}S"):
            raw = merged.get(var_name, "")
            if raw:
                collected.extend(x.strip() for x in raw.split(",") if x.strip())
        for idx in range(1, 16):
            raw_i = merged.get(f"{base}_{idx}", "")
            if raw_i:
                collected.extend(x.strip() for x in raw_i.split(",") if x.strip())

        # Tekrarları sırayı koruyarak temizle
        unique_keys = list(dict.fromkeys(collected))
        result[base] = ",".join(unique_keys)

    # Ek yapılandırma alanları (BİLGE uç noktası ve özel model tercihleri)
    for cfg_key in (
        "BILGE_API_BASE_URL",
        "BILGE_MODEL",
        "GEMINI_MODEL",
        "GROQ_MODEL",
        "OPENROUTER_MODEL",
        "CEREBRAS_MODEL",
        "MISTRAL_MODEL",
        "GITHUB_MODELS_MODEL",
    ):
        result[cfg_key] = merged.get(cfg_key, "").strip()

    return result


class ApiKeyPool:
    """
    Çoklu API anahtarı havuzu (Round-Robin + 429/Kota Soğuma Korumalı).
    15-16+ beta kullanıcısı eşzamanlı çalışırken tek anahtarın kotası dolduğunda
    sıfır kesintiyle havuzdaki sıradaki sağlıklı anahtara geçer.
    """

    def __init__(self, raw_keys: str = "", default_cooldown_sec: int = 65) -> None:
        self._lock = threading.Lock()
        self._keys: List[str] = [k.strip() for k in (raw_keys or "").split(",") if k.strip()]
        self._keys = list(dict.fromkeys(self._keys))
        self._cursor: int = 0
        self._cooldown_until: Dict[str, float] = {}
        self._default_cooldown = max(5, int(default_cooldown_sec))

    @property
    def enabled(self) -> bool:
        return len(self._keys) > 0

    @property
    def count(self) -> int:
        return len(self._keys)

    def get_key(self) -> str:
        """Sağlıklı bir sonraki anahtarı döndürür; hepsi soğumadaysa en erken açılacak olanı verir."""
        with self._lock:
            if not self._keys:
                return ""
            now = time.monotonic()
            n = len(self._keys)
            for offset in range(n):
                idx = (self._cursor + offset) % n
                cand = self._keys[idx]
                if self._cooldown_until.get(cand, 0.0) <= now:
                    self._cursor = (idx + 1) % n
                    return cand

            # Tüm anahtarlar geçici soğumadaysa soğuma süresi en yakın biteni seç
            best = min(self._keys, key=lambda k: self._cooldown_until.get(k, 0.0))
            return best

    def iter_keys(self) -> List[str]:
        """Tek bir istekte sırayla denenebilecek sağlıklı anahtar listesini döndürür."""
        with self._lock:
            if not self._keys:
                return []
            now = time.monotonic()
            n = len(self._keys)
            healthy: List[str] = []
            cooling: List[str] = []
            for offset in range(n):
                idx = (self._cursor + offset) % n
                k = self._keys[idx]
                if self._cooldown_until.get(k, 0.0) <= now:
                    healthy.append(k)
                else:
                    cooling.append(k)
            if healthy:
                self._cursor = (self._cursor + 1) % n
            return healthy + cooling

    def mark_rate_limited(self, key: str, cooldown_sec: Optional[int] = None) -> None:
        """HTTP 429 veya kota aşımında anahtarı geçici soğumaya alır."""
        if not key:
            return
        with self._lock:
            sec = self._default_cooldown if cooldown_sec is None else max(1, int(cooldown_sec))
            self._cooldown_until[key] = time.monotonic() + sec

    def healthy_count(self) -> int:
        with self._lock:
            now = time.monotonic()
            return sum(1 for k in self._keys if self._cooldown_until.get(k, 0.0) <= now)


# =============================================================================
# 3. STANDART SAĞLAYICI ARAYÜZÜ (BaseProvider) VE ADAPTÖRLER
# =============================================================================

class ProviderError(RuntimeError):
    """Sağlayıcı HTTP/kota hatalarını yapısal olarak taşır."""

    def __init__(self, message: str, status_code: int = 0, retryable_key: bool = False) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.retryable_key = retryable_key


class BaseProvider:
    """Tüm yapay zekâ sağlayıcı adaptörlerinin (Gemini, Groq, OpenRouter, BİLGE vb.) temel sınıfı."""

    def __init__(
        self,
        provider_id: str,
        display_name: str,
        key_pool: ApiKeyPool,
        tier_models: Dict[str, List[str]],
        custom_model: str = "",
        supports_vision: bool = False,
        supports_pdf: bool = False,
    ) -> None:
        self.provider_id = provider_id
        self.display_name = display_name
        self.key_pool = key_pool
        self.tier_models = {k: list(v) for k, v in tier_models.items()}
        self.custom_model = (custom_model or "").strip()
        self.supports_vision = supports_vision
        self.supports_pdf = supports_pdf

    @property
    def enabled(self) -> bool:
        return self.key_pool.enabled

    def get_models_for_tier(self, tier: str = "alaz") -> List[str]:
        base = list(self.tier_models.get(tier) or self.tier_models.get("alaz") or [])
        if self.custom_model:
            base = [self.custom_model] + [m for m in base if m != self.custom_model]
        return list(dict.fromkeys(base))

    def all_models(self) -> List[str]:
        models: List[str] = []
        if self.custom_model:
            models.append(self.custom_model)
        for t in ("kun", "alaz", "yalin"):
            for m in self.tier_models.get(t, []):
                if m not in models:
                    models.append(m)
        return models

    def stream_chat(
        self,
        messages: Sequence[Dict[str, str]],
        model: str,
        attachments: Optional[Sequence[AttachmentPart]] = None,
        temperature: float = 0.35,
        max_tokens: int = 8192,
        enable_thinking: bool = False,
    ) -> Iterator[Tuple[str, str]]:
        raise NotImplementedError

    def complete_chat(
        self,
        messages: Sequence[Dict[str, str]],
        model: str,
        temperature: float = 0.2,
        max_tokens: int = 4096,
    ) -> str:
        parts: List[str] = []
        for ev, val in self.stream_chat(
            messages=messages,
            model=model,
            attachments=None,
            temperature=temperature,
            max_tokens=max_tokens,
            enable_thinking=False,
        ):
            if ev == "token":
                parts.append(val)
        return "".join(parts).strip()


class GeminiProvider(BaseProvider):
    """
    Google AI Studio (Gemini) REST SSE Adaptörü.
    - 1M bağlam + doğrudan görsel ve PDF (inlineData) desteği.
    - Düşünme (thought) parçalarını ayrı akış olayı olarak iletir.
    - Geniş çıktı token bütçesiyle IMF PDF gibi yoğun belgelerde boş yanıt kesintisini önler.
    """

    BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"

    def __init__(self, key_pool: ApiKeyPool, custom_model: str = "") -> None:
        super().__init__(
            provider_id="gemini",
            display_name="Google AI Studio (Gemini)",
            key_pool=key_pool,
            tier_models=DEFAULT_MODEL_CHAINS["gemini"],
            custom_model=custom_model,
            supports_vision=True,
            supports_pdf=True,
        )

    def _build_payload(
        self,
        messages: Sequence[Dict[str, str]],
        attachments: Optional[Sequence[AttachmentPart]],
        temperature: float,
        max_tokens: int,
        enable_thinking: bool,
        model: str,
    ) -> Dict[str, Any]:
        system_chunks: List[str] = []
        contents: List[Dict[str, Any]] = []

        for msg in messages:
            role = msg.get("role", "user")
            text = str(msg.get("content", "")).strip()
            if not text:
                continue
            if role == "system":
                system_chunks.append(text)
            else:
                g_role = "model" if role == "assistant" else "user"
                contents.append({"role": g_role, "parts": [{"text": text}]})

        if not contents:
            contents.append({"role": "user", "parts": [{"text": "Merhaba"}]})

        # Ekli görsel veya PDF'leri son kullanıcı mesajına bağla
        if attachments:
            target_msg = contents[-1] if contents[-1]["role"] == "user" else None
            if target_msg is None:
                target_msg = {"role": "user", "parts": []}
                contents.append(target_msg)
            for att in attachments:
                b64 = base64.b64encode(att.data_bytes).decode("ascii")
                target_msg["parts"].append(
                    {"inline_data": {"mime_type": att.mime_type, "data": b64}}
                )

        gen_cfg: Dict[str, Any] = {
            "temperature": float(temperature),
            "maxOutputTokens": max(2048, int(max_tokens)),
        }
        # 2.5 serisinde düşünme bütçesi nihai cevabı ezmesin diye dengeli sınırla
        if "2.5" in model:
            gen_cfg["thinkingConfig"] = {
                "includeThoughts": bool(enable_thinking),
                "thinkingBudget": 4096 if enable_thinking else 0,
            }

        payload: Dict[str, Any] = {
            "contents": contents,
            "generationConfig": gen_cfg,
        }
        if system_chunks:
            payload["system_instruction"] = {"parts": [{"text": "\n\n".join(system_chunks)}]}
        return payload

    def stream_chat(
        self,
        messages: Sequence[Dict[str, str]],
        model: str,
        attachments: Optional[Sequence[AttachmentPart]] = None,
        temperature: float = 0.35,
        max_tokens: int = 8192,
        enable_thinking: bool = False,
    ) -> Iterator[Tuple[str, str]]:
        keys = self.key_pool.iter_keys()
        if not keys:
            raise ProviderError("Gemini API anahtarı tanımlı değil.", status_code=401)

        payload = self._build_payload(
            messages=messages,
            attachments=attachments,
            temperature=temperature,
            max_tokens=max_tokens,
            enable_thinking=enable_thinking,
            model=model,
        )
        body_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        last_err: Optional[Exception] = None

        for api_key in keys:
            url = f"{self.BASE_URL}/{urllib.parse.quote(model)}:streamGenerateContent?alt=sse&key={urllib.parse.quote(api_key)}"
            req = urllib.request.Request(
                url,
                data=body_bytes,
                headers={"Content-Type": "application/json", "User-Agent": "GokboruAI/3.0"},
                method="POST",
            )
            emitted_any_token = False
            try:
                with urllib.request.urlopen(req, timeout=90) as resp:
                    for raw_line in resp:
                        line = raw_line.decode("utf-8", errors="ignore").strip()
                        if not line.startswith("data:"):
                            continue
                        data_str = line[5:].strip()
                        if not data_str or data_str == "[DONE]":
                            continue
                        try:
                            chunk = json.loads(data_str)
                        except json.JSONDecodeError:
                            continue
                        candidates = chunk.get("candidates") or []
                        if not candidates:
                            continue
                        parts = (candidates[0].get("content") or {}).get("parts") or []
                        for part in parts:
                            txt = str(part.get("text") or "")
                            if not txt:
                                continue
                            if part.get("thought"):
                                yield ("thought", txt)
                            else:
                                emitted_any_token = True
                                yield ("token", txt)
                if emitted_any_token:
                    return
                raise ProviderError(f"Gemini ({model}) boş yanıt döndürdü.", status_code=204)
            except urllib.error.HTTPError as exc:
                err_body = ""
                try:
                    err_body = exc.read().decode("utf-8", errors="ignore")[:300]
                except Exception:
                    pass
                is_quota = exc.code in (429, 503) or "RESOURCE_EXHAUSTED" in err_body
                if is_quota:
                    self.key_pool.mark_rate_limited(api_key)
                    last_err = ProviderError(f"Gemini HTTP {exc.code}: {err_body}", exc.code, retryable_key=True)
                    if not emitted_any_token:
                        continue
                raise ProviderError(f"Gemini HTTP {exc.code}: {err_body}", exc.code) from exc
            except Exception as exc:
                last_err = exc
                if emitted_any_token:
                    return
                continue

        raise ProviderError(f"Gemini tüm anahtarlarda başarısız: {last_err}")


class OpenAICompatibleProvider(BaseProvider):
    """
    OpenAI Chat Completions SSE formatıyla konuşan evrensel sağlayıcı adaptörü.
    Groq, OpenRouter, BİLGE AI (TÜBİTAK yerli uç nokta), Cerebras, Mistral ve GitHub Models
    tek bir temiz ve test edilmiş adaptör üzerinden çalışır.
    """

    def __init__(
        self,
        provider_id: str,
        display_name: str,
        base_url: str,
        key_pool: ApiKeyPool,
        tier_models: Dict[str, List[str]],
        custom_model: str = "",
        extra_headers: Optional[Dict[str, str]] = None,
        allow_keyless_local: bool = False,
    ) -> None:
        super().__init__(
            provider_id=provider_id,
            display_name=display_name,
            key_pool=key_pool,
            tier_models=tier_models,
            custom_model=custom_model,
            supports_vision=False,
            supports_pdf=False,
        )
        self.base_url = (base_url or "").rstrip("/")
        self.extra_headers = dict(extra_headers or {})
        self.allow_keyless_local = allow_keyless_local

    @property
    def enabled(self) -> bool:
        if not self.base_url:
            return False
        return self.key_pool.enabled or self.allow_keyless_local

    def stream_chat(
        self,
        messages: Sequence[Dict[str, str]],
        model: str,
        attachments: Optional[Sequence[AttachmentPart]] = None,
        temperature: float = 0.35,
        max_tokens: int = 8192,
        enable_thinking: bool = False,
    ) -> Iterator[Tuple[str, str]]:
        if not self.enabled:
            raise ProviderError(f"{self.display_name} yapılandırılmamış.", status_code=401)

        keys = self.key_pool.iter_keys() if self.key_pool.enabled else [""]
        clean_msgs = [
            {"role": m.get("role", "user"), "content": str(m.get("content", ""))}
            for m in messages
            if str(m.get("content", "")).strip()
        ]
        payload = {
            "model": model,
            "messages": clean_msgs,
            "temperature": float(temperature),
            "max_tokens": max(512, int(max_tokens)),
            "stream": True,
        }
        body_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        endpoint = self.base_url if self.base_url.endswith("/chat/completions") else f"{self.base_url}/chat/completions"
        last_err: Optional[Exception] = None

        for api_key in keys:
            headers = {
                "Content-Type": "application/json",
                "User-Agent": "GokboruAI/3.0",
                **self.extra_headers,
            }
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"

            req = urllib.request.Request(endpoint, data=body_bytes, headers=headers, method="POST")
            emitted_any_token = False
            in_think_tag = False

            try:
                with urllib.request.urlopen(req, timeout=75) as resp:
                    for raw_line in resp:
                        line = raw_line.decode("utf-8", errors="ignore").strip()
                        if not line.startswith("data:"):
                            continue
                        data_str = line[5:].strip()
                        if not data_str or data_str == "[DONE]":
                            break
                        try:
                            chunk = json.loads(data_str)
                        except json.JSONDecodeError:
                            continue
                        choices = chunk.get("choices") or []
                        if not choices:
                            continue
                        delta = choices[0].get("delta") or {}

                        # Reasoning / Thinking alanları (DeepSeek R1, Qwen3, gpt-oss vb.)
                        reasoning = delta.get("reasoning_content") or delta.get("reasoning") or ""
                        if reasoning:
                            yield ("thought", str(reasoning))

                        content = str(delta.get("content") or "")
                        if not content:
                            continue

                        # Bazı açık kaynak modeller <think>...</think> etiketini içerikte gönderir
                        if "<think>" in content:
                            in_think_tag = True
                            before, after = content.split("<think>", 1)
                            if before:
                                emitted_any_token = True
                                yield ("token", before)
                            content = after
                        if in_think_tag:
                            if "</think>" in content:
                                th, rest = content.split("</think>", 1)
                                if th:
                                    yield ("thought", th)
                                in_think_tag = False
                                if rest:
                                    emitted_any_token = True
                                    yield ("token", rest)
                            else:
                                yield ("thought", content)
                        else:
                            emitted_any_token = True
                            yield ("token", content)

                if emitted_any_token:
                    return
                raise ProviderError(f"{self.display_name} ({model}) boş yanıt döndürdü.", status_code=204)
            except urllib.error.HTTPError as exc:
                err_body = ""
                try:
                    err_body = exc.read().decode("utf-8", errors="ignore")[:300]
                except Exception:
                    pass
                is_quota = exc.code in (429, 503)
                if is_quota and api_key:
                    self.key_pool.mark_rate_limited(api_key)
                    last_err = ProviderError(
                        f"{self.display_name} HTTP {exc.code}: {err_body}", exc.code, retryable_key=True
                    )
                    if not emitted_any_token:
                        continue
                raise ProviderError(f"{self.display_name} HTTP {exc.code}: {err_body}", exc.code) from exc
            except Exception as exc:
                last_err = exc
                if emitted_any_token:
                    return
                continue

        raise ProviderError(f"{self.display_name} tüm anahtarlarda başarısız: {last_err}")


# =============================================================================
# 4. ABACUS AI TARZI AUTO-ROUTER + YALIN/ALAZ/KÜN MODEL YÖNLENDİRİCİSİ
# =============================================================================

class ModelRouter:
    """
    Çoklu sağlayıcıları, anahtar havuzlarını, Gökbörü Yalın/Alaz/Kün katmanlarını
    ve Abacus AI tarzı Otomatik/Manuel yönlendirmeyi yöneten merkezi yönlendirici.
    """

    def __init__(self, keys: Optional[Dict[str, str]] = None) -> None:
        self.keys: Dict[str, str] = dict(keys if keys is not None else load_all_env_keys())

        self.tavily_pool = ApiKeyPool(self.keys.get("TAVILY_API_KEY", ""))

        # Sağlayıcıları oluştur
        self.gemini = GeminiProvider(
            key_pool=ApiKeyPool(self.keys.get("GEMINI_API_KEY", "")),
            custom_model=self.keys.get("GEMINI_MODEL", ""),
        )
        self.groq = OpenAICompatibleProvider(
            provider_id="groq",
            display_name="Groq",
            base_url="https://api.groq.com/openai/v1",
            key_pool=ApiKeyPool(self.keys.get("GROQ_API_KEY", "")),
            tier_models=DEFAULT_MODEL_CHAINS["groq"],
            custom_model=self.keys.get("GROQ_MODEL", ""),
        )
        self.openrouter = OpenAICompatibleProvider(
            provider_id="openrouter",
            display_name="OpenRouter",
            base_url="https://openrouter.ai/api/v1",
            key_pool=ApiKeyPool(self.keys.get("OPENROUTER_API_KEY", "")),
            tier_models=DEFAULT_MODEL_CHAINS["openrouter"],
            custom_model=self.keys.get("OPENROUTER_MODEL", ""),
            extra_headers={
                "HTTP-Referer": "https://gokboru.ai",
                "X-Title": "GOKBORU AI v3.0",
            },
        )
        # BİLGE AI (TÜBİTAK / Yerel veya Kurumsal OpenAI-Uyumlu Uç Nokta)
        bilge_url = self.keys.get("BILGE_API_BASE_URL", "")
        self.bilge = OpenAICompatibleProvider(
            provider_id="bilge",
            display_name="BİLGE AI (Yerli/TÜBİTAK)",
            base_url=bilge_url,
            key_pool=ApiKeyPool(self.keys.get("BILGE_API_KEY", "")),
            tier_models=DEFAULT_MODEL_CHAINS["bilge"],
            custom_model=self.keys.get("BILGE_MODEL", "") or "bilge-27b",
            allow_keyless_local=bool(bilge_url),
        )
        self.cerebras = OpenAICompatibleProvider(
            provider_id="cerebras",
            display_name="Cerebras",
            base_url="https://api.cerebras.ai/v1",
            key_pool=ApiKeyPool(self.keys.get("CEREBRAS_API_KEY", "")),
            tier_models=DEFAULT_MODEL_CHAINS["cerebras"],
            custom_model=self.keys.get("CEREBRAS_MODEL", ""),
        )
        self.mistral = OpenAICompatibleProvider(
            provider_id="mistral",
            display_name="Mistral AI",
            base_url="https://api.mistral.ai/v1",
            key_pool=ApiKeyPool(self.keys.get("MISTRAL_API_KEY", "")),
            tier_models=DEFAULT_MODEL_CHAINS["mistral"],
            custom_model=self.keys.get("MISTRAL_MODEL", ""),
        )
        self.github = OpenAICompatibleProvider(
            provider_id="github",
            display_name="GitHub Models",
            base_url="https://models.inference.ai.azure.com",
            key_pool=ApiKeyPool(self.keys.get("GITHUB_MODELS_API_KEY", "")),
            tier_models=DEFAULT_MODEL_CHAINS["github"],
            custom_model=self.keys.get("GITHUB_MODELS_MODEL", ""),
        )

        self.providers: Dict[str, BaseProvider] = {
            "gemini": self.gemini,
            "groq": self.groq,
            "openrouter": self.openrouter,
            "bilge": self.bilge,
            "cerebras": self.cerebras,
            "mistral": self.mistral,
            "github": self.github,
        }

    @property
    def tavily_api_key(self) -> str:
        """Havuzdan sıradaki sağlıklı Tavily web arama anahtarını döndürür."""
        return self.tavily_pool.get_key()

    def resolve_tier(self, mode: str = "fast", tier: Optional[str] = None) -> str:
        if tier and tier.strip().lower() in TIER_DEFINITIONS:
            return tier.strip().lower()
        return MODE_TO_DEFAULT_TIER.get((mode or "fast").strip().lower(), "yalin")

    def status_summary(self) -> Dict[str, Any]:
        """main.py ve manifest_builder.py ile tam uyumlu canlı sağlayıcı durum özeti."""
        summary: Dict[str, Any] = {}
        for pid, prov in self.providers.items():
            summary[pid] = {
                "configured": prov.enabled,
                "display_name": prov.display_name,
                "key_count": prov.key_pool.count,
                "healthy_keys": prov.key_pool.healthy_count(),
                "active_chain": prov.all_models() if prov.enabled else [],
                "supports_vision": prov.supports_vision,
                "supports_pdf": prov.supports_pdf,
            }
        summary["tavily"] = {
            "configured": self.tavily_pool.enabled,
            "key_count": self.tavily_pool.count,
        }
        summary["tiers"] = {
            tid: {"label": info["label"], "subtitle": info["subtitle"]}
            for tid, info in TIER_DEFINITIONS.items()
        }
        return summary

    def list_available_models(self) -> List[Dict[str, Any]]:
        """
        Arayüzdeki Abacus tarzı Manuel Model Seçici için YALNIZCA .env'de gerçekten
        yapılandırılmış ve aktif olan modellerin listesini döndürür.
        """
        items: List[Dict[str, Any]] = [
            {
                "id": "auto",
                "provider": "auto",
                "label": "Otomatik Yönlendirici (Önerilen)",
                "badge": "Auto",
            }
        ]
        for pid in ("gemini", "groq", "bilge", "openrouter", "cerebras", "mistral", "github"):
            prov = self.providers[pid]
            if not prov.enabled:
                continue
            for m in prov.all_models():
                items.append(
                    {
                        "id": f"{pid}/{m}",
                        "provider": pid,
                        "model": m,
                        "label": f"{prov.display_name} — {m}",
                        "badge": pid.upper(),
                    }
                )
        return items

    def plan_candidate_chain(
        self,
        messages: Sequence[Dict[str, str]],
        mode: str = "fast",
        tier: Optional[str] = None,
        attachments: Optional[Sequence[AttachmentPart]] = None,
        prefer_large_context: bool = False,
        model_override: Optional[str] = None,
    ) -> List[Tuple[str, str]]:
        """
        Abacus AI tarzı Otomatik Yönlendirici + Manuel Seçim zincir planlayıcısı.
        Dönüş: [(provider_id, model_name), ...]
        """
        resolved_tier = self.resolve_tier(mode=mode, tier=tier)
        total_chars = sum(len(str(m.get("content", ""))) for m in messages)
        needs_multimodal = bool(attachments)
        needs_large = prefer_large_context or total_chars > 22_000

        chain: List[Tuple[str, str]] = []

        # 1. Manuel model seçildiyse (ve 'auto' değilse) en başa koy
        override = (model_override or "").strip()
        if override and override.lower() != "auto" and "/" in override:
            o_pid, o_model = override.split("/", 1)
            o_pid = o_pid.strip().lower()
            o_model = o_model.strip()
            prov = self.providers.get(o_pid)
            if prov and prov.enabled and o_model:
                # Eğer görsel/PDF varsa ve manuel seçilen model desteklemiyorsa yine de dener,
                # ardından yedek olarak Gemini'ye düşer.
                chain.append((o_pid, o_model))

        # 2. Otomatik yönlendirme sırasını belirle
        base_order = list(TIER_DEFINITIONS[resolved_tier]["provider_order"])
        if needs_multimodal or needs_large:
            base_order = ["gemini"] + [p for p in base_order if p != "gemini"]

        for pid in base_order:
            prov = self.providers.get(pid)
            if not prov or not prov.enabled:
                continue
            for m in prov.get_models_for_tier(resolved_tier):
                pair = (pid, m)
                if pair not in chain:
                    chain.append(pair)

        return chain

    def stream_smart(
        self,
        messages: Sequence[Dict[str, str]],
        mode: str = "fast",
        attachments: Optional[Sequence[AttachmentPart]] = None,
        prefer_large_context: bool = False,
        temperature: float = 0.35,
        tier: Optional[str] = None,
        model_override: Optional[str] = None,
    ) -> Iterator[Tuple[str, Any]]:
        """
        Planlanan model zinciri üzerinden akış üretir.
        Herhangi bir sağlayıcı/model kota veya ağ hatası verirse otomatik sıradaki yedeğe geçer.
        """
        resolved_tier = self.resolve_tier(mode=mode, tier=tier)
        max_tokens = int(TIER_DEFINITIONS[resolved_tier]["max_output_tokens"])
        enable_thinking = resolved_tier == "kun" or mode in ("deep", "council")

        chain = self.plan_candidate_chain(
            messages=messages,
            mode=mode,
            tier=resolved_tier,
            attachments=attachments,
            prefer_large_context=prefer_large_context,
            model_override=model_override,
        )
        if not chain:
            raise RuntimeError(
                "Aktif yapay zekâ sağlayıcısı bulunamadı. Lütfen .env dosyasına en az bir API anahtarı ekleyin."
            )

        errors: List[str] = []
        for idx, (pid, model_name) in enumerate(chain):
            prov = self.providers[pid]
            if idx > 0:
                yield ("fallback", f"Yedek motora geçildi: {prov.display_name} ({model_name})")
            yield ("model", f"{pid}/{model_name}")

            emitted_token = False
            try:
                use_atts = attachments if (prov.supports_vision or prov.supports_pdf) else None
                for ev, val in prov.stream_chat(
                    messages=messages,
                    model=model_name,
                    attachments=use_atts,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    enable_thinking=enable_thinking,
                ):
                    if ev == "token":
                        emitted_token = True
                    yield (ev, val)
                if emitted_token:
                    return
            except Exception as exc:
                errors.append(f"{pid}/{model_name}: {exc}")
                if emitted_token:
                    return
                continue

        raise RuntimeError("Tüm yapay zekâ motorları başarısız oldu: " + " | ".join(errors[:3]))

    def complete_second_opinion(
        self,
        messages: Sequence[Dict[str, str]],
        primary_provider: str = "gemini",
        temperature: float = 0.25,
    ) -> Tuple[str, str]:
        """Konsey Modu için birincil motordan farklı bir sağlayıcıyla bağımsız hakem görüşü alır."""
        preferred = [p for p in ("groq", "gemini", "bilge", "openrouter", "mistral", "cerebras", "github") if p != primary_provider]
        preferred.append(primary_provider)

        for pid in preferred:
            prov = self.providers.get(pid)
            if not prov or not prov.enabled:
                continue
            for model_name in prov.get_models_for_tier("alaz")[:2]:
                try:
                    txt = prov.complete_chat(messages=messages, model=model_name, temperature=temperature, max_tokens=2048)
                    if txt:
                        return (f"{pid}/{model_name}", txt)
                except Exception:
                    continue
        return ("", "")

    def complete_background(
        self,
        messages: Sequence[Dict[str, str]],
        temperature: float = 0.15,
    ) -> str:
        """Arka plan görevleri (hafıza, özet, Python kodu, norm damıtma) için hızlı ve kararlı tamamlayıcı."""
        for pid in ("groq", "cerebras", "gemini", "bilge", "mistral", "openrouter", "github"):
            prov = self.providers.get(pid)
            if not prov or not prov.enabled:
                continue
            for model_name in prov.get_models_for_tier("yalin")[:2]:
                try:
                    txt = prov.complete_chat(messages=messages, model=model_name, temperature=temperature, max_tokens=2048)
                    if txt:
                        return txt
                except Exception:
                    continue
        return ""


# =============================================================================
# 5. SESLİ SOHBET (GROQ WHISPER STT) VE TEMİZLENMİŞ TÜRKÇE TTS / PODCAST
# =============================================================================

def transcribe_audio_groq(
    audio_bytes: bytes,
    filename: str = "voice.webm",
    api_key: str = "",
    language: str = "tr",
) -> str:
    """Groq Whisper-large-v3-turbo ile Türkçe ses çözümleme (çoklu anahtar havuzu destekli)."""
    pool = ApiKeyPool(api_key or load_all_env_keys().get("GROQ_API_KEY", ""))
    keys = pool.iter_keys()
    if not keys:
        raise RuntimeError("Ses çözümleme için GROQ_API_KEY tanımlı değil.")

    boundary = f"----GokboruBoundary{uuid.uuid4().hex}"
    body = io.BytesIO()
    for field_name, field_val in (("model", "whisper-large-v3-turbo"), ("language", language), ("response_format", "json")):
        body.write(f"--{boundary}\r\n".encode("utf-8"))
        body.write(f'Content-Disposition: form-data; name="{field_name}"\r\n\r\n'.encode("utf-8"))
        body.write(f"{field_val}\r\n".encode("utf-8"))

    safe_fn = Path(filename or "voice.webm").name
    body.write(f"--{boundary}\r\n".encode("utf-8"))
    body.write(f'Content-Disposition: form-data; name="file"; filename="{safe_fn}"\r\n'.encode("utf-8"))
    body.write(b"Content-Type: application/octet-stream\r\n\r\n")
    body.write(audio_bytes)
    body.write(f"\r\n--{boundary}--\r\n".encode("utf-8"))
    payload_bytes = body.getvalue()

    last_err: Optional[Exception] = None
    for key in keys:
        req = urllib.request.Request(
            "https://api.groq.com/openai/v1/audio/transcriptions",
            data=payload_bytes,
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": f"multipart/form-data; boundary={boundary}",
                "User-Agent": "GokboruAI/3.0",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return str(data.get("text") or "").strip()
        except urllib.error.HTTPError as exc:
            if exc.code in (429, 503):
                pool.mark_rate_limited(key)
                last_err = exc
                continue
            raise
        except Exception as exc:
            last_err = exc
            continue

    raise RuntimeError(f"Whisper ses çözümleme başarısız: {last_err}")


def _clean_text_for_tts(text: str) -> str:
    """Markdown, kod blokları, URL ve mekanik sembolleri temizleyerek doğal okuma metni üretir."""
    t = re.sub(r"```[\s\S]*?```", " Kod bloğu ekranda gösterildi. ", text or "")
    t = re.sub(r"https?://\S+", "", t)
    t = re.sub(r"\$\$([\s\S]*?)\$\$|\$([^$\n]+)\$", " matematiksel ifade ", t)
    t = re.sub(r"[#*_`>|~]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t[:3200]


async def synthesize_speech_mp3(text: str, voice_key: str = "ahmet") -> bytes:
    """Temizlenmiş metin ve doğal hız (+0%) ile Türkçe MP3 ses üretir."""
    try:
        import edge_tts  # type: ignore
    except ImportError as exc:
        raise RuntimeError("edge-tts kurulu değil (pip install edge-tts).") from exc

    clean = _clean_text_for_tts(text)
    if not clean:
        raise ValueError("Seslendirilecek metin boş.")

    voice_name = VOICE_MAP.get((voice_key or "ahmet").strip().lower(), VOICE_MAP["ahmet"])
    comm = edge_tts.Communicate(clean, voice=voice_name, rate="+0%")
    chunks: List[bytes] = []
    async for msg in comm.stream():
        if msg.get("type") == "audio" and msg.get("data"):
            chunks.append(msg["data"])
    return b"".join(chunks)


async def synthesize_podcast_mp3(turns: Sequence[Tuple[str, str]]) -> bytes:
    """Ahmet & Emel 2 kişilik Türkçe podcast satırlarını tek MP3 akışında birleştirir."""
    audio_parts: List[bytes] = []
    for speaker, line_text in turns:
        clean = _clean_text_for_tts(line_text)
        if not clean:
            continue
        part_bytes = await synthesize_speech_mp3(clean, voice_key=speaker)
        if part_bytes:
            audio_parts.append(part_bytes)
    if not audio_parts:
        raise RuntimeError("Podcast ses verisi üretilemedi.")
    return b"".join(audio_parts)


# =============================================================================
# 6. DAHİLİ BİRİM TESTLERİ (FAZ 4 — PART 1 KABUL TESTİ — İNTERNETSİZ 5/5)
# =============================================================================

def _run_self_tests() -> None:
    # 1. ApiKeyPool çoklu anahtar döndürme ve 429 soğuma testi
    pool = ApiKeyPool("key_a, key_b, key_c, key_a", default_cooldown_sec=30)
    assert pool.count == 3 and pool.healthy_count() == 3
    first = pool.get_key()
    second = pool.get_key()
    assert first != second
    pool.mark_rate_limited("key_a", cooldown_sec=60)
    assert pool.healthy_count() == 2
    assert pool.iter_keys()[0] != "key_a"

    # 2. Gökbörü Yalın / Alaz / Kün + BİLGE AI + Auto-Router planlama testi
    router = ModelRouter(
        keys={
            "GEMINI_API_KEY": "g1,g2",
            "GROQ_API_KEY": "q1,q2,q3",
            "OPENROUTER_API_KEY": "",
            "TAVILY_API_KEY": "t1,t2",
            "BILGE_API_BASE_URL": "http://localhost:8088/v1",
            "BILGE_API_KEY": "bilge_test",
            "BILGE_MODEL": "bilge-27b",
        }
    )
    summary = router.status_summary()
    assert summary["gemini"]["configured"] is True and summary["gemini"]["key_count"] == 2
    assert summary["groq"]["key_count"] == 3
    assert summary["bilge"]["configured"] is True and "bilge-27b" in summary["bilge"]["active_chain"]
    assert summary["openrouter"]["configured"] is False

    # 3. Abacus tarzı otomatik yönlendirme kararları
    yalin_chain = router.plan_candidate_chain([{"role": "user", "content": "Merhaba"}], mode="fast", tier="yalin")
    assert yalin_chain[0][0] == "groq", f"Yalın mod Groq'u seçmeliydi: {yalin_chain}"

    kun_chain = router.plan_candidate_chain([{"role": "user", "content": "Derin analiz"}], mode="deep", tier="kun")
    assert kun_chain[0][0] == "gemini", f"Kün mod Gemini'yi seçmeliydi: {kun_chain}"

    mm_att = [AttachmentPart(mime_type="image/png", data_bytes=b"PNG", filename="test.png")]
    mm_chain = router.plan_candidate_chain([{"role": "user", "content": "Bunu oku"}], mode="fast", tier="yalin", attachments=mm_att)
    assert mm_chain[0][0] == "gemini", "Görsel/PDF ekinde mutlaka Gemini 1M öncelikli olmalı!"

    # 4. Manuel model seçici (model_override) + aktif model listesi filtresi
    avail = router.list_available_models()
    avail_ids = {x["id"] for x in avail}
    assert "auto" in avail_ids and "bilge/bilge-27b" in avail_ids
    assert not any(x["provider"] == "openrouter" for x in avail), "Bağlı olmayan sağlayıcı listede olmamalı!"

    manual_chain = router.plan_candidate_chain(
        [{"role": "user", "content": "Test"}],
        mode="fast",
        model_override="bilge/bilge-27b",
    )
    assert manual_chain[0] == ("bilge", "bilge-27b")

    # 5. Manuel/Birincil hata verince otomatik fallback akışı testi (sahte sağlayıcı ile)
    class _FailingProv(BaseProvider):
        def stream_chat(self, *a, **k):
            raise ProviderError("HTTP 429 Kota Dolu", status_code=429, retryable_key=True)

    class _OkProv(BaseProvider):
        def stream_chat(self, *a, **k):
            yield ("thought", "Türkçe düşünme testi")
            yield ("token", "Yedek motor başarıyla yanıtladı.")

    router.providers["groq"] = _FailingProv("groq", "Groq", ApiKeyPool("q1"), DEFAULT_MODEL_CHAINS["groq"])
    router.providers["gemini"] = _OkProv("gemini", "Gemini", ApiKeyPool("g1"), DEFAULT_MODEL_CHAINS["gemini"])
    events = list(router.stream_smart([{"role": "user", "content": "Selam"}], mode="fast", tier="yalin"))
    ev_types = [e[0] for e in events]
    assert "fallback" in ev_types and "token" in ev_types and "thought" in ev_types

    print("FAZ 4 — PART 1 (providers.py — ANAHTAR HAVUZU + YALIN/ALAZ/KÜN + AUTO-ROUTER + BİLGE) TÜM TESTLER GEÇTİ (5/5)!")


if __name__ == "__main__":
    _run_self_tests()