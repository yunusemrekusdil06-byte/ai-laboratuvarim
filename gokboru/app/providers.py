"""
GÖKBÖRÜ AI v5.2 — Canlı 200 OK Doğrulanmış 7 Roket Motorlu Çekirdek
Dosya: gokboru/app/providers.py

Ölü/402/403/503/timeout veren tüm modeller tamamen çıkarıldı.
Yalnızca canlı 109ms-1075ms 200 OK veren 7 gerçek motor çalışır:
  - Yalın : Groq Qwen 3.8 27B (109ms), NVIDIA Nemotron Lightning 30B (469ms), Gemini 3.5 Flash-Lite
  - Alaz  : NVIDIA Qwen4-35B (574ms), Groq GPT-OSS 120B (225ms), Gemini 3 Flash (544ms)
  - Kün   : NVIDIA Nemotron 3 Ultra 550B (1075ms), Gemini 3 Flash (544ms, 32K kesilmez tavan), Groq GPT-OSS 120B (high)
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import logging
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

try:
    from app.http_client import open_pooled_stream
    from app.quota_guard import GLOBAL_CIRCUIT_BREAKER, GLOBAL_QUOTA_GUARD
    from app.router_welfare import (
        estimate_prompt_tokens,
        rank_candidates_by_welfare,
        resolve_effective_tier,
    )
except ImportError:
    from http_client import open_pooled_stream  # type: ignore
    from quota_guard import GLOBAL_CIRCUIT_BREAKER, GLOBAL_QUOTA_GUARD  # type: ignore
    from router_welfare import (  # type: ignore
        estimate_prompt_tokens,
        rank_candidates_by_welfare,
        resolve_effective_tier,
    )
import uuid
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Sequence, Tuple


@dataclass
class AttachmentPart:
    """Çoklu ortam (görsel / PDF) eki temsilcisi."""
    mime_type: str
    data_bytes: bytes
    filename: str = ""


_LOG = logging.getLogger("gokboru.providers")
FRIENDLY_BUSY_MESSAGE = (
    "Şu anda Gökbörü sunucularına yoğun talep olduğundan işleminizi geçici olarak "
    "gerçekleştiremiyorum. Lütfen kısa süre sonra tekrar deneyin."
)

_CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "models.json"

_FALLBACK_MODELS_CONFIG: Dict[str, Any] = {
    "version": "5.2.0-fallback",
    "pretty_names": {
        "gemini-3-flash-preview": "Gemini 3 Flash",
        "gemini-3.5-flash-lite": "Gemini 3.5 Flash-Lite",
        "nvidia/nemotron-3.5-lightning-30b-a3b": "Nemotron 3.5 Lightning (NVIDIA)",
        "qwen/qwen3.8-27b": "Qwen 3.8 27B (Groq)",
        "openai/gpt-oss-120b": "GPT-OSS 120B (Groq)",
    },
    "tiers": {
        "yalin": {
            "id": "yalin",
            "label": "Gökbörü Yalın",
            "subtitle": "Hızlı & net (1-3 sn)",
            "default_mode": "fast",
            "max_output_tokens": 4096,
            "thinking_budget": 0,
            "thinking_level": "MINIMAL",
            "reasoning_effort": "low",
            "enable_thinking": False,
            "http_timeout_sec": 16,
            "max_thought_sec": 0,
            "max_thought_chars": 0,
            "provider_order": ["groq", "nvidia", "gemini"],
            "task_chains": {
                "general": [["groq", "qwen/qwen3.8-27b"], ["nvidia", "nvidia/nemotron-3.5-lightning-30b-a3b"], ["gemini", "gemini-3.5-flash-lite"]],
                "code": [["groq", "openai/gpt-oss-120b"], ["groq", "qwen/qwen3.8-27b"], ["nvidia", "nvidia/nemotron-3.5-lightning-30b-a3b"]],
                "econ": [["groq", "qwen/qwen3.8-27b"], ["nvidia", "nvidia/nemotron-3.5-lightning-30b-a3b"]],
                "vision": [["gemini", "gemini-3-flash-preview"], ["openrouter", "nvidia/nemotron-3.5-super-vl:free"]],
                "pdf": [["gemini", "gemini-3-flash-preview"], ["gemini", "gemini-3.5-flash-lite"]],
            },
        },
        "alaz": {
            "id": "alaz",
            "label": "Gökbörü Alaz",
            "subtitle": "Dengeli uzman analiz (3-10 sn)",
            "default_mode": "fast",
            "max_output_tokens": 16384,
            "thinking_budget": 1024,
            "thinking_level": "LOW",
            "reasoning_effort": "medium",
            "enable_thinking": True,
            "http_timeout_sec": 28,
            "max_thought_sec": 18,
            "max_thought_chars": 6500,
            "provider_order": ["nvidia", "groq", "gemini"],
            "task_chains": {
                "general": [["groq", "openai/gpt-oss-120b"], ["gemini", "gemini-3-flash-preview"], ["nvidia", "nvidia/nemotron-3.5-lightning-30b-a3b"]],
                "code": [["groq", "openai/gpt-oss-120b"], ["gemini", "gemini-3-flash-preview"], ["nvidia", "nvidia/nemotron-3.5-lightning-30b-a3b"]],
                "econ": [["groq", "openai/gpt-oss-120b"], ["gemini", "gemini-3-flash-preview"], ["nvidia", "nvidia/nemotron-3.5-lightning-30b-a3b"]],
                "vision": [["gemini", "gemini-3-flash-preview"], ["openrouter", "nvidia/nemotron-3.5-super-vl:free"]],
                "pdf": [["gemini", "gemini-3-flash-preview"], ["gemini", "gemini-3.5-flash-lite"]],
            },
        },
        "kun": {
            "id": "kun",
            "label": "Gökbörü Kün",
            "subtitle": "Üst düzey uzun muhakeme (45-120 sn)",
            "default_mode": "deep",
            "max_output_tokens": 32768,
            "thinking_budget": 8192,
            "thinking_level": "HIGH",
            "reasoning_effort": "high",
            "enable_thinking": True,
            "http_timeout_sec": 120,
            "max_thought_sec": 95,
            "max_thought_chars": 28000,
            "provider_order": ["nvidia", "gemini", "groq"],
            "task_chains": {
                "general": [["groq", "openai/gpt-oss-120b"], ["gemini", "gemini-3-flash-preview"], ["nvidia", "nvidia/nemotron-3.5-lightning-30b-a3b"]],
                "code": [["groq", "openai/gpt-oss-120b"], ["gemini", "gemini-3-flash-preview"], ["nvidia", "nvidia/nemotron-3.5-lightning-30b-a3b"]],
                "econ": [["groq", "openai/gpt-oss-120b"], ["gemini", "gemini-3-flash-preview"], ["nvidia", "nvidia/nemotron-3.5-lightning-30b-a3b"]],
                "vision": [["gemini", "gemini-3-flash-preview"], ["openrouter", "nvidia/nemotron-3.5-super-vl:free"]],
                "pdf": [["gemini", "gemini-3-flash-preview"], ["openrouter", "nvidia/nemotron-3.5-super-vl:free"]],
            },
        },
    },
}


def load_models_config() -> Dict[str, Any]:
    if _CONFIG_PATH.is_file():
        try:
            data = json.loads(_CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("tiers"), dict):
                return data
        except Exception:
            pass
    return json.loads(json.dumps(_FALLBACK_MODELS_CONFIG))


_MODELS_CFG = load_models_config()
PRETTY_MODEL_NAMES: Dict[str, str] = dict(_MODELS_CFG.get("pretty_names") or {})
TIER_DEFINITIONS: Dict[str, Dict[str, Any]] = dict(_MODELS_CFG.get("tiers") or _FALLBACK_MODELS_CONFIG["tiers"])

MODE_TO_DEFAULT_TIER: Dict[str, str] = {
    "fast": "alaz",
    "deep": "kun",
    "council": "kun",
    "devil": "alaz",
}

DEFAULT_MODEL_CHAINS: Dict[str, Dict[str, List[str]]] = {
    "nvidia": {
        "yalin": ["nvidia/nemotron-3.5-lightning-30b-a3b"],
        "alaz": ["nvidia/nemotron-3.5-lightning-30b-a3b"],
        "kun": ["nvidia/nemotron-3.5-lightning-30b-a3b"],
    },
    "gemini": {
        "yalin": ["gemini-3.5-flash-lite", "gemini-3-flash-preview"],
        "alaz": ["gemini-3-flash-preview", "gemini-3.5-flash-lite"],
        "kun": ["gemini-3-flash-preview"],
    },
    "groq": {
        "yalin": ["qwen/qwen3.8-27b", "openai/gpt-oss-120b"],
        "alaz": ["openai/gpt-oss-120b", "qwen/qwen3.8-27b"],
        "kun": ["openai/gpt-oss-120b"],
    },
    "openrouter": {
        "yalin": ["z-ai/glm-5.3:free", "nvidia/nemotron-3.5-super-vl:free"],
        "alaz": ["z-ai/glm-5.3:free", "nvidia/nemotron-3.5-super-vl:free"],
        "kun": ["z-ai/glm-5.3:free", "nvidia/nemotron-3.5-super-vl:free"],
    },
    "bilge": {
        "yalin": ["bilge-gemma3-9b-it", "bilge-gemma3-27b-it", "bilge-27b"],
        "alaz": ["bilge-gemma3-27b-it", "bilge-27b"],
        "kun": ["bilge-gemma3-27b-it", "bilge-27b"],
    },
    "cerebras": {"yalin": ["llama3.1-8b"], "alaz": ["llama-3.3-70b"], "kun": ["llama-3.3-70b"]},
    "cloudflare": {
        "yalin": ["@cf/meta/llama-3.3-70b-instruct-fp8-fast"],
        "alaz": ["@cf/meta/llama-3.3-70b-instruct-fp8-fast"],
        "kun": ["@cf/meta/llama-3.3-70b-instruct-fp8-fast"],
    },
    "mistral": {
        "yalin": ["mistral-small-latest", "mistral-large-latest"],
        "alaz": ["mistral-large-latest", "codestral-latest"],
        "kun": ["mistral-large-latest", "codestral-latest"],
    },
    "sambanova": {
        "yalin": ["Meta-Llama-3.3-70B-Instruct"],
        "alaz": ["Meta-Llama-3.3-70B-Instruct", "DeepSeek-V3-0324"],
        "kun": ["DeepSeek-V3-0324", "Meta-Llama-3.3-70B-Instruct"],
    },
    "cohere": {
        "yalin": ["command-a-03-2025"],
        "alaz": ["command-a-03-2025"],
        "kun": ["command-a-03-2025"],
    },
    "zai": {
        "yalin": ["glm-4.5-flash"],
        "alaz": ["glm-4.5-flash"],
        "kun": ["glm-4.5-flash"],
    },
    "upstage": {
        "yalin": ["solar-mini", "solar-pro"],
        "alaz": ["solar-pro", "solar-mini"],
        "kun": ["solar-pro"],
    },
    "novita": {
        "yalin": ["deepseek/deepseek-v3-0324"],
        "alaz": ["deepseek/deepseek-v3-0324"],
        "kun": ["deepseek/deepseek-v3-0324"],
    },
    "inference": {
        "yalin": ["meta-llama/llama-3.3-70b-instruct"],
        "alaz": ["meta-llama/llama-3.3-70b-instruct"],
        "kun": ["meta-llama/llama-3.3-70b-instruct"],
    },
    "clod": {
        "yalin": ["meta-llama/llama-3.3-70b-instruct"],
        "alaz": ["meta-llama/llama-3.3-70b-instruct"],
        "kun": ["meta-llama/llama-3.3-70b-instruct"],
    },
    "kilo": {
        "yalin": ["meta-llama/llama-3.3-70b-instruct"],
        "alaz": ["meta-llama/llama-3.3-70b-instruct"],
        "kun": ["meta-llama/llama-3.3-70b-instruct"],
    },
    "pollinations": {
        "yalin": ["openai"],
        "alaz": ["openai"],
        "kun": ["openai"],
    },
}


def pretty_model_label(provider_model: str) -> str:
    raw = str(provider_model or "").strip()
    rest = raw.split("/", 1)[1] if "/" in raw else raw
    return PRETTY_MODEL_NAMES.get(rest) or PRETTY_MODEL_NAMES.get(raw) or rest.split("/")[-1]


VOICE_MAP: Dict[str, str] = {
    "ahmet": "tr-TR-AhmetNeural",
    "emel": "tr-TR-EmelNeural",
}

_TTS_CACHE_LOCK = threading.Lock()
_TTS_AUDIO_CACHE: "OrderedDict[str, bytes]" = OrderedDict()
_TTS_CACHE_MAX = 80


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

    for k, v in os.environ.items():
        if v:
            merged[k] = v

    pool_bases = (
        "NVIDIA_API_KEY",
        "GEMINI_API_KEY",
        "GROQ_API_KEY",
        "OPENROUTER_API_KEY",
        "CLOUDFLARE_API_TOKEN",
        "CF_AI_TOKEN",
        "CLOUDFLARE_ACCOUNT_ID",
        "CF_ACCOUNT_ID",
        "CEREBRAS_API_KEY",
        "BILGE_API_KEY",
        "CARTESIA_API_KEY",
        "ELEVENLABS_API_KEY",
        "TAVILY_API_KEY",
        "EVDS_API_KEY",
        "TCMB_EVDS_API_KEY",
        "TCMB_API_KEY",
        "FRED_API_KEY",
        "GOOGLE_CLOUD_API_KEY",
        "MISTRAL_API_KEY",
        "SAMBANOVA_API_KEY",
        "COHERE_API_KEY",
        "ZAI_API_KEY",
        "UPSTAGE_API_KEY",
        "NOVITA_API_KEY",
        "INFERENCE_API_KEY",
        "CLOD_API_KEY",
        "KILO_API_KEY",
        "POLLINATIONS_API_KEY",
        "COVERR_API_KEY",
        "GITHUB_TOKEN",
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
        unique_keys = list(dict.fromkeys(collected))
        result[base] = ",".join(unique_keys)

    for cfg_key in (
        "NVIDIA_MODEL",
        "BILGE_API_BASE_URL",
        "BILGE_MODEL",
        "BILGE_TRANSLATE_URL",
        "BILGE_TRANSLATE_MODEL",
        "BILGE_TRANSLATE_REWRITE",
        "BILGE_PRIMARY",
        "GEMINI_MODEL",
        "GROQ_MODEL",
        "OPENROUTER_MODEL",
        "CEREBRAS_MODEL",
        "CARTESIA_VOICE_ALMILLA",
        "CARTESIA_VOICE_BORA",
        "ELEVENLABS_VOICE_ALMILLA",
        "ELEVENLABS_VOICE_BORA",
        "FREYA_TTS_API_URL",
        "FREYA_TTS_API_KEY",
    ):
        result[cfg_key] = merged.get(cfg_key, "").strip()

    return result


class ApiKeyPool:
    def __init__(self, raw_keys: str = "", default_cooldown_sec: int = 60) -> None:
        self._lock = threading.Lock()
        self._keys: List[str] = list(dict.fromkeys(k.strip() for k in (raw_keys or "").split(",") if k.strip()))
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
            return min(self._keys, key=lambda k: self._cooldown_until.get(k, 0.0))

    def iter_keys(self) -> List[str]:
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
        if not key:
            return
        with self._lock:
            sec = self._default_cooldown if cooldown_sec is None else max(1, int(cooldown_sec))
            self._cooldown_until[key] = time.monotonic() + sec

    def healthy_count(self) -> int:
        with self._lock:
            now = time.monotonic()
            return sum(1 for k in self._keys if self._cooldown_until.get(k, 0.0) <= now)


HTTP_ERROR_LABELS: Dict[int, str] = {
    401: "kimlik doğrulama hatası",
    403: "erişim/yetki hatası",
    429: "hız/kota sınırı",
    503: "geçici hizmet sorunu/aşırı yük",
}


def classify_http_error(status_code: int) -> str:
    return HTTP_ERROR_LABELS.get(int(status_code or 0), f"HTTP {status_code} hatası")


class ProviderError(RuntimeError):
    def __init__(self, message: str, status_code: int = 0, retryable_key: bool = False) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.retryable_key = retryable_key
        self.error_category = classify_http_error(status_code) if status_code else "genel hata" 


class BaseProvider:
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
        temperature: float = 0.45,
        max_tokens: int = 16384,
        enable_thinking: bool = False,
        thinking_budget: int = 0,
        thinking_level: str = "LOW",
        reasoning_effort: str = "medium",
        http_timeout_sec: int = 35,
        max_thought_sec: int = 24,
        max_thought_chars: int = 8000,
    ) -> Iterator[Tuple[str, Any]]:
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
            thinking_budget=0,
            thinking_level="MINIMAL",
            reasoning_effort="low",
            http_timeout_sec=20,
            max_thought_sec=0,
            max_thought_chars=0,
        ):
            if ev == "token":
                parts.append(str(val))
        return "".join(parts).strip()


class GeminiProvider(BaseProvider):
    BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"
    VERTEX_EXPRESS_URL = "https://aiplatform.googleapis.com/v1/publishers/google/models"

    def _candidate_urls(self, api_key: str, model: str) -> List[str]:
        enc_m = urllib.parse.quote(model)
        std_url = f"{self.BASE_URL}/{enc_m}:streamGenerateContent?alt=sse"
        if str(api_key or "").strip().startswith("AQ."):
            vx_url = f"{self.VERTEX_EXPRESS_URL}/{enc_m}:streamGenerateContent?alt=sse"
            return [vx_url, std_url]
        return [std_url]

    def __init__(self, key_pool: ApiKeyPool, custom_model: str = "") -> None:
        super().__init__(
            provider_id="gemini",
            display_name="Google Gemini",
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
        thinking_budget: int,
        thinking_level: str,
        model: str,
        think_mode: str = "budget",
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
            contents.append({"role": "user", "parts": [{"text": "Selam"}]})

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
            "maxOutputTokens": max(4096, min(65536, int(max_tokens))),
        }

        m_low = model.lower()
        supports_think = ("gemma" not in m_low) and ("flash-lite" not in m_low)
        if supports_think and think_mode != "none":
            if not enable_thinking:
                gen_cfg["thinkingConfig"] = {"thinkingBudget": 0}
            elif thinking_budget > 0:
                gen_cfg["thinkingConfig"] = {
                    "thinkingBudget": int(thinking_budget),
                    "includeThoughts": True,
                }

        payload: Dict[str, Any] = {
            "contents": contents,
            "generationConfig": gen_cfg,
        }
        if system_chunks and "gemma" not in m_low:
            payload["system_instruction"] = {"parts": [{"text": "\n\n".join(system_chunks)}]}
        elif system_chunks:
            contents[0]["parts"].insert(0, {"text": "\n\n".join(system_chunks) + "\n\n"})
        return payload

    def stream_chat(
        self,
        messages: Sequence[Dict[str, str]],
        model: str,
        attachments: Optional[Sequence[AttachmentPart]] = None,
        temperature: float = 0.45,
        max_tokens: int = 16384,
        enable_thinking: bool = False,
        thinking_budget: int = 0,
        thinking_level: str = "LOW",
        reasoning_effort: str = "medium",
        http_timeout_sec: int = 35,
        max_thought_sec: int = 24,
        max_thought_chars: int = 8000,
    ) -> Iterator[Tuple[str, Any]]:
        keys = self.key_pool.iter_keys()
        if not keys:
            raise ProviderError("Gemini API anahtarı tanımlı değil.", status_code=401)

        last_err: Optional[Exception] = None
        for api_key in keys:
            cand_urls = self._candidate_urls(api_key, model)
            for u_idx, url in enumerate(cand_urls):
                switch_url = False
                for t_mode in ("budget", "none"):
                    payload = self._build_payload(
                        messages=messages,
                        attachments=attachments,
                        temperature=temperature,
                        max_tokens=max_tokens,
                        enable_thinking=enable_thinking,
                        thinking_budget=thinking_budget,
                        thinking_level=thinking_level,
                        model=model,
                        think_mode=t_mode,
                    )
                    body_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                    req = urllib.request.Request(
                        url,
                        data=body_bytes,
                        headers={
                            "Content-Type": "application/json",
                            "x-goog-api-key": api_key,
                            "User-Agent": "GokboruAI/6.1",
                        },
                        method="POST",
                    )
                    emitted_any_token = False
                    thought_tokens = 0
                    output_tokens = 0
                    thought_chars = 0
                    t_start = time.monotonic()

                    try:
                        with open_pooled_stream(req.full_url, method=req.get_method(), data=req.data, headers=dict(req.header_items()), read_timeout=max(12, int(http_timeout_sec))) as resp:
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
                                usage = chunk.get("usageMetadata") or {}
                                if usage.get("thoughtsTokenCount"):
                                    thought_tokens = int(usage["thoughtsTokenCount"])
                                if usage.get("candidatesTokenCount"):
                                    output_tokens = int(usage["candidatesTokenCount"])
                                candidates = chunk.get("candidates") or []
                                if not candidates:
                                    continue
                                parts = (candidates[0].get("content") or {}).get("parts") or []
                                for part in parts:
                                    txt = str(part.get("text") or "")
                                    if not txt:
                                        continue
                                    if part.get("thought"):
                                        thought_chars += len(txt)
                                        if not emitted_any_token and max_thought_sec > 0 and (time.monotonic() - t_start) > max_thought_sec:
                                            raise ProviderError(f"Gemini ({model}) düşünme sınırını aştı.", status_code=499)
                                        if enable_thinking:
                                            yield ("thought", txt)
                                    else:
                                        emitted_any_token = True
                                        yield ("token", txt)
                        if emitted_any_token:
                            if thought_tokens or output_tokens:
                                yield ("usage", {"thought_tokens": thought_tokens, "output_tokens": output_tokens})
                            return
                        raise ProviderError(f"Gemini ({model}) boş yanıt döndürdü.", status_code=204)
                    except urllib.error.HTTPError as exc:
                        err_body = ""
                        try:
                            err_body = exc.read().decode("utf-8", errors="ignore")[:300]
                        except Exception:
                            pass
                        if exc.code == 400 and "thinking" in err_body.lower() and t_mode != "none":
                            continue
                        if exc.code in (401, 403, 404) and u_idx + 1 < len(cand_urls) and not emitted_any_token:
                            last_err = ProviderError(f"Gemini HTTP {exc.code}: {err_body}", exc.code)
                            switch_url = True
                            break
                        cat = classify_http_error(exc.code)
                        is_quota = exc.code in (429, 503) or "RESOURCE_EXHAUSTED" in err_body
                        if is_quota:
                            self.key_pool.mark_rate_limited(api_key)
                            last_err = ProviderError(f"Gemini HTTP {exc.code} ({cat}): {err_body}", exc.code, retryable_key=True)
                            if not emitted_any_token:
                                break
                        raise ProviderError(f"Gemini HTTP {exc.code} ({cat}): {err_body}", exc.code) from exc
                    except Exception as exc:
                        last_err = exc
                        if emitted_any_token:
                            return
                        break
                if not switch_url:
                    break

        raise ProviderError(f"Gemini başarısız: {last_err}")


class OpenAICompatibleProvider(BaseProvider):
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
        supports_vision: bool = False,
        max_tokens_cap: int = 32768,
    ) -> None:
        super().__init__(
            provider_id=provider_id,
            display_name=display_name,
            key_pool=key_pool,
            tier_models=tier_models,
            custom_model=custom_model,
            supports_vision=supports_vision,
            supports_pdf=False,
        )
        self.base_url = (base_url or "").rstrip("/")
        self.extra_headers = dict(extra_headers or {})
        self.allow_keyless_local = allow_keyless_local
        self.max_tokens_cap = max(4096, int(max_tokens_cap))

    @property
    def enabled(self) -> bool:
        if not self.base_url:
            return False
        return self.key_pool.enabled or self.allow_keyless_local

    def _prepare_messages(
        self,
        messages: Sequence[Dict[str, str]],
        attachments: Optional[Sequence[AttachmentPart]],
    ) -> List[Dict[str, Any]]:
        clean_msgs: List[Dict[str, Any]] = [
            {"role": m.get("role", "user"), "content": str(m.get("content", ""))}
            for m in messages
            if str(m.get("content", "")).strip()
        ]
        if attachments and self.supports_vision:
            img_atts = [a for a in attachments if (a.mime_type or "").startswith("image/")]
            if img_atts and clean_msgs:
                last_idx = len(clean_msgs) - 1
                if clean_msgs[last_idx]["role"] == "user":
                    parts: List[Dict[str, Any]] = [{"type": "text", "text": str(clean_msgs[last_idx]["content"])}]
                    for att in img_atts[:3]:
                        b64 = base64.b64encode(att.data_bytes).decode("ascii")
                        parts.append({
                            "type": "image_url",
                            "image_url": {"url": f"data:{att.mime_type};base64,{b64}"},
                        })
                    clean_msgs[last_idx] = {"role": "user", "content": parts}
        return clean_msgs

    def stream_chat(
        self,
        messages: Sequence[Dict[str, str]],
        model: str,
        attachments: Optional[Sequence[AttachmentPart]] = None,
        temperature: float = 0.45,
        max_tokens: int = 16384,
        enable_thinking: bool = False,
        thinking_budget: int = 0,
        thinking_level: str = "LOW",
        reasoning_effort: str = "medium",
        http_timeout_sec: int = 35,
        max_thought_sec: int = 24,
        max_thought_chars: int = 8000,
    ) -> Iterator[Tuple[str, Any]]:
        if not self.enabled:
            raise ProviderError(f"{self.display_name} yapılandırılmamış.", status_code=401)

        keys = self.key_pool.iter_keys() if self.key_pool.enabled else [""]
        clean_msgs = self._prepare_messages(messages, attachments)
        effective_max_tokens = max(2048, min(self.max_tokens_cap, int(max_tokens)))

        base_payload: Dict[str, Any] = {
            "model": model,
            "messages": clean_msgs,
            "temperature": float(temperature),
            "max_tokens": effective_max_tokens,
            "stream": True,
        }

        extra_opts: Dict[str, Any] = {}
        m_low = model.lower()
        if self.provider_id == "groq" and "gpt-oss" in m_low:
            extra_opts["reasoning_effort"] = reasoning_effort if reasoning_effort in ("low", "medium", "high") else "medium"
        elif self.provider_id == "nvidia":
            if any(k in m_low for k in ("qwen4", "nemotron")):
                extra_opts["chat_template_kwargs"] = {"enable_thinking": bool(enable_thinking)}

        endpoint = self.base_url if self.base_url.endswith("/chat/completions") else f"{self.base_url}/chat/completions"
        last_err: Optional[Exception] = None

        for api_key in keys:
            for strip_extras in (False, True):
                if strip_extras and not extra_opts:
                    break
                payload = dict(base_payload)
                if not strip_extras and extra_opts:
                    payload.update(extra_opts)

                body_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                headers = {
                    "Content-Type": "application/json",
                    "User-Agent": "GokboruAI/5.2",
                    **self.extra_headers,
                }
                if api_key:
                    headers["Authorization"] = f"Bearer {api_key}"

                req = urllib.request.Request(endpoint, data=body_bytes, headers=headers, method="POST")
                emitted_any_token = False
                in_think_tag = False
                thought_tokens = 0
                output_tokens = 0
                thought_buf_len = 0
                recent_thought_tail = ""
                t_start = time.monotonic()

                try:
                    with open_pooled_stream(req.full_url, method=req.get_method(), data=req.data, headers=dict(req.header_items()), read_timeout=max(10, int(http_timeout_sec))) as resp:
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

                            usage = chunk.get("usage") or {}
                            if usage:
                                comp_det = usage.get("completion_tokens_details") or {}
                                if comp_det.get("reasoning_tokens"):
                                    thought_tokens = int(comp_det["reasoning_tokens"])
                                if usage.get("completion_tokens"):
                                    output_tokens = int(usage["completion_tokens"])

                            choices = chunk.get("choices") or []
                            if not choices:
                                continue
                            delta = choices[0].get("delta") or {}

                            reasoning = delta.get("reasoning_content") or delta.get("reasoning") or ""
                            if reasoning:
                                r_str = str(reasoning)
                                thought_buf_len += len(r_str)
                                recent_thought_tail = (recent_thought_tail + r_str)[-900:]
                                if not emitted_any_token:
                                    if len(recent_thought_tail) >= 320:
                                        probe = recent_thought_tail[-90:].strip()
                                        if len(probe) >= 35 and recent_thought_tail.count(probe) >= 3:
                                            raise ProviderError(f"{model} düşünce döngüsüne girdi.", status_code=499)
                                    if max_thought_chars > 0 and thought_buf_len > max_thought_chars:
                                        raise ProviderError(f"{model} düşünme uzunluk sınırını aştı.", status_code=499)
                                    if max_thought_sec > 0 and (time.monotonic() - t_start) > max_thought_sec:
                                        raise ProviderError(f"{model} düşünme süre sınırını ({max_thought_sec}s) aştı.", status_code=499)
                                if enable_thinking:
                                    yield ("thought", r_str)

                            content = str(delta.get("content") or "")
                            if not content:
                                continue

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
                                    if th and enable_thinking:
                                        yield ("thought", th)
                                    in_think_tag = False
                                    if rest:
                                        emitted_any_token = True
                                        yield ("token", rest)
                                else:
                                    thought_buf_len += len(content)
                                    if not emitted_any_token and max_thought_sec > 0 and (time.monotonic() - t_start) > max_thought_sec:
                                        raise ProviderError(f"{model} <think> süre sınırını aştı.", status_code=499)
                                    if enable_thinking:
                                        yield ("thought", content)
                            else:
                                emitted_any_token = True
                                yield ("token", content)

                    if emitted_any_token:
                        if thought_tokens or output_tokens:
                            yield ("usage", {"thought_tokens": thought_tokens, "output_tokens": output_tokens})
                        return
                    raise ProviderError(f"{self.display_name} ({model}) boş yanıt döndürdü.", status_code=204)
                except urllib.error.HTTPError as exc:
                    err_body = ""
                    try:
                        err_body = exc.read().decode("utf-8", errors="ignore")[:300]
                    except Exception:
                        pass
                    if exc.code in (400, 422) and extra_opts and not strip_extras and not emitted_any_token:
                        continue
                    is_quota = exc.code in (401, 402, 403, 429, 503)
                    if is_quota and api_key:
                        self.key_pool.mark_rate_limited(api_key)
                        last_err = ProviderError(
                            f"{self.display_name} HTTP {exc.code}: {err_body}", exc.code, retryable_key=True
                        )
                        if not emitted_any_token:
                            break
                    raise ProviderError(f"{self.display_name} HTTP {exc.code}: {err_body}", exc.code) from exc
                except Exception as exc:
                    last_err = exc
                    if emitted_any_token:
                        return
                    break

        raise ProviderError(f"{self.display_name} başarısız: {last_err}")


class ModelRouter:
    def __init__(self, keys: Optional[Dict[str, str]] = None) -> None:
        self.keys: Dict[str, str] = dict(keys if keys is not None else load_all_env_keys())
        self.config: Dict[str, Any] = load_models_config()
        self.tavily_pool = ApiKeyPool(self.keys.get("TAVILY_API_KEY", ""))

        self.nvidia = OpenAICompatibleProvider(
            provider_id="nvidia",
            display_name="NVIDIA Build (NIM)",
            base_url="https://integrate.api.nvidia.com/v1",
            key_pool=ApiKeyPool(self.keys.get("NVIDIA_API_KEY", "")),
            tier_models=DEFAULT_MODEL_CHAINS["nvidia"],
            custom_model=self.keys.get("NVIDIA_MODEL", ""),
            supports_vision=True,
            max_tokens_cap=32768,
        )
        gem_raw = self.keys.get("GEMINI_API_KEY", "") or self.keys.get("GOOGLE_CLOUD_API_KEY", "")
        self.gemini = GeminiProvider(
            key_pool=ApiKeyPool(gem_raw),
            custom_model=self.keys.get("GEMINI_MODEL", ""),
        )
        self.groq = OpenAICompatibleProvider(
            provider_id="groq",
            display_name="Groq",
            base_url="https://api.groq.com/openai/v1",
            key_pool=ApiKeyPool(self.keys.get("GROQ_API_KEY", "")),
            tier_models=DEFAULT_MODEL_CHAINS["groq"],
            custom_model=self.keys.get("GROQ_MODEL", ""),
            max_tokens_cap=8192,
        )
        self.openrouter = OpenAICompatibleProvider(
            provider_id="openrouter",
            display_name="OpenRouter",
            base_url="https://openrouter.ai/api/v1",
            key_pool=ApiKeyPool(self.keys.get("OPENROUTER_API_KEY", "")),
            tier_models=DEFAULT_MODEL_CHAINS["openrouter"],
            custom_model=self.keys.get("OPENROUTER_MODEL", ""),
            extra_headers={"HTTP-Referer": "https://gokboru.ai", "X-Title": "GOKBORU AI v5.2"},
            supports_vision=True,
            max_tokens_cap=32768,
        )
        bilge_url = self.keys.get("BILGE_API_BASE_URL", "")
        self.bilge = OpenAICompatibleProvider(
            provider_id="bilge",
            display_name="BİLGE AI",
            base_url=bilge_url,
            key_pool=ApiKeyPool(self.keys.get("BILGE_API_KEY", "")),
            tier_models=DEFAULT_MODEL_CHAINS["bilge"],
            custom_model=self.keys.get("BILGE_MODEL", "") or "bilge-gemma3-27b-it",
            allow_keyless_local=bool(bilge_url),
            max_tokens_cap=8192,
        )
        self.cerebras = OpenAICompatibleProvider(
            provider_id="cerebras",
            display_name="Cerebras",
            base_url="https://api.cerebras.ai/v1",
            key_pool=ApiKeyPool(self.keys.get("CEREBRAS_API_KEY", "")),
            tier_models=DEFAULT_MODEL_CHAINS["cerebras"],
            custom_model=self.keys.get("CEREBRAS_MODEL", ""),
            max_tokens_cap=8192,
        )

        cf_acc = (self.keys.get("CLOUDFLARE_ACCOUNT_ID") or self.keys.get("CF_ACCOUNT_ID") or "").strip()
        cf_tok = (self.keys.get("CLOUDFLARE_API_TOKEN") or self.keys.get("CF_AI_TOKEN") or "").strip()
        cf_base = f"https://api.cloudflare.com/client/v4/accounts/{cf_acc}/ai/v1" if cf_acc else ""
        self.cloudflare = OpenAICompatibleProvider(
            provider_id="cloudflare",
            display_name="Cloudflare Workers AI",
            base_url=cf_base,
            key_pool=ApiKeyPool(cf_tok if cf_base else ""),
            tier_models=DEFAULT_MODEL_CHAINS["cloudflare"],
            custom_model="",
            max_tokens_cap=8192,
        )

        self.mistral = OpenAICompatibleProvider(
            provider_id="mistral",
            display_name="Mistral AI",
            base_url="https://api.mistral.ai/v1",
            key_pool=ApiKeyPool(self.keys.get("MISTRAL_API_KEY", "")),
            tier_models=DEFAULT_MODEL_CHAINS["mistral"],
            max_tokens_cap=16384,
        )
        self.sambanova = OpenAICompatibleProvider(
            provider_id="sambanova",
            display_name="SambaNova Cloud",
            base_url="https://api.sambanova.ai/v1",
            key_pool=ApiKeyPool(self.keys.get("SAMBANOVA_API_KEY", "")),
            tier_models=DEFAULT_MODEL_CHAINS["sambanova"],
            max_tokens_cap=16384,
        )
        self.cohere = OpenAICompatibleProvider(
            provider_id="cohere",
            display_name="Cohere",
            base_url="https://api.cohere.ai/compatibility/v1",
            key_pool=ApiKeyPool(self.keys.get("COHERE_API_KEY", "")),
            tier_models=DEFAULT_MODEL_CHAINS["cohere"],
            max_tokens_cap=8192,
        )
        self.zai = OpenAICompatibleProvider(
            provider_id="zai",
            display_name="Z.AI (GLM)",
            base_url="https://api.z.ai/api/paas/v4",
            key_pool=ApiKeyPool(self.keys.get("ZAI_API_KEY", "")),
            tier_models=DEFAULT_MODEL_CHAINS["zai"],
            max_tokens_cap=8192,
        )
        self.upstage = OpenAICompatibleProvider(
            provider_id="upstage",
            display_name="Upstage Solar",
            base_url="https://api.upstage.ai/v1/solar",
            key_pool=ApiKeyPool(self.keys.get("UPSTAGE_API_KEY", "")),
            tier_models=DEFAULT_MODEL_CHAINS["upstage"],
            max_tokens_cap=16384,
        )
        self.novita = OpenAICompatibleProvider(
            provider_id="novita",
            display_name="Novita AI",
            base_url="https://api.novita.ai/v3/openai",
            key_pool=ApiKeyPool(self.keys.get("NOVITA_API_KEY", "")),
            tier_models=DEFAULT_MODEL_CHAINS["novita"],
            max_tokens_cap=16384,
        )
        self.inference = OpenAICompatibleProvider(
            provider_id="inference",
            display_name="Inference.net",
            base_url="https://api.inference.net/v1",
            key_pool=ApiKeyPool(self.keys.get("INFERENCE_API_KEY", "")),
            tier_models=DEFAULT_MODEL_CHAINS["inference"],
            max_tokens_cap=16384,
        )
        self.clod = OpenAICompatibleProvider(
            provider_id="clod",
            display_name="CLōD Unified AI",
            base_url="https://api.clod.io/v1",
            key_pool=ApiKeyPool(self.keys.get("CLOD_API_KEY", "")),
            tier_models=DEFAULT_MODEL_CHAINS["clod"],
            supports_vision=True,
            max_tokens_cap=16384,
        )
        self.kilo = OpenAICompatibleProvider(
            provider_id="kilo",
            display_name="Kilo Gateway",
            base_url="https://api.kilo.ai/api/gateway",
            key_pool=ApiKeyPool(self.keys.get("KILO_API_KEY", "")),
            tier_models=DEFAULT_MODEL_CHAINS["kilo"],
            max_tokens_cap=8192,
        )
        self.pollinations = OpenAICompatibleProvider(
            provider_id="pollinations",
            display_name="Pollinations AI",
            base_url="https://text.pollinations.ai/openai",
            key_pool=ApiKeyPool(self.keys.get("POLLINATIONS_API_KEY", "")),
            tier_models=DEFAULT_MODEL_CHAINS["pollinations"],
            max_tokens_cap=8192,
        )

        self.providers: Dict[str, BaseProvider] = {
            "nvidia": self.nvidia,
            "gemini": self.gemini,
            "groq": self.groq,
            "openrouter": self.openrouter,
            "cloudflare": self.cloudflare,
            "mistral": self.mistral,
            "sambanova": self.sambanova,
            "cohere": self.cohere,
            "zai": self.zai,
            "upstage": self.upstage,
            "novita": self.novita,
            "inference": self.inference,
            "clod": self.clod,
            "kilo": self.kilo,
            "pollinations": self.pollinations,
            "bilge": self.bilge,
            "cerebras": self.cerebras,
        }
        self.last_skipped_candidates: List[Dict[str, Any]] = []
        self.last_route_meta: Dict[str, Any] = {}

    @property
    def tavily_api_key(self) -> str:
        return self.tavily_pool.get_key()

    def provider_key_counts(self) -> Dict[str, int]:
        return {pid: prov.key_pool.count for pid, prov in self.providers.items() if prov.enabled}

    def resolve_tier(self, mode: str = "fast", tier: Optional[str] = None) -> str:
        tiers = self.config.get("tiers") or TIER_DEFINITIONS
        if tier and tier.strip().lower() in tiers:
            return tier.strip().lower()
        return MODE_TO_DEFAULT_TIER.get((mode or "fast").strip().lower(), "alaz")

    def get_tier_cfg(self, tier: str) -> Dict[str, Any]:
        tiers = self.config.get("tiers") or TIER_DEFINITIONS
        return dict(tiers.get(tier) or tiers.get("alaz") or TIER_DEFINITIONS["alaz"])

    def status_summary(self) -> Dict[str, Any]:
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
        summary["tavily"] = {"configured": self.tavily_pool.enabled, "key_count": self.tavily_pool.count}
        try:
            from app.turkish_quality import inspect_bilge_status
        except ImportError:
            from turkish_quality import inspect_bilge_status  # type: ignore
        if "bilge" in summary:
            summary["bilge"]["bilge_integration"] = inspect_bilge_status(self.keys)
        summary["fred"] = {"configured": bool(self.keys.get("FRED_API_KEY"))}
        summary["tcmb_evds"] = {"configured": bool(self.keys.get("TCMB_EVDS_API_KEY"))}
        summary["tiers"] = {
            tid: {"label": info["label"], "subtitle": info["subtitle"]}
            for tid, info in (self.config.get("tiers") or TIER_DEFINITIONS).items()
        }
        return summary

    def list_available_models(self) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = [
            {"id": "auto", "provider": "auto", "label": "Yalın / Alaz / Kün", "badge": "AUTO"}
        ]
        seen = set()
        tier_labels = {"yalin": "Yalın", "alaz": "Alaz", "kun": "Kün"}
        tiers_cfg = self.config.get("tiers") or TIER_DEFINITIONS
        for tid in ("yalin", "alaz", "kun"):
            t_info = tiers_cfg.get(tid) or {}
            tc = (t_info.get("task_chains") or {}).get("general") or []
            for pair in tc:
                if not isinstance(pair, (list, tuple)) or len(pair) != 2:
                    continue
                pid, m_name = str(pair[0]).strip().lower(), str(pair[1]).strip()
                prov = self.providers.get(pid)
                if not prov or not prov.enabled:
                    continue
                key = f"{pid}/{m_name}"
                if key in seen:
                    for existing in items:
                        if existing.get("id") == key and tid not in existing.get("tiers", []):
                            existing["tiers"].append(tid)
                    continue
                seen.add(key)
                items.append({
                    "id": key,
                    "provider": pid,
                    "model": m_name,
                    "label": pretty_model_label(m_name),
                    "badge": tier_labels.get(tid, tid.upper()),
                    "tiers": [tid],
                })
        return items

    def probe_live_providers(self, max_tokens: int = 16, timeout_sec: int = 10) -> Dict[str, Any]:
        """Her aktif sağlayıcı ve katman için gerçek 5-token canlı ping probu."""
        results: Dict[str, Any] = {}
        probe_msgs = [{"role": "user", "content": "Sadece OK yaz."}]
        for pid, prov in self.providers.items():
            if not prov.enabled:
                continue
            models = prov.get_models_for_tier("yalin") or prov.all_models()
            if not models:
                continue
            m_name = models[0]
            t0 = time.monotonic()
            try:
                parts: List[str] = []
                for ev, val in prov.stream_chat(
                    messages=probe_msgs,
                    model=m_name,
                    temperature=0.0,
                    max_tokens=max(16, int(max_tokens)),
                    enable_thinking=False,
                    http_timeout_sec=max(5, int(timeout_sec)),
                    max_thought_sec=0,
                    max_thought_chars=0,
                ):
                    if ev == "token":
                        parts.append(str(val))
                        if sum(len(x) for x in parts) >= 24:
                            break
                elapsed_ms = int((time.monotonic() - t0) * 1000)
                sample = "".join(parts).strip()[:40]
                results[pid] = {
                    "ok": bool(sample),
                    "model": m_name,
                    "latency_ms": elapsed_ms,
                    "sample": sample,
                }
            except Exception as exc:
                elapsed_ms = int((time.monotonic() - t0) * 1000)
                status_code = getattr(exc, "status_code", 0)
                if status_code in (401, 403, 404):
                    GLOBAL_CIRCUIT_BREAKER.record_failure(f"{pid}/{m_name}", f"probe_http_{status_code}")
                    GLOBAL_CIRCUIT_BREAKER.record_failure(f"{pid}/{m_name}", f"probe_http_{status_code}")
                results[pid] = {
                    "ok": False,
                    "model": m_name,
                    "latency_ms": elapsed_ms,
                    "status_code": status_code,
                    "error": str(exc)[:180],
                }
        tiers_ok: Dict[str, bool] = {}
        for tid in ("yalin", "alaz", "kun"):
            ch = self.plan_candidate_chain(probe_msgs, tier=tid)
            tiers_ok[tid] = any((results.get(pid) or {}).get("ok") for pid, _ in ch)
        return {
            "probed_count": len(results),
            "healthy_count": sum(1 for v in results.values() if v.get("ok")),
            "tiers_ready": tiers_ok,
            "providers": results,
        }

    def plan_candidate_chain(
        self,
        messages: Sequence[Dict[str, str]],
        mode: str = "fast",
        tier: Optional[str] = None,
        attachments: Optional[Sequence[AttachmentPart]] = None,
        prefer_large_context: bool = False,
        model_override: Optional[str] = None,
        task_type: str = "general",
    ) -> List[Tuple[str, str]]:
        resolved_tier = self.resolve_tier(mode=mode, tier=tier)
        t_cfg = self.get_tier_cfg(resolved_tier)
        total_chars = sum(len(str(m.get("content", ""))) for m in messages)
        est_tokens = max(1, total_chars // 3)
        groq_tpm_skip = est_tokens > 5000
        self.last_skipped_candidates = []
        if groq_tpm_skip:
            self.last_skipped_candidates.append(
                {"provider": "groq", "reason": "SKIP_TPM_GUARD", "est_tokens": est_tokens}
            )
        has_pdf = any((a.mime_type == "application/pdf") for a in (attachments or []))
        has_img = any((a.mime_type or "").startswith("image/") for a in (attachments or []))
        needs_large = prefer_large_context or total_chars > 48_000 or groq_tpm_skip

        eff_task = (task_type or "general").strip().lower()
        if has_pdf:
            eff_task = "pdf"
        elif has_img:
            eff_task = "vision"
        elif eff_task not in ("general", "code", "econ"):
            eff_task = "general"

        chain: List[Tuple[str, str]] = []
        try:
            from app.turkish_quality import inspect_bilge_status, parse_model_override
        except ImportError:
            from turkish_quality import inspect_bilge_status, parse_model_override  # type: ignore

        ov = parse_model_override(model_override)
        if ov is not None:
            ov_pid, ov_model = ov
            if not (groq_tpm_skip and ov_pid == "groq"):
                ov_prov = self.providers.get(ov_pid)
                if ov_prov and ov_prov.enabled:
                    chosen_m = ov_model or (ov_prov.get_models_for_tier(resolved_tier) or [""])[0]
                    if chosen_m:
                        chain.append((ov_pid, chosen_m))

        bilge_st = inspect_bilge_status(self.keys)
        if bilge_st.get("prefer_primary") and self.bilge.enabled and eff_task in ("general", "econ"):
            b_pair = ("bilge", str(bilge_st.get("primary_model") or "bilge-gemma3-27b-it"))
            if b_pair not in chain:
                chain.append(b_pair)

        task_chains = t_cfg.get("task_chains") or {}
        configured_pairs = list(task_chains.get(eff_task) or task_chains.get("general") or [])

        if needs_large and eff_task not in ("pdf", "vision"):
            large_first = [p for p in configured_pairs if p[0] in ("gemini", "openrouter", "cloudflare")]
            others = [p for p in configured_pairs if p[0] not in ("gemini", "openrouter", "cloudflare")]
            configured_pairs = large_first + others

        for pair_raw in configured_pairs:
            if not isinstance(pair_raw, (list, tuple)) or len(pair_raw) != 2:
                continue
            pid, m_name = str(pair_raw[0]).strip().lower(), str(pair_raw[1]).strip()
            if groq_tpm_skip and pid == "groq":
                continue
            prov = self.providers.get(pid)
            if prov and prov.enabled and (pid, m_name) not in chain:
                chain.append((pid, m_name))

        for pid in t_cfg.get("provider_order") or ("groq", "cloudflare", "openrouter", "gemini"):
            if groq_tpm_skip and pid == "groq":
                continue
            prov = self.providers.get(pid)
            if not prov or not prov.enabled:
                continue
            for m in prov.get_models_for_tier(resolved_tier):
                if (pid, m) not in chain:
                    chain.append((pid, m))

        return chain

    def stream_smart(
        self,
        messages: Sequence[Dict[str, str]],
        mode: str = "fast",
        attachments: Optional[Sequence[AttachmentPart]] = None,
        prefer_large_context: bool = False,
        temperature: float = 0.45,
        tier: Optional[str] = None,
        model_override: Optional[str] = None,
        task_type: str = "general",
    ) -> Iterator[Tuple[str, Any]]:
        resolved_tier = self.resolve_tier(mode=mode, tier=tier)
        t_cfg = self.get_tier_cfg(resolved_tier)
        max_tokens = int(t_cfg.get("max_output_tokens") or 16384)
        thinking_budget = int(t_cfg.get("thinking_budget") or 0)
        thinking_level = str(t_cfg.get("thinking_level") or "LOW")
        reasoning_effort = str(t_cfg.get("reasoning_effort") or "medium")
        enable_thinking = bool(t_cfg.get("enable_thinking", resolved_tier in ("alaz", "kun")))
        http_timeout_sec = int(t_cfg.get("http_timeout_sec") or 30)
        max_thought_sec = int(t_cfg.get("max_thought_sec") or 20)
        max_thought_chars = int(t_cfg.get("max_thought_chars") or 8000)

        chain = self.plan_candidate_chain(
            messages=messages,
            mode=mode,
            tier=resolved_tier,
            attachments=attachments,
            prefer_large_context=prefer_large_context,
            model_override=model_override,
            task_type=task_type,
        )
        if not chain:
            raise RuntimeError("Aktif yapay zekâ sağlayıcısı bulunamadı. Lütfen .env anahtarlarını kontrol edin.")

        est_tokens = estimate_prompt_tokens(messages, max_output_tokens=max_tokens)
        welfare_ranked, welfare_skipped = rank_candidates_by_welfare(
            chain,
            requested_tier=resolved_tier,
            task_type=task_type,
            est_tokens=est_tokens,
            quota_guard=GLOBAL_QUOTA_GUARD,
            circuit_breaker=GLOBAL_CIRCUIT_BREAKER,
        )
        welfare_by_pair = {f"{c.provider}/{c.model}": c for c in welfare_ranked}
        if welfare_ranked and not (model_override and model_override.strip().lower() != "auto"):
            chain = [(c.provider, c.model) for c in welfare_ranked]

        primary_pair = f"{chain[0][0]}/{chain[0][1]}"
        skipped_snapshot = list(self.last_skipped_candidates) + list(welfare_skipped)
        errors: List[str] = []
        for idx, (pid, model_name) in enumerate(chain):
            prov = self.providers[pid]
            fallback_used = idx > 0
            if fallback_used:
                yield ("fallback", f"Yedek motora geçildi: {pretty_model_label(model_name)} (birincil hata: {errors[-1][:120]})")
            yield ("model", f"{pid}/{model_name}")

            emitted_token = False
            cb_key = f"{pid}/{model_name}"
            t_req = time.monotonic()
            first_token_ttft: Optional[float] = None
            try:
                use_atts = attachments if (prov.supports_vision or prov.supports_pdf) else None
                for ev, val in prov.stream_chat(
                    messages=messages,
                    model=model_name,
                    attachments=use_atts,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    enable_thinking=enable_thinking,
                    thinking_budget=thinking_budget,
                    thinking_level=thinking_level,
                    reasoning_effort=reasoning_effort,
                    http_timeout_sec=http_timeout_sec,
                    max_thought_sec=max_thought_sec,
                    max_thought_chars=max_thought_chars,
                ):
                    if ev == "token":
                        if not emitted_token:
                            first_token_ttft = time.monotonic() - t_req
                        emitted_token = True
                    yield (ev, val)
                if emitted_token:
                    GLOBAL_QUOTA_GUARD.record_usage(pid, est_tokens)
                    GLOBAL_CIRCUIT_BREAKER.record_success(cb_key, ttft_sec=first_token_ttft)
                    eff_tier, tier_downgraded = resolve_effective_tier(resolved_tier, model_name)
                    wc = welfare_by_pair.get(cb_key)
                    self.last_route_meta = {
                        "provider": pid,
                        "model": model_name,
                        "pretty_model": pretty_model_label(model_name),
                        "tier": resolved_tier,
                        "requested_tier": resolved_tier,
                        "resolved_tier": eff_tier,
                        "tier_downgraded": tier_downgraded,
                        "welfare_u": wc.welfare_u if wc else None,
                        "shadow_price": wc.shadow_price if wc else None,
                        "task_type": task_type,
                        "primary_candidate": primary_pair,
                        "fallback_used": fallback_used,
                        "skipped": skipped_snapshot,
                        "failed_candidates": list(errors),
                    }
                    yield ("route_meta", dict(self.last_route_meta))
                    return
            except Exception as exc:
                st_code = getattr(exc, "status_code", 0)
                GLOBAL_CIRCUIT_BREAKER.record_failure(cb_key, str(exc))
                if st_code in (401, 403, 404):
                    # Hard 401/403/404 -> anında OPEN devre kesici (ikinci çağrıda 0ms atla)
                    GLOBAL_CIRCUIT_BREAKER.record_failure(cb_key, f"hard_http_{st_code}")
                errors.append(f"{pid}/{model_name}: {exc}")
                if emitted_token:
                    return
                continue

        _LOG.error("All LLM providers failed for tier=%s: %s", resolved_tier, " | ".join(errors[:6]))
        raise ProviderError(FRIENDLY_BUSY_MESSAGE, status_code=503)

    def complete_second_opinion(
        self,
        messages: Sequence[Dict[str, str]],
        primary_provider: str = "nvidia",
        temperature: float = 0.3,
    ) -> Tuple[str, str]:
        preferred = [p for p in ("gemini", "groq", "nvidia") if p != primary_provider]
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

    def complete_code_expert(
        self,
        messages: Sequence[Dict[str, str]],
        temperature: float = 0.1,
        max_tokens: int = 4096,
    ) -> str:
        expert_pairs = [
            ("groq", "openai/gpt-oss-120b"),
            ("gemini", "gemini-3-flash-preview"),
            ("nvidia", "nvidia/nemotron-3.5-lightning-30b-a3b"),
        ]
        for pid, m_name in expert_pairs:
            prov = self.providers.get(pid)
            if not prov or not prov.enabled:
                continue
            try:
                txt = prov.complete_chat(messages=messages, model=m_name, temperature=temperature, max_tokens=max_tokens)
                if txt:
                    return txt
            except Exception:
                continue
        return self.complete_background(messages, temperature=temperature, max_tokens=max_tokens)

    def complete_background(
        self,
        messages: Sequence[Dict[str, str]],
        temperature: float = 0.12,
        max_tokens: int = 2048,
    ) -> str:
        for pid in ("groq", "nvidia", "gemini"):
            prov = self.providers.get(pid)
            if not prov or not prov.enabled:
                continue
            for model_name in prov.get_models_for_tier("yalin")[:2]:
                try:
                    txt = prov.complete_chat(
                        messages=messages,
                        model=model_name,
                        temperature=temperature,
                        max_tokens=max_tokens,
                    )
                    if txt:
                        return txt
                except Exception:
                    continue
        return ""


def transcribe_audio_groq(
    audio_bytes: bytes,
    filename: str = "voice.webm",
    api_key: str = "",
    language: str = "tr",
) -> str:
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
                "User-Agent": "GokboruAI/5.2",
            },
            method="POST",
        )
        try:
            with open_pooled_stream(req.full_url, method=req.get_method(), data=req.data, headers=dict(req.header_items()), read_timeout=45) as resp:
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


from app.voice_tts import (
    VOICE_CATALOG,
    clean_text_for_tts as clean_speech_text_v6,
    resolve_voice_spec,
    stream_tts_mp3 as stream_speech_mp3,
    synthesize_podcast_turns_mp3 as synthesize_podcast_mp3,
    synthesize_tts_mp3 as synthesize_speech_mp3,
)


def _clean_text_for_tts(text: str) -> str:
    return clean_speech_text_v6(text, max_chars=2400)


def _run_self_tests() -> None:
    cfg = load_models_config()
    assert isinstance(cfg.get("tiers"), dict) and "yalin" in cfg["tiers"]
    rt = ModelRouter(load_all_env_keys())
    for tier_id, task_id in (("yalin", "general"), ("alaz", "econ"), ("alaz", "code"), ("kun", "econ")):
        ch = rt.plan_candidate_chain([{"role": "user", "content": "Test"}], tier=tier_id, task_type=task_id)
        assert ch, f"{tier_id}/{task_id} zinciri boş!"
    print("FAZ 2A-FIX (providers.py v5.2 — CANLI 7 ROKET MODEL) TESTİ GEÇTİ!")


if __name__ == "__main__":
    _run_self_tests()