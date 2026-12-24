"""Gökbörü model providers and tier-isolated runtime routing.

The approved model and task pools are defined only in config/models.json.
Configured model identifiers are candidates, not live availability evidence.
"""

from __future__ import annotations

import base64
from email.utils import parsedate_to_datetime
import math
import hashlib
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
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional, Sequence, Tuple


@dataclass
class AttachmentPart:
    """Çoklu ortam (görsel / PDF) eki temsilcisi."""
    mime_type: str
    data_bytes: bytes
    filename: str = ""


_CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "models.json"

_TIER_IDS = ("yalin", "alaz", "kun")
_TASK_IDS = ("general", "code", "econ", "vision", "pdf")
_PROVIDER_IDS = ("nvidia", "gemini", "groq", "openrouter", "bilge", "cerebras", "cloudflare")


def _model_identity(model: str) -> str:
    """Compare known provider namespaces, free variants and quantization aliases."""
    identity = model.casefold().rsplit("/", 1)[-1].removesuffix(":free")
    identity = identity.removesuffix("-fp8-fast").removesuffix("-instruct")
    if (
        not re.fullmatch(r"[a-z0-9][a-z0-9._-]*", identity)
        or identity in {"free", "auto", "default", "latest"}
        or identity.endswith("-latest")
    ):
        raise ValueError("Sabit model kimliği gerekli; dinamik model seçici kullanılamaz.")
    return identity


def _model_pairs(value: Any) -> List[Tuple[str, str]]:
    if not isinstance(value, list):
        raise ValueError("Model listesi geçersiz.")
    pairs: List[Tuple[str, str]] = []
    for pair in value:
        if (
            not isinstance(pair, list) or len(pair) != 2
            or not all(isinstance(v, str) and v and v == v.strip() for v in pair)
            or pair[0] not in _PROVIDER_IDS
            or not re.fullmatch(r"[a-zA-Z0-9@._/-]+(?::free)?", pair[1])
        ):
            raise ValueError("Sağlayıcı/model çifti geçersiz.")
        _model_identity(pair[1])
        parsed = (pair[0], pair[1])
        if parsed in pairs:
            raise ValueError("Model listesinde tekrar var.")
        pairs.append(parsed)
    return pairs


def _validate_models_config(data: Any) -> None:
    tiers = data.get("tiers") if isinstance(data, dict) else None
    if not isinstance(tiers, dict) or set(tiers) != set(_TIER_IDS):
        raise ValueError("Üç katman için açık model havuzu gerekli.")
    owners: Dict[str, str] = {}
    for tier in _TIER_IDS:
        info = tiers[tier]
        if not isinstance(info, dict) or info.get("id") != tier:
            raise ValueError("Katman kimliği geçersiz.")
        pool = set(_model_pairs(info.get("model_pool")))
        if not pool:
            raise ValueError("Katman model havuzu boş.")
        for _, model in pool:
            identity = _model_identity(model)
            if identity in owners and owners[identity] != tier:
                raise ValueError("Aynı model birden fazla katmanda tanımlanamaz.")
            owners[identity] = tier
        tasks = info.get("task_chains")
        if not isinstance(tasks, dict) or set(tasks) != set(_TASK_IDS):
            raise ValueError("Her görev için açık model zinciri gerekli.")
        for task in _TASK_IDS:
            chain = _model_pairs(tasks[task])
            if not set(chain) <= pool:
                raise ValueError("Görev zinciri katman model havuzunun dışına çıkamaz.")
            if task in ("general", "code", "econ") and not chain:
                raise ValueError("Temel görev model zinciri boş.")


def load_models_config() -> Dict[str, Any]:
    try:
        data = json.loads(_CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError("Model yapılandırması okunamadı; eski havuza geçiş yok.") from exc
    _validate_models_config(data)
    return data


def _provider_model_chains(config: Dict[str, Any]) -> Dict[str, Dict[str, List[str]]]:
    return {
        pid: {
            tier: [model for provider, model in config["tiers"][tier]["model_pool"] if provider == pid]
            for tier in _TIER_IDS
        }
        for pid in _PROVIDER_IDS
    }


_MODELS_CFG = load_models_config()
PRETTY_MODEL_NAMES: Dict[str, str] = dict(_MODELS_CFG.get("pretty_names") or {})
TIER_DEFINITIONS: Dict[str, Dict[str, Any]] = dict(_MODELS_CFG["tiers"])

MODE_TO_DEFAULT_TIER: Dict[str, str] = {
    "fast": "alaz",
    "deep": "kun",
    "council": "kun",
    "devil": "alaz",
}

DEFAULT_MODEL_CHAINS = _provider_model_chains(_MODELS_CFG)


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
        "FRED_API_KEY",
        "GOOGLE_CLOUD_API_KEY",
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
        self._invalid_keys: set[str] = set()
        self._provider_cooldown_until = 0.0
        self._default_cooldown = max(5, int(default_cooldown_sec))

    @property
    def enabled(self) -> bool:
        return len(self._keys) > 0

    @property
    def count(self) -> int:
        return len(self._keys)

    def _healthy(self, key: str, now: float) -> bool:
        return (
            key not in self._invalid_keys
            and now >= self._provider_cooldown_until
            and self._cooldown_until.get(key, 0.0) <= now
        )

    @property
    def rate_limited(self) -> bool:
        with self._lock:
            return time.monotonic() < self._provider_cooldown_until

    def get_key(self) -> str:
        keys = self.iter_keys()
        return keys[0] if keys else ""

    def iter_keys(self) -> List[str]:
        with self._lock:
            now = time.monotonic()
            n = len(self._keys)
            healthy = [
                self._keys[(self._cursor + offset) % n]
                for offset in range(n)
                if self._healthy(self._keys[(self._cursor + offset) % n], now)
            ]
            if healthy:
                self._cursor = (self._keys.index(healthy[0]) + 1) % n
            return healthy

    def mark_auth_failed(self, key: str) -> None:
        # A 401 rejects this credential, not the provider's rate allowance.
        if key:
            with self._lock:
                self._invalid_keys.add(key)

    def mark_rate_limited(self, key: str, cooldown_sec: Optional[int] = None) -> None:
        if not key:
            return
        with self._lock:
            sec = self._default_cooldown if cooldown_sec is None else max(1, int(cooldown_sec))
            self._cooldown_until[key] = max(self._cooldown_until.get(key, 0.0), time.monotonic() + sec)

    def mark_provider_rate_limited(self, cooldown_sec: Optional[int] = None) -> None:
        # A 429 may be account-wide. Do not evade it by rotating credentials.
        with self._lock:
            sec = self._default_cooldown if cooldown_sec is None else max(1, int(cooldown_sec))
            self._provider_cooldown_until = max(self._provider_cooldown_until, time.monotonic() + sec)

    def unavailable_status(self) -> int:
        with self._lock:
            now = time.monotonic()
            if now < self._provider_cooldown_until or any(
                key not in self._invalid_keys and self._cooldown_until.get(key, 0.0) > now
                for key in self._keys
            ):
                return 429
            return 401

    def healthy_count(self) -> int:
        with self._lock:
            now = time.monotonic()
            return sum(1 for k in self._keys if self._healthy(k, now))


_ERROR_INFO: Dict[int, Tuple[str, str]] = {
    0: ("transport", "Bağlantı veya aktarım hatası"),
    204: ("empty_response", "Boş model yanıtı"),
    400: ("invalid_request", "Geçersiz istek"),
    401: ("authentication", "Kimlik doğrulama başarısız"),
    402: ("billing", "Ödeme veya hesap limiti"),
    403: ("permission", "Erişim veya yetki reddedildi"),
    422: ("invalid_request", "Geçersiz istek parametresi"),
    429: ("rate_limit", "Hız veya kota sınırı"),
    499: ("reasoning_limit", "Muhakeme sınırı"),
    503: ("unavailable", "Geçici hizmet sorunu"),
}


def _error_category(status: int) -> str:
    return _ERROR_INFO.get(status, ("http_error", "HTTP hatası"))[0]


def _safe_error_message(status: int) -> str:
    label = _ERROR_INFO.get(status, ("http_error", "HTTP hatası"))[1]
    return f"HTTP {status}: {label}" if status >= 400 else label


class ProviderError(RuntimeError):
    def __init__(self, message: str, status_code: int = 0, retryable_key: bool = False) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.category = _error_category(status_code)
        self.retryable_key = retryable_key

    @classmethod
    def safe(cls, status: int, *, retryable_key: bool = False) -> "ProviderError":
        return cls(_safe_error_message(status), status, retryable_key)


@dataclass(frozen=True)
class FallbackTransition:
    """Internal same-tier transition; contains no raw provider error text."""

    tier: str
    from_model: str
    to_model: str
    status_code: int

    @property
    def category(self) -> str:
        return _error_category(self.status_code)


class ProviderRoutingError(RuntimeError):
    def __init__(self, errors: Sequence[str], failures: Sequence[Dict[str, Any]]) -> None:
        super().__init__("Yapay zekâ motoru isteği başarısız oldu: " + " | ".join(errors[:4]))
        self.failures = [dict(item) for item in failures]


def _retry_after_seconds(exc: urllib.error.HTTPError) -> Optional[int]:
    value = (exc.headers.get("Retry-After") or "").strip() if exc.headers else ""
    if not value:
        return None
    try:
        if value.isdecimal():
            return max(1, int(value))
        date = parsedate_to_datetime(value)
        if date.tzinfo is not None:
            return max(1, math.ceil(date.timestamp() - time.time()))
    except (ValueError, TypeError, OverflowError):
        pass
    return None


def _handle_http_error(pool: ApiKeyPool, key: str, exc: urllib.error.HTTPError) -> ProviderError:
    status = exc.code
    if status == 401:
        pool.mark_auth_failed(key)
    elif status == 429:
        pool.mark_provider_rate_limited(_retry_after_seconds(exc))
    # Permission, billing and service availability failures are not key quota failures.
    return ProviderError.safe(status, retryable_key=(status == 401 and bool(key)))


def _safe_provider_error(exc: Exception) -> ProviderError:
    # Never propagate remote bodies, arbitrary exception messages, or credential URLs.
    if isinstance(exc, ProviderError):
        return ProviderError.safe(exc.status_code, retryable_key=exc.retryable_key)
    if isinstance(exc, urllib.error.HTTPError):
        return ProviderError.safe(exc.code)
    return ProviderError.safe(0)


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
        base = list(self.tier_models.get(tier, []))
        if self.custom_model in base:
            base = [self.custom_model] + [m for m in base if m != self.custom_model]
        return list(dict.fromkeys(base))

    def all_models(self) -> List[str]:
        models: List[str] = []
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
        request_opener: Optional[Callable[..., Any]] = None,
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

    def __init__(self, key_pool: ApiKeyPool, custom_model: str = "", tier_models: Optional[Dict[str, List[str]]] = None) -> None:
        super().__init__(
            provider_id="gemini",
            display_name="Google Gemini",
            key_pool=key_pool,
            tier_models=tier_models if tier_models is not None else DEFAULT_MODEL_CHAINS["gemini"],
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
            "maxOutputTokens": max(1, min(65536, int(max_tokens))),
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
        request_opener: Optional[Callable[..., Any]] = None,
    ) -> Iterator[Tuple[str, Any]]:
        keys = self.key_pool.iter_keys()
        if not keys:
            raise ProviderError.safe(self.key_pool.unavailable_status())

        last_err: Optional[Exception] = None
        for api_key in keys:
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
                url = (
                    f"{self.BASE_URL}/{urllib.parse.quote(model)}:streamGenerateContent"
                    "?alt=sse"
                )
                req = urllib.request.Request(
                    url,
                    data=body_bytes,
                    headers={"Content-Type": "application/json", "User-Agent": "GokboruAI/5.2",
                             "x-goog-api-key": api_key},
                    method="POST",
                )
                emitted_any_token = False
                completed = False
                thought_tokens = 0
                output_tokens = 0
                thought_chars = 0
                t_start = time.monotonic()

                try:
                    with (request_opener or urllib.request.urlopen)(req, timeout=max(12, int(http_timeout_sec))) as resp:
                        for raw_line in resp:
                            line = raw_line.decode("utf-8").strip()
                            if not line.startswith("data:"):
                                continue
                            data_str = line[5:].strip()
                            if not data_str:
                                continue
                            if data_str == "[DONE]":
                                break
                            chunk = json.loads(data_str)
                            if not isinstance(chunk, dict) or "error" in chunk:
                                raise ProviderError.safe(0)
                            usage = chunk.get("usageMetadata") or {}
                            if usage.get("thoughtsTokenCount"):
                                thought_tokens = int(usage["thoughtsTokenCount"])
                            if usage.get("candidatesTokenCount"):
                                output_tokens = int(usage["candidatesTokenCount"])
                            candidates = chunk.get("candidates") or []
                            if not candidates:
                                continue
                            if completed:
                                raise ProviderError.safe(0)
                            candidate = candidates[0]
                            finish = candidate.get("finishReason")
                            if finish not in (None, "", "FINISH_REASON_UNSPECIFIED", "STOP"):
                                raise ProviderError.safe(0)
                            completed = finish == "STOP"
                            parts = (candidate.get("content") or {}).get("parts") or []
                            for part in parts:
                                txt = str(part.get("text") or "")
                                if not txt:
                                    continue
                                if part.get("thought"):
                                    thought_chars += len(txt)
                                    if not emitted_any_token and max_thought_chars > 0 and thought_chars > max_thought_chars:
                                        raise ProviderError.safe(499)
                                    if not emitted_any_token and max_thought_sec > 0 and (time.monotonic() - t_start) > max_thought_sec:
                                        raise ProviderError(f"Gemini ({model}) düşünme sınırını aştı.", status_code=499)
                                    if enable_thinking:
                                        yield ("thought", txt)
                                else:
                                    emitted_any_token = True
                                    yield ("token", txt)
                    # A graceful socket EOF is not proof of a completed answer.
                    if not completed:
                        raise ProviderError.safe(0)
                    if emitted_any_token:
                        if thought_tokens or output_tokens:
                            yield ("usage", {"thought_tokens": thought_tokens, "output_tokens": output_tokens})
                        return
                    raise ProviderError(f"Gemini ({model}) boş yanıt döndürdü.", status_code=204)
                except urllib.error.HTTPError as exc:
                    # Only inspect the body for the existing thinking compatibility retry.
                    if exc.code == 400 and t_mode != "none" and not emitted_any_token:
                        try:
                            if "thinking" in exc.read(4096).decode("utf-8", errors="ignore").lower():
                                continue
                        except Exception:
                            pass
                    last_err = _handle_http_error(self.key_pool, api_key, exc)
                    if last_err.retryable_key and not emitted_any_token:
                        break
                    raise last_err from None
                except Exception as exc:
                    # A transport/stream failure does not establish a rejected
                    # credential. Reusing another key could bill the same request twice.
                    raise _safe_provider_error(exc) from None

        raise last_err if last_err is not None else ProviderError.safe(0)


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
        request_opener: Optional[Callable[..., Any]] = None,
    ) -> Iterator[Tuple[str, Any]]:
        if not self.enabled:
            raise ProviderError.safe(401)

        if self.key_pool.rate_limited:
            raise ProviderError.safe(429)
        keys = self.key_pool.iter_keys() if self.key_pool.enabled else [""]
        if not keys:
            raise ProviderError.safe(self.key_pool.unavailable_status())
        clean_msgs = self._prepare_messages(messages, attachments)
        effective_max_tokens = max(1, min(self.max_tokens_cap, int(max_tokens)))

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
                completed = False
                in_think_tag = False
                thought_tokens = 0
                output_tokens = 0
                thought_buf_len = 0
                recent_thought_tail = ""
                t_start = time.monotonic()

                try:
                    with (request_opener or urllib.request.urlopen)(req, timeout=max(10, int(http_timeout_sec))) as resp:
                        for raw_line in resp:
                            line = raw_line.decode("utf-8").strip()
                            if not line.startswith("data:"):
                                continue
                            data_str = line[5:].strip()
                            if not data_str:
                                continue
                            if data_str == "[DONE]":
                                # Compatible servers may use the explicit SSE end marker.
                                completed = True
                                break
                            chunk = json.loads(data_str)
                            if not isinstance(chunk, dict) or "error" in chunk:
                                raise ProviderError.safe(0)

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
                            choice = choices[0]
                            if not isinstance(choice, dict) or choice.get("error") is not None:
                                raise ProviderError.safe(0)
                            if completed:
                                # OpenRouter can attach final accounting to a
                                # redundant, content-free choice after stop.
                                # Do not accept another semantic delta, tool,
                                # non-stop finish, different choice or error.
                                delta_after = choice.get("delta")
                                if (self.provider_id == "openrouter"
                                        and isinstance(usage, dict) and bool(usage)
                                        and len(choices) == 1
                                        and type(choice.get("index", 0)) is int
                                        and choice.get("index", 0) == 0
                                        and choice.get("finish_reason") in (None, "", "stop")
                                        and set(choice) <= {"index", "delta", "finish_reason",
                                                           "native_finish_reason", "logprobs", "error"}
                                        and choice.get("native_finish_reason") in (None, "", "stop")
                                        and choice.get("logprobs") is None
                                        and isinstance(delta_after, dict)
                                        and set(delta_after) <= {"role", "content", "reasoning",
                                                                 "reasoning_content", "reasoning_details",
                                                                 "tool_calls", "function_call", "refusal"}
                                        and delta_after.get("role") in (None, "", "assistant")
                                        and all(value in (None, "", [], {}) for key, value in delta_after.items()
                                                if key != "role")):
                                    continue
                                raise ProviderError.safe(0)
                            finish = choice.get("finish_reason")
                            if finish not in (None, "", "stop"):
                                raise ProviderError.safe(0)
                            completed = finish == "stop"
                            delta = choice.get("delta") or {}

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
                                    thought_buf_len += len(th)
                                    if not emitted_any_token and max_thought_chars > 0 and thought_buf_len > max_thought_chars:
                                        raise ProviderError.safe(499)
                                    if not emitted_any_token and max_thought_sec > 0 and (time.monotonic() - t_start) > max_thought_sec:
                                        raise ProviderError.safe(499)
                                    if th and enable_thinking:
                                        yield ("thought", th)
                                    in_think_tag = False
                                    if rest:
                                        emitted_any_token = True
                                        yield ("token", rest)
                                else:
                                    thought_buf_len += len(content)
                                    if not emitted_any_token and max_thought_chars > 0 and thought_buf_len > max_thought_chars:
                                        raise ProviderError.safe(499)
                                    if not emitted_any_token and max_thought_sec > 0 and (time.monotonic() - t_start) > max_thought_sec:
                                        raise ProviderError(f"{model} <think> süre sınırını aştı.", status_code=499)
                                    if enable_thinking:
                                        yield ("thought", content)
                            else:
                                emitted_any_token = True
                                yield ("token", content)

                    # A graceful socket EOF is not proof of a completed answer.
                    if not completed or in_think_tag:
                        raise ProviderError.safe(0)
                    if emitted_any_token:
                        if thought_tokens or output_tokens:
                            yield ("usage", {"thought_tokens": thought_tokens, "output_tokens": output_tokens})
                        return
                    raise ProviderError(f"{self.display_name} ({model}) boş yanıt döndürdü.", status_code=204)
                except urllib.error.HTTPError as exc:
                    if exc.code in (400, 422) and extra_opts and not strip_extras and not emitted_any_token:
                        continue
                    last_err = _handle_http_error(self.key_pool, api_key, exc)
                    if last_err.retryable_key and not emitted_any_token:
                        break
                    raise last_err from None
                except Exception as exc:
                    # Only an explicit pre-output HTTP 401 may rotate credentials.
                    raise _safe_provider_error(exc) from None

        raise last_err if last_err is not None else ProviderError.safe(0)


class ModelRouter:
    def __init__(self, keys: Optional[Dict[str, str]] = None) -> None:
        self.keys: Dict[str, str] = dict(keys if keys is not None else load_all_env_keys())
        self.config: Dict[str, Any] = load_models_config()
        model_chains = _provider_model_chains(self.config)
        self.tavily_pool = ApiKeyPool(self.keys.get("TAVILY_API_KEY", ""))

        self.nvidia = OpenAICompatibleProvider(
            provider_id="nvidia",
            display_name="NVIDIA Build (NIM)",
            base_url="https://integrate.api.nvidia.com/v1",
            key_pool=ApiKeyPool(self.keys.get("NVIDIA_API_KEY", "")),
            tier_models=model_chains["nvidia"],
            custom_model=self.keys.get("NVIDIA_MODEL", ""),
            supports_vision=True,
            max_tokens_cap=32768,
        )
        self.gemini = GeminiProvider(
            key_pool=ApiKeyPool(self.keys.get("GEMINI_API_KEY", "")),
            custom_model=self.keys.get("GEMINI_MODEL", ""),
            tier_models=model_chains["gemini"],
        )
        self.groq = OpenAICompatibleProvider(
            provider_id="groq",
            display_name="Groq",
            base_url="https://api.groq.com/openai/v1",
            key_pool=ApiKeyPool(self.keys.get("GROQ_API_KEY", "")),
            tier_models=model_chains["groq"],
            custom_model=self.keys.get("GROQ_MODEL", ""),
            max_tokens_cap=8192,
        )
        self.openrouter = OpenAICompatibleProvider(
            provider_id="openrouter",
            display_name="OpenRouter",
            base_url="https://openrouter.ai/api/v1",
            key_pool=ApiKeyPool(self.keys.get("OPENROUTER_API_KEY", "")),
            tier_models=model_chains["openrouter"],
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
            tier_models=model_chains["bilge"],
            custom_model=self.keys.get("BILGE_MODEL", "") or "bilge-gemma3-27b-it",
            allow_keyless_local=bool(bilge_url),
            max_tokens_cap=8192,
        )
        self.cerebras = OpenAICompatibleProvider(
            provider_id="cerebras",
            display_name="Cerebras",
            base_url="https://api.cerebras.ai/v1",
            key_pool=ApiKeyPool(self.keys.get("CEREBRAS_API_KEY", "")),
            tier_models=model_chains["cerebras"],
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
            tier_models=model_chains["cloudflare"],
            custom_model="",
            max_tokens_cap=8192,
        )

        self.providers: Dict[str, BaseProvider] = {
            "nvidia": self.nvidia,
            "gemini": self.gemini,
            "groq": self.groq,
            "openrouter": self.openrouter,
            "cloudflare": self.cloudflare,
            "bilge": self.bilge,
            "cerebras": self.cerebras,
        }
        self.last_skipped_candidates: List[Dict[str, Any]] = []
        self.last_route_meta: Dict[str, Any] = {}

    @property
    def tavily_api_key(self) -> str:
        return self.tavily_pool.get_key()

    def resolve_tier(self, mode: str = "fast", tier: Optional[str] = None) -> str:
        if tier is not None:
            selected = tier.strip().lower()
            if selected not in self.config["tiers"]:
                raise ValueError("Geçersiz katman seçimi.")
            return selected
        return MODE_TO_DEFAULT_TIER.get((mode or "fast").strip().lower(), "alaz")

    def get_tier_cfg(self, tier: str) -> Dict[str, Any]:
        if tier not in self.config["tiers"]:
            raise ValueError("Geçersiz katman seçimi.")
        return dict(self.config["tiers"][tier])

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
        return [{"id": "auto", "provider": "auto", "label": "Yalın / Alaz / Kün", "badge": "AUTO"}]

    def validate_model_override(self, tier: str, model_override: Optional[str]) -> Optional[Tuple[str, Optional[str]]]:
        """Validate configuration only; task and live availability checks remain separate."""
        raw = str(model_override or "").strip()
        if not raw or raw.lower() == "auto":
            return None
        try:
            from app.turkish_quality import parse_model_override
        except ImportError:
            from turkish_quality import parse_model_override  # type: ignore
        parsed = parse_model_override(raw)
        if parsed is None:
            raise ValueError("Geçersiz model seçimi.")
        pid, model = parsed
        pool = _model_pairs(self.get_tier_cfg(tier)["model_pool"])
        prov = self.providers.get(pid)
        if not prov or not prov.enabled or not any(
            p == pid and (model is None or m == model) for p, m in pool
        ):
            raise ValueError("Seçilen model bu katman için yetkili veya kullanılabilir değil.")
        return parsed

    def plan_candidate_chain(
        self,
        messages: Sequence[Dict[str, str]],
        mode: str = "fast",
        tier: Optional[str] = None,
        attachments: Optional[Sequence[AttachmentPart]] = None,
        prefer_large_context: bool = False,
        model_override: Optional[str] = None,
        task_type: str = "general",
        *,
        record_skips: bool = True,
    ) -> List[Tuple[str, str]]:
        resolved_tier = self.resolve_tier(mode=mode, tier=tier)
        t_cfg = self.get_tier_cfg(resolved_tier)
        total_chars = sum(len(str(m.get("content", ""))) for m in messages)
        est_tokens = max(1, total_chars // 3)
        groq_tpm_skip = est_tokens > 5000
        if record_skips:
            self.last_skipped_candidates = (
                [{"provider": "groq", "reason": "SKIP_TPM_GUARD", "est_tokens": est_tokens}]
                if groq_tpm_skip else []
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

        # An empty task chain is intentional (e.g. Kün PDF), never a general-task fallback.
        configured_pairs = _model_pairs(t_cfg["task_chains"][eff_task])
        pool = set(_model_pairs(t_cfg["model_pool"]))

        if needs_large and eff_task not in ("pdf", "vision"):
            large_first = [p for p in configured_pairs if p[0] in ("gemini", "openrouter", "cloudflare")]
            others = [p for p in configured_pairs if p[0] not in ("gemini", "openrouter", "cloudflare")]
            configured_pairs = large_first + others

        chain: List[Tuple[str, str]] = []
        for pid, model in configured_pairs:
            prov = self.providers.get(pid)
            if (pid, model) not in pool or (groq_tpm_skip and pid == "groq"):
                continue
            if not prov or not prov.enabled:
                continue
            if eff_task == "pdf" and not prov.supports_pdf:
                continue
            if eff_task == "vision" and not prov.supports_vision:
                continue
            chain.append((pid, model))

        # Overrides only reorder the already authorized and available task candidates.
        try:
            from app.turkish_quality import inspect_bilge_status
        except ImportError:
            from turkish_quality import inspect_bilge_status  # type: ignore

        ov = self.validate_model_override(resolved_tier, model_override)
        if ov is not None:
            ov_pid, ov_model = ov
            preferred = next((pair for pair in chain
                              if pair[0] == ov_pid and (ov_model is None or pair[1] == ov_model)), None)
            if preferred is None:
                raise ValueError("Seçilen model bu katman ve görev için yetkili veya kullanılabilir değil.")
            chain.remove(preferred)
            chain.insert(0, preferred)
        elif eff_task in ("general", "econ"):
            bilge_st = inspect_bilge_status(self.keys)
            b_pair = ("bilge", str(bilge_st.get("primary_model") or "bilge-gemma3-27b-it"))
            if bilge_st.get("prefer_primary") and b_pair in chain:
                chain.remove(b_pair)
                chain.insert(0, b_pair)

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
        self.last_route_meta = {}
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
            raise RuntimeError(f"{resolved_tier} katmanı için bu göreve uygun aktif model bulunamadı.")

        primary_pair = f"{chain[0][0]}/{chain[0][1]}"
        skipped_snapshot = list(self.last_skipped_candidates)
        errors: List[str] = []
        failures: List[Dict[str, Any]] = []
        for idx, (pid, model_name) in enumerate(chain):
            prov = self.providers[pid]
            fallback_used = idx > 0
            if fallback_used:
                failed = failures[-1]
                yield ("fallback", FallbackTransition(
                    tier=resolved_tier,
                    from_model=f"{failed['provider']}/{failed['model']}",
                    to_model=f"{pid}/{model_name}",
                    status_code=failed["status_code"],
                ))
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
                    thinking_budget=thinking_budget,
                    thinking_level=thinking_level,
                    reasoning_effort=reasoning_effort,
                    http_timeout_sec=http_timeout_sec,
                    max_thought_sec=max_thought_sec,
                    max_thought_chars=max_thought_chars,
                ):
                    if ev == "token":
                        emitted_token = True
                    yield (ev, val)
                if emitted_token:
                    self.last_route_meta = {
                        "provider": pid,
                        "model": model_name,
                        "pretty_model": pretty_model_label(model_name),
                        "tier": resolved_tier,
                        "task_type": task_type,
                        "primary_candidate": primary_pair,
                        "fallback_used": fallback_used,
                        "skipped": skipped_snapshot,
                        "failed_candidates": list(errors),
                        "failure_details": [dict(item) for item in failures],
                    }
                    yield ("route_meta", dict(self.last_route_meta))
                    return
                errors.append(f"{pid}/{model_name}: boş model yanıtı")
                failures.append({"provider": pid, "model": model_name, "status_code": 204,
                                 "category": _error_category(204)})
            except Exception as exc:
                safe = _safe_provider_error(exc)
                errors.append(f"{pid}/{model_name}: {safe}")
                failures.append({"provider": pid, "model": model_name, "status_code": safe.status_code,
                                 "category": safe.category})
                if emitted_token:
                    # A partial response must not switch model or be reported as a complete success.
                    raise ProviderRoutingError(errors, failures) from None
                continue

        raise ProviderRoutingError(errors, failures)

    def complete_second_opinion(
        self,
        messages: Sequence[Dict[str, str]],
        primary_provider: str = "nvidia",
        temperature: float = 0.3,
        *,
        tier: str,
    ) -> Tuple[str, str]:
        # A critic must use a different provider within the selected tier.
        chain = self.plan_candidate_chain(messages, tier=tier, record_skips=False)
        max_tokens = min(2048, int(self.get_tier_cfg(tier)["max_output_tokens"]))
        for pid, model_name in chain:
            if pid == primary_provider:
                continue
            try:
                txt = self.providers[pid].complete_chat(messages=messages, model=model_name,
                                                        temperature=temperature, max_tokens=max_tokens)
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
        expert_pairs = self.plan_candidate_chain(messages, tier="alaz", task_type="code", record_skips=False)
        max_tokens = max(1, min(int(max_tokens), int(self.get_tier_cfg("alaz")["max_output_tokens"])))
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
        return ""

    def complete_background(
        self,
        messages: Sequence[Dict[str, str]],
        temperature: float = 0.12,
        max_tokens: int = 2048,
    ) -> str:
        # Background housekeeping deliberately uses Yalın, not an answer-tier fallback.
        chain = self.plan_candidate_chain(messages, tier="yalin", record_skips=False)
        max_tokens = max(1, min(int(max_tokens), int(self.get_tier_cfg("yalin")["max_output_tokens"])))
        for pid, model_name in chain:
            try:
                txt = self.providers[pid].complete_chat(
                    messages=messages, model=model_name, temperature=temperature, max_tokens=max_tokens,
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
    _validate_models_config(cfg)
    print("Model havuzu yapılandırma denetimi geçti; canlı sağlayıcı testi yapılmadı.")


if __name__ == "__main__":
    _run_self_tests()
