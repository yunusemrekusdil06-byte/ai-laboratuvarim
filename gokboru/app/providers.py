"""Gökbörü provider adapters with explicit, disjoint model pools."""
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
    from app.engine_usage import usage_record
    from app.quota_guard import GROQ_MAX_TOTAL_TOKENS
    from app.http_client import open_pooled_stream
    from app.quota_guard import GLOBAL_CIRCUIT_BREAKER, GLOBAL_QUOTA_GUARD
    from app.router_welfare import (
        estimate_prompt_tokens,
        rank_candidates_by_welfare,
        resolve_effective_tier,
    )
except ImportError:
    from engine_usage import usage_record
    from quota_guard import GROQ_MAX_TOTAL_TOKENS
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

_TIER_IDS = ("yalin", "alaz", "kun")
_TASK_IDS = ("general", "code", "econ", "vision", "pdf")
_PROVIDER_IDS = ('gemini', 'nvidia', 'groq', 'openrouter', 'bilge', 'cerebras', 'cloudflare', 'mistral', 'sambanova', 'cohere', 'zai', 'upstage', 'novita', 'inference', 'clod', 'kilo', 'pollinations')


def _model_identity(model: str) -> str:
    """Compare known provider namespaces, free variants and quantization aliases."""
    identity = model.casefold().rsplit("/", 1)[-1].removesuffix(":free")
    identity = identity.removesuffix("-fp8-fast").removesuffix("-instruct")
    if (
        not re.fullmatch(r"[a-z0-9][a-z0-9._-]*", identity)
        or identity in {"free", "auto", "default", "latest"}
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


def _tier_pool(info: Dict[str, Any]) -> List[Tuple[str, str]]:
    """Return explicit model_pool if declared, else ordered unique union of task_chains."""
    if "model_pool" in info and info.get("model_pool") is not None:
        return _model_pairs(info.get("model_pool"))
    tasks = info.get("task_chains")
    if not isinstance(tasks, dict):
        raise ValueError("Her görev için açık model zinciri gerekli.")
    seen: set[Tuple[str, str]] = set()
    ordered: List[Tuple[str, str]] = []
    for task in _TASK_IDS:
        if task not in tasks:
            raise ValueError("Her görev için açık model zinciri gerekli.")
        for pair in _model_pairs(tasks[task]):
            if pair not in seen:
                seen.add(pair)
                ordered.append(pair)
    return ordered


def _validate_models_config(data: Any) -> None:
    tiers = data.get("tiers") if isinstance(data, dict) else None
    if not isinstance(tiers, dict) or set(tiers) != set(_TIER_IDS):
        raise ValueError("Üç katman için açık model havuzu gerekli.")
    explicit_owners: Dict[str, str] = {}
    for tier in _TIER_IDS:
        info = tiers[tier]
        if not isinstance(info, dict) or info.get("id") != tier:
            raise ValueError("Katman kimliği geçersiz.")
        tasks = info.get("task_chains")
        if not isinstance(tasks, dict) or set(tasks) != set(_TASK_IDS):
            raise ValueError("Her görev için açık model zinciri gerekli.")
        has_explicit_pool = "model_pool" in info and info.get("model_pool") is not None
        pool = set(_tier_pool(info))
        if not pool:
            raise ValueError("Katman model havuzu boş.")
        if has_explicit_pool:
            for _, model in pool:
                identity = _model_identity(model)
                if identity in explicit_owners and explicit_owners[identity] != tier:
                    raise ValueError("Aynı model birden fazla katmanda tanımlanamaz.")
                explicit_owners[identity] = tier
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
            tier: [model for provider, model in _tier_pool(config["tiers"][tier]) if provider == pid]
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
            for offset in range(n):
                idx = (self._cursor + offset) % n
                k = self._keys[idx]
                if self._cooldown_until.get(k, 0.0) <= now:
                    healthy.append(k)
            if healthy:
                self._cursor = (self._cursor + 1) % n
            return healthy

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


class _TaggedStream:
    """Separate private spans, including tags split across transport frames."""
    def __init__(self):
        self.buffer = ""
        self.private = False

    def feed(self, text):
        self.buffer += text
        while self.buffer:
            tag = "</think>" if self.private else "<think>"
            index = self.buffer.lower().find(tag)
            if index < 0:
                hold = next((n for n in range(len(tag)-1, 0, -1)
                             if self.buffer.lower().endswith(tag[:n])), 0)
                end = len(self.buffer) - hold
                if end:
                    yield self.private, self.buffer[:end]
                self.buffer = self.buffer[end:]
                return
            if index:
                yield self.private, self.buffer[:index]
            self.buffer = self.buffer[index + len(tag):]
            self.private = not self.private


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
        self.single_attempt = False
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

    @staticmethod
    def _check_reported_model(expected, reported, effort):
        if not reported:
            return
        # Validate every reported identity, regardless of the reasoning budget.
        try:
            actual = _model_identity(str(reported))
        except ValueError as exc:
            raise ProviderError("Geçersiz model kimliği.", 502) from exc
        requested = _model_identity(expected)
        if actual != requested and not re.fullmatch(re.escape(requested) + r"-[0-9-]+", actual):
            raise ProviderError("Sağlayıcı beklenen modeli doğrulamadı.", 502)

    def _reserve_request(self, messages, max_tokens):
        estimate = estimate_prompt_tokens(messages, max_output_tokens=max_tokens)
        ticket = GLOBAL_QUOTA_GUARD.reserve(self.provider_id, estimate)
        if ticket is None:
            raise ProviderError("Sağlayıcı kapasitesi doldu.", status_code=429)
        return ticket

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

    @staticmethod
    def wire_model(model: str) -> str:
        # The D13 catalog label differs from the Gemini API identifier.
        return "gemini-helium" if model == "gemini-4-helium" else model

    def _candidate_urls(self, api_key: str, model: str) -> List[str]:
        enc_m = urllib.parse.quote(model)
        std_url = f"{self.BASE_URL}/{enc_m}:streamGenerateContent?alt=sse"
        if str(api_key or "").strip().startswith("AQ."):
            vx_url = f"{self.VERTEX_EXPRESS_URL}/{enc_m}:streamGenerateContent?alt=sse"
            return [std_url, vx_url] if self.prefer_studio else [vx_url, std_url]
        return [std_url]

    def __init__(self, key_pool: ApiKeyPool, custom_model: str = "", *, prefer_studio: bool = False) -> None:
        self.prefer_studio = prefer_studio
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
            "maxOutputTokens": max(1, min(65536, int(max_tokens))),
        }

        m_low = model.lower()
        supports_think = ("gemma" not in m_low) and ("flash-lite" not in m_low)
        if supports_think and think_mode != "none":
            if m_low.startswith("gemini-3") or self.wire_model(m_low) == "gemini-helium":
                gen_cfg["thinkingConfig"] = {"thinkingLevel": thinking_level.upper() if enable_thinking else "MINIMAL"}
            else:
                gen_cfg["thinkingConfig"] = {"thinkingBudget": int(thinking_budget) if enable_thinking else 0}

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
        api_model = self.wire_model(model)
        for api_key in keys[:1 if self.single_attempt else 2]:
            cand_urls = self._candidate_urls(api_key, api_model)
            if self.single_attempt:
                cand_urls = cand_urls[:1]
            for u_idx, url in enumerate(cand_urls):
                switch_url = False
                for t_mode in (("budget",) if enable_thinking or self.single_attempt else ("budget", "none")):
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
                    ticket = self._reserve_request(messages, max_tokens)
                    counts = {}
                    reported_model = None
                    finished = False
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
                                except json.JSONDecodeError as exc:
                                    raise ProviderError("Geçersiz akış verisi.", 502) from exc
                                if chunk.get("modelVersion"):
                                    reported_model = chunk["modelVersion"]
                                    self._check_reported_model(api_model, reported_model, reasoning_effort)
                                if chunk.get("error"):
                                    raise ProviderError("Akış hatası.", 502)
                                if isinstance(chunk.get("usageMetadata"), dict):
                                    counts.update(chunk["usageMetadata"])
                                candidates = chunk.get("candidates") or []
                                if not candidates:
                                    continue
                                reason = candidates[0].get("finishReason")
                                if reason:
                                    if reason != "STOP":
                                        raise ProviderError("Yanıt tamamlanmadı.", 502)
                                    finished = True
                                parts = (candidates[0].get("content") or {}).get("parts") or []
                                for part in parts:
                                    txt = str(part.get("text") or "")
                                    if not txt:
                                        continue
                                    if part.get("thought"):
                                        thought_chars += len(txt)
                                        if max_thought_chars and thought_chars > max_thought_chars:
                                            raise ProviderError("Analiz uzunluk sınırı aşıldı.", 499)
                                        if not emitted_any_token and max_thought_sec > 0 and (time.monotonic() - t_start) > max_thought_sec:
                                            raise ProviderError(f"Gemini ({model}) düşünme sınırını aştı.", status_code=499)
                                        if enable_thinking:
                                            yield ("thought", None)
                                    else:
                                        emitted_any_token = True
                                        yield ("token", txt)
                        if emitted_any_token:
                            if not finished:
                                raise ProviderError("Akış sonu doğrulanamadı.", 502)
                            stats = usage_record(self.provider_id, api_model, counts)
                            stats["api_model"] = api_model
                            stats["reported_model"] = reported_model
                            GLOBAL_QUOTA_GUARD.reconcile(self.provider_id, ticket, stats["total_tokens"])
                            yield ("usage", stats)
                            return
                        raise ProviderError(f"Gemini ({model}) boş yanıt döndürdü.", status_code=204)
                    except urllib.error.HTTPError as exc:
                        err_body = ""
                        try:
                            err_body = exc.read().decode("utf-8", errors="ignore")[:300]
                        except Exception:
                            pass
                        if not emitted_any_token and exc.code == 400 and "thinking" in err_body.lower() and t_mode != "none":
                            # The mode loop can have just one entry. Keep the rejection.
                            last_err = ProviderError("Gemini HTTP 400", exc.code)
                            continue
                        if exc.code in (401, 403, 404) and u_idx + 1 < len(cand_urls) and not emitted_any_token:
                            last_err = ProviderError(f"Gemini HTTP {exc.code}", exc.code)
                            switch_url = True
                            break
                        cat = classify_http_error(exc.code)
                        is_quota = exc.code in (429, 503) or "RESOURCE_EXHAUSTED" in err_body
                        if is_quota:
                            self.key_pool.mark_rate_limited(api_key)
                            last_err = ProviderError(f"Gemini HTTP {exc.code} ({cat})", exc.code, retryable_key=True)
                            if not emitted_any_token:
                                break
                        raise ProviderError(f"Gemini HTTP {exc.code} ({cat})", exc.code) from exc
                    except Exception as exc:
                        last_err = exc
                        if emitted_any_token:
                            raise
                        break
                if not switch_url:
                    break

        raise ProviderError("Gemini yanıt veremedi.", getattr(last_err, "status_code", 0))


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
        effective_max_tokens = max(1, min(self.max_tokens_cap, int(max_tokens)))
        if self.provider_id == "groq":
            input_estimate = max(1, sum(len(str(m.get("content") or "")) for m in messages) // 3)
            effective_max_tokens = min(effective_max_tokens, max(1, GROQ_MAX_TOTAL_TOKENS - input_estimate))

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
        elif self.provider_id == "openrouter" and enable_thinking:
            extra_opts["reasoning"] = {"effort": reasoning_effort, "exclude": True}

        endpoint = self.base_url if self.base_url.endswith("/chat/completions") else f"{self.base_url}/chat/completions"
        last_err: Optional[Exception] = None

        for api_key in keys[:1 if self.single_attempt else 2]:
            for strip_extras in ((False,) if enable_thinking or self.single_attempt else (False, True)):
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
                ticket = self._reserve_request(messages, effective_max_tokens)
                tagged = _TaggedStream()
                counts = {}
                reported_model = None
                finished = False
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
                            if not data_str:
                                continue
                            if data_str == "[DONE]":
                                # A transport terminator does not certify a full answer.
                                break
                            try:
                                chunk = json.loads(data_str)
                            except json.JSONDecodeError as exc:
                                raise ProviderError("Geçersiz akış verisi.", 502) from exc

                            if chunk.get("model"):
                                reported_model = chunk["model"]
                                self._check_reported_model(model, reported_model, reasoning_effort)
                            if chunk.get("error"):
                                raise ProviderError("Akış hatası.", 502)
                            usage = chunk.get("usage") or (chunk.get("x_groq") or {}).get("usage")
                            if isinstance(usage, dict):
                                counts.update(usage)
                            choices = chunk.get("choices") or []
                            if not choices:
                                continue
                            reason = choices[0].get("finish_reason")
                            if reason:
                                if reason != "stop":
                                    raise ProviderError("Yanıt tamamlanmadı.", 502)
                                finished = True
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
                                    yield ("thought", None)

                            content = str(delta.get("content") or "")
                            if not content:
                                continue

                            for private, fragment in tagged.feed(content):
                                if private:
                                    thought_buf_len += len(fragment)
                                    if ((max_thought_chars and thought_buf_len > max_thought_chars)
                                            or (max_thought_sec and time.monotonic() - t_start > max_thought_sec)):
                                        raise ProviderError("Analiz sınırı aşıldı.", 499)
                                    if enable_thinking:
                                        yield ("thought", None)
                                else:
                                    emitted_any_token = True
                                    yield ("token", fragment)
                    if not finished or tagged.private:
                        raise ProviderError("Akış sonu doğrulanamadı.", 502)
                    if tagged.buffer:
                        emitted_any_token = True
                        yield ("token", tagged.buffer)
                    if emitted_any_token:
                        stats = usage_record(self.provider_id, model, counts)
                        stats["reported_model"] = reported_model
                        GLOBAL_QUOTA_GUARD.reconcile(self.provider_id, ticket, stats["total_tokens"])
                        yield ("usage", stats)
                        return
                    raise ProviderError(f"{self.display_name} ({model}) boş yanıt döndürdü.", status_code=204)
                except urllib.error.HTTPError as exc:
                    if exc.code in (400, 422) and extra_opts and not strip_extras and not emitted_any_token:
                        last_err = ProviderError(f"{self.display_name} HTTP {exc.code}", exc.code)
                        continue
                    is_quota = exc.code in (401, 402, 403, 429, 503)
                    if is_quota and api_key:
                        self.key_pool.mark_rate_limited(api_key)
                        last_err = ProviderError(
                            f"{self.display_name} HTTP {exc.code}", exc.code, retryable_key=True
                        )
                        if not emitted_any_token:
                            break
                    raise ProviderError(f"{self.display_name} HTTP {exc.code}", exc.code) from exc
                except Exception as exc:
                    last_err = exc
                    if emitted_any_token:
                        raise
                    break

        raise ProviderError("Sağlayıcı yanıt veremedi.", getattr(last_err, "status_code", 0))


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
            # AQ prefixes alone do not distinguish AI Studio from Vertex.
            prefer_studio=bool(self.keys.get("GEMINI_API_KEY", "").strip()),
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
        configured_chains = _provider_model_chains(self.config)
        for pid, provider in self.providers.items():
            provider.tier_models = configured_chains[pid]
        self._route_local = threading.local()

    @property
    def last_route_meta(self):
        return getattr(self._route_local, "meta", {})

    @last_route_meta.setter
    def last_route_meta(self, value):
        self._route_local.meta = value

    @property
    def last_skipped_candidates(self):
        return getattr(self._route_local, "skipped", [])

    @last_skipped_candidates.setter
    def last_skipped_candidates(self, value):
        self._route_local.skipped = value

    @property
    def tavily_api_key(self) -> str:
        return self.tavily_pool.get_key()

    def provider_key_counts(self) -> Dict[str, int]:
        return {pid: prov.key_pool.count for pid, prov in self.providers.items() if prov.enabled}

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
                if resolve_effective_tier(tid, m_name)[1]:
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
            tiers_ok[tid] = any(results.get(pid, {}).get("ok") and results[pid]["model"] == model for pid, model in ch)
        return {
            "probed_count": len(results),
            "healthy_count": sum(1 for v in results.values() if v.get("ok")),
            "tiers_ready": tiers_ok,
            "providers": results,
        }

    def validate_model_override(self, tier: str, model_override: Optional[str]) -> Optional[Tuple[str, Optional[str]]]:
        """Validate configuration only; task and live availability checks remain separate."""
        raw = str(model_override or "").strip()
        if not raw or raw.lower() == "auto":
            return None
        provider_id, sep, model_id = raw.partition("/")
        pid = provider_id.casefold()
        model = model_id if sep else None
        if pid not in _PROVIDER_IDS or (sep and not model):
            raise ValueError("Geçersiz model seçimi.")
        parsed = (pid, model)
        pool = _tier_pool(self.get_tier_cfg(tier))
        prov = self.providers.get(pid)
        if not prov or not prov.enabled or not any(
            p == pid and (model is None or m == model) and not resolve_effective_tier(tier, m)[1]
            for p, m in pool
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

        # An empty task chain is intentional, never a general-task fallback.
        configured_pairs = _model_pairs(t_cfg["task_chains"][eff_task])
        pool = set(_tier_pool(t_cfg))

        if needs_large and eff_task not in ("pdf", "vision"):
            large_first = [p for p in configured_pairs if p[0] in ("gemini", "openrouter", "cloudflare")]
            others = [p for p in configured_pairs if p[0] not in ("gemini", "openrouter", "cloudflare")]
            configured_pairs = large_first + others

        chain: List[Tuple[str, str]] = []
        for pid, model in configured_pairs:
            prov = self.providers.get(pid)
            if resolve_effective_tier(resolved_tier, model)[1]:
                continue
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

    def _pool_ready(self, provider_id: str) -> bool:
        pool = self.providers[provider_id].key_pool
        return not pool.enabled or pool.healthy_count() > 0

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
        max_thought_sec = int(t_cfg.get("max_thought_sec", 20))
        max_thought_chars = int(t_cfg.get("max_thought_chars", 8000))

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
            raise ProviderError("Seçilen katmana uygun etkin model bulunamadı. Katman değiştirilmedi.", 503)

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
        eligible = {(c.provider, c.model) for c in welfare_ranked}
        authorized = set(chain)
        if model_override and model_override.strip().lower() != "auto":
            if chain[0] not in eligible:
                raise ProviderError(FRIENDLY_BUSY_MESSAGE, status_code=503)
            chain = [pair for pair in chain if pair in eligible]
        else:
            chain = [(c.provider, c.model) for c in welfare_ranked
                     if (c.provider, c.model) in authorized]
        if not chain:
            raise ProviderError(FRIENDLY_BUSY_MESSAGE, status_code=503)

        # Bound failover fan-out. Keep the capability check independent of ranking.
        chain = [pair for pair in dict.fromkeys(chain)
                 if not resolve_effective_tier(resolved_tier, pair[1])[1]]
        if not chain:
            raise ProviderError(FRIENDLY_BUSY_MESSAGE, status_code=503)
        if resolved_tier == "yalin":
            # Preserve the chosen primary. Spend the single backup slot on a
            # different eligible service when possible, retaining ranked order.
            if not model_override or model_override.strip().lower() == "auto":
                chain = [pair for pair in chain if self._pool_ready(pair[0])]
                if not chain:
                    raise ProviderError(FRIENDLY_BUSY_MESSAGE, status_code=503)
            primary = chain[0]
            available = [pair for pair in chain[1:] if self._pool_ready(pair[0])]
            independent = [pair for pair in available if pair[0] != primary[0]]
            chain = [primary] + (independent or available)[:1]
        else:
            chain = chain[:3]
        primary_pair = f"{chain[0][0]}/{chain[0][1]}"
        skipped_snapshot = list(self.last_skipped_candidates) + list(welfare_skipped)
        errors: List[str] = []
        failure_codes = []
        for idx, (pid, model_name) in enumerate(chain):
            prov = self.providers[pid]
            fallback_used = idx > 0
            if fallback_used and resolved_tier == "yalin" and not self._pool_ready(pid):
                # The primary may just have put this shared pool on cooldown.
                break
            if fallback_used:
                yield ("fallback", "Aynı katmanda yedek model deneniyor.")
            yield ("model", f"{pid}/{model_name}")

            emitted_token = False
            usage = {}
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
                    if ev == "usage" and isinstance(val, dict):
                        usage = dict(val)
                    if ev == "token":
                        if not val:
                            continue
                        if not emitted_token:
                            first_token_ttft = time.monotonic() - t_req
                        emitted_token = True
                    yield (ev, None if ev == "thought" else val)
                if emitted_token:
                    GLOBAL_CIRCUIT_BREAKER.record_success(
                        cb_key, ttft_sec=first_token_ttft if resolved_tier == "yalin" else None
                    )
                    eff_tier, tier_downgraded = resolve_effective_tier(resolved_tier, model_name)
                    wc = welfare_by_pair.get(cb_key)
                    route_info = {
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
                        "usage": usage,
                        "attempts": idx + 1,
                        "fallback_used": fallback_used,
                        "skipped": skipped_snapshot,
                        "failed_candidates": list(errors),
                    }
                    self.last_route_meta = route_info
                    yield ("route_meta", dict(route_info))
                    return
                raise ProviderError("Boş yanıt", status_code=503)
            except Exception as exc:
                st_code = getattr(exc, "status_code", 0)
                GLOBAL_CIRCUIT_BREAKER.record_failure(cb_key, f"http_{st_code}")
                if st_code in (401, 403, 404):
                    # Hard 401/403/404 -> anında OPEN devre kesici (ikinci çağrıda 0ms atla)
                    GLOBAL_CIRCUIT_BREAKER.record_failure(cb_key, f"hard_http_{st_code}")
                failure_codes.append(st_code)
                errors.append(f"{pid}/{model_name}: HTTP {st_code}")
                if emitted_token:
                    raise ProviderError("Yanıt akışı kesildi.", status_code=503) from exc
                continue

        _LOG.error("All LLM providers failed for tier=%s: %s", resolved_tier, " | ".join(errors[:6]))
        # A mixed failure is not evidence that every route is rate limited.
        exhausted = failure_codes and all(code == 429 for code in failure_codes)
        raise ProviderError(FRIENDLY_BUSY_MESSAGE, status_code=429 if exhausted else 503)

    def _aux(self, pid, model, **kwargs):
        key = f"{pid}/{model}"
        tokens = estimate_prompt_tokens(kwargs["messages"], max_output_tokens=kwargs["max_tokens"])
        if not GLOBAL_CIRCUIT_BREAKER.allow_request(key)[0] or not GLOBAL_QUOTA_GUARD.can_consume(pid, tokens)[0]:
            return ""
        text = self.providers[pid].complete_chat(model=model, **kwargs)
        return text

    def complete_second_opinion(
        self,
        messages: Sequence[Dict[str, str]],
        primary_provider: str = "nvidia",
        temperature: float = 0.3,
    ) -> Tuple[str, str]:
        preferred = [p for p in ("nvidia", "openrouter") if p != primary_provider]
        for pid in preferred:
            prov = self.providers.get(pid)
            if not prov or not prov.enabled:
                continue
            for model_name in prov.get_models_for_tier("kun")[:2]:
                if resolve_effective_tier("kun", model_name)[1]:
                    continue
                try:
                    txt = self._aux(pid, model_name, messages=messages, temperature=temperature, max_tokens=2048)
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
                txt = self._aux(pid, m_name, messages=messages, temperature=temperature, max_tokens=max_tokens)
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
                txt = self._aux(pid, model_name,
                    messages=messages, temperature=temperature, max_tokens=max_tokens,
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


# Only complete, self-contained questions qualify. Provider probes call the router directly.
_RATE = r"%\s*([+-]?[0-9]{1,4}(?:[.,][0-9]{1,2})?)"
_REAL_INCOME = re.compile(
    rf"Reel alım gücünü hesapla:\s*gelir {_RATE},\s*genel sepet {_RATE}"
    rf"(?:,\s*kişisel sepet {_RATE})?[.!]?", re.I
)
_BASKET = re.compile(
    r"(?:Bir öğrencinin geliri|Gelirim|Maaşım) %([0-9]{1,4}), "
    r"(?:aynı sepetin fiyatı|fiyatlar) %([0-9]{1,4}) arttı[.] "
    r"(?:Reel alım gücüm nasıl değişti[?]|Reel alım gücündeki yüzde değişimi "
    r"(?:iki ondalıkla )?hesapla[.])(?: Basit farkla karşılaştır[.])?"
    r"(?: (?:Öğrencinin kendi sepeti|Kendi sepetim) %([0-9]{1,4}) "
    r"pahalanmış olsaydı sonuç nasıl değişirdi[?])?", re.I
)


_MOVEMENT = r"(?:değişmedi|% ?[0-9]{1,4}(?:[.,][0-9]{1,2})? (?:arttı|yükseldi|azaldı|düştü))"
_INCOME_SENTENCE = re.compile(
    rf"(?:Gelirim|Maaşım|Ücretim) ({_MOVEMENT})(?:[,;.] | ve )"
    rf"(?:genel fiyatlar|fiyatlar|genel sepetin fiyatı) ({_MOVEMENT})"
    rf"(?:(?:[,;.] | ve )(?:kişisel sepetimin fiyatı|kendi sepetimin fiyatı|kişisel sepetim) ({_MOVEMENT}))?"
    r"[.] (?:Reel gelirim|(?:Reel )?alım gücüm) (?:yüzde kaç|nasıl|ne kadar) değişti[?]", re.I
)


def _movement_rate(phrase):
    if phrase is None:
        return None
    if "%" not in phrase:  # Only the literal “değişmedi” can match without a rate.
        return "0"
    amount, verb = phrase[1:].strip().split()
    return ("-" if re.fullmatch("azaldı|düştü", verb, re.I) else "") + amount


def real_income_reply(message: str) -> str | None:
    """Use percentage rates over the same period, with positive price indices."""
    from decimal import Decimal, ROUND_HALF_UP

    text = " ".join(message.split())
    # A compact typed request has a fixed schema. Do not infer arbitrary JSON fields.
    structured = re.fullmatch(
        r"(?:yalnızca |sadece )?JSON\s*:\s*(.+)|(.+?)[.] (?:Yalnızca |Sadece )JSON(?: döndür| yaz)?[.]?",
        text, re.I,
    )
    if structured:
        text = structured.group(1) or structured.group(2)
    match = _REAL_INCOME.fullmatch(text) or _BASKET.fullmatch(text)
    if match:
        rates = match.groups()
    else:
        sentence = _INCOME_SENTENCE.fullmatch(text)
        if not sentence:
            return None
        rates = tuple(_movement_rate(part) for part in sentence.groups())
    income, general, personal = [
        Decimal(value.replace(",", ".")) if value else None for value in rates
    ]
    if income < -100 or general <= -100 or (personal is not None and personal <= -100):
        if structured:
            return json.dumps({"error": "invalid_rate"})
        return "Gelir değişimi −%100’ün altında olamaz. Her sepetin fiyat değişimi −%100’den büyük olmalı."

    def fmt(rate):
        rounded = rate.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return format(rounded if rounded else abs(rounded), "+.2f").replace(".", ",")

    def change(price):
        return 100 * (income - price) / (100 + price)

    if structured:
        fields = {"genel": change(general), "fark": income - general}
        if personal is not None:
            fields["kisisel"] = change(personal)
        return json.dumps({key: fmt(value).replace(",", ".") for key, value in fields.items()})

    def result(label, price):
        gap = income - price
        real = change(price)
        direction = "arttı" if gap > 0 else "azaldı" if gap < 0 else "değişmedi"
        if Decimal("0") < real.copy_abs() < Decimal("0.005"):
            return f"{label} için alım gücü %0,01’den daha az {direction}. Basit fark {fmt(gap)} yüzde puan."
        return (f"{label} için reel değişim %{fmt(real)}. Alım gücü {direction}. "
                f"Basit fark {fmt(gap)} yüzde puan.")

    lines = [result("Genel sepet", general)]
    if personal is not None:
        lines.append(result("Kişisel sepet", personal))
    lines.append("Oranlar yüzde cinsinden. Reel değişim = 100 × (gelir değişimi − fiyat değişimi) / "
                 "(100 + fiyat değişimi). Basit fark, fiyat düzeyindeki değişimi paydada hesaba katmaz.")
    return "\n\n".join(lines)


def response_instruction(message: str, default: str, *, tier: str = "") -> str:
    """Replace prose preferences only for an explicit JSON-only output request."""
    if not re.search(r"\b(?:yalnızca|sadece|yalnız|only)\s+(?:(?:bir|tek|geçerli|valid)\s+){0,2}json\b|\bjson[- ]only\b", message, re.I):
        if (tier == "kun"
                and re.search(r"\b(?:anket\w*|gözlemsel|korelasyon\w*|kesitsel|rastgele atama\w*)\b", message, re.I)
                and re.search(r"\b(?:çıkarım\w*|nedensel\w*|etki(?!n)\w*|kanıt\w*|sonucuna)\b", message, re.I)):
            return (
                "Sorunun her bölümünü yanıtla. Mantıksal yönü kontrol et ve istenen örnekleri ver. "
                "Araştırma yorumunda önce ölçülen farkı, sonra olası açıklamayı belirt. "
                "Son cümlede yalnızca araştırma tasarımının desteklediği sonucu yaz. "
                "Gözlenen ilişki tek başına müdahale etkisini belirlemiyorsa hem artış hem azalış "
                "hem de sıfır etki mümkün kalır. Bu durumda yön seçmeden belirsizliği belirt ve dur. "
                "Geçerli rastgele atamada grup farkını deney kapsamındaki etki tahmini olarak yorumla. "
                "Verilmeyen sayı veya öneri ekleme."
            )
        return default
    instruction = (
        "Yanıtı yalnızca istenen geçerli JSON olarak üret. Markdown, kod çiti veya ek açıklama yazma. "
        "İstenen alan adlarını ve değer türlerini koru. Sayıları ve işaretleri çıktıdan önce kontrol et."
    )
    if re.search(r"\breel gelir\b", message, re.I) and all(
        term in message.lower() for term in ("genel sepet", "kişisel sepet", "fiyat değişimi", "gelir değişimi")
    ):
        instruction += (
            " Yüzde değişim oranları için g gelir, p ilgili sepetin fiyat değişimi olmak üzere "
            "her sepeti ayrı ayrı 100*(g-p)/(100+p) ile hesapla. Basit fark için g-p kullan. "
            "Ara işlemleri yuvarlama. İşaretli ondalık metin istendiğinde işareti tırnak içinde yaz."
        )
    return instruction


def chat_history_window(history, max_tokens):
    """Bound prior text with the agent's three-characters-per-token estimate."""
    remaining = max_tokens * 3
    marker = "\n…[kısaltıldı]…\n"
    result = []
    for item in reversed(history or []):
        if remaining < 3:
            break
        role = item.get("role")
        if role not in ("user", "assistant"):
            continue
        text = str(item.get("content") or "").strip()
        meta = item.get("meta")
        if role == "assistant" and isinstance(meta, dict):
            if meta.get("interrupted") or meta.get("error") or meta.get("status") in (
                "streaming", "interrupted", "failed", "draft"
            ):
                text = "[Önceki yanıt tamamlanamadı.]"
        if not text:
            continue
        # Reserve room for the preceding user when the newest reply is huge.
        limit = min(remaining, max(3, max_tokens * 3 // 2)) if role == "assistant" else remaining
        clipped = len(text) > limit
        if clipped:
            if limit < len(marker) + 12:
                break
            head = (limit - len(marker)) // 2
            tail = limit - len(marker) - head
            text = text[:head] + marker + text[-tail:]
        result.append({"role": role, "content": text})
        remaining -= max(3, len(text))
        if role == "user" and clipped:
            break
    while result and result[-1]["role"] != "user":
        result.pop()
    return result[::-1]
