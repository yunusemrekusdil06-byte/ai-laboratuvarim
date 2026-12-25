#!/usr/bin/env python3
"""Faz 46 — Canlı Model Doğrulama Betiği (scripts/verify_live_models.py).

Ortam değişkenlerindeki (GEMINI_API_KEY, GROQ_API_KEY, OPENROUTER_API_KEY,
CLOUDFLARE_API_TOKEN + CLOUDFLARE_ACCOUNT_ID) sağlayıcı anahtarlarını okuyarak
her sağlayıcının canlı /models uç noktasını asenkron httpx ile doğrular.

Güvenlik kuralı:
- Hiçbir ham API anahtarı ekrana veya JSON çıktısına basılmaz.
- --dry-run bayrağı ağ çağrısı yapmadan şema ve konfigürasyon doğrulaması yapar.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional

import httpx


@dataclass
class ProviderCheckResult:
    provider: str
    configured: bool
    key_mask: str
    endpoint: str
    http_status: Optional[int]
    ok: bool
    latency_ms: int
    model_count: int
    sample_models: List[str]
    error: str = ""


def _mask_secret(raw: str) -> str:
    clean = (raw or "").strip()
    if not clean:
        return "(tanimli-degil)"
    if len(clean) <= 8:
        return "***"
    return f"{clean[:4]}...{clean[-4:]}"


def _first_key(env_name: str) -> str:
    raw = (os.getenv(env_name) or "").strip()
    if not raw:
        return ""
    for part in raw.replace(";", ",").replace("\n", ",").split(","):
        tok = part.strip()
        if tok:
            return tok
    return ""


async def _check_provider(
    client: httpx.AsyncClient,
    provider: str,
    endpoint: str,
    api_key: str,
    headers: Dict[str, str],
    extract_ids: Any,
    dry_run: bool = False,
) -> ProviderCheckResult:
    mask = _mask_secret(api_key)
    if not api_key:
        return ProviderCheckResult(
            provider=provider,
            configured=False,
            key_mask=mask,
            endpoint=endpoint,
            http_status=None,
            ok=False,
            latency_ms=0,
            model_count=0,
            sample_models=[],
            error="Ortam değişkeni tanımlı değil",
        )
    if dry_run:
        return ProviderCheckResult(
            provider=provider,
            configured=True,
            key_mask=mask,
            endpoint=endpoint,
            http_status=200,
            ok=True,
            latency_ms=0,
            model_count=0,
            sample_models=[],
            error="dry-run (ağ çağrısı atlandı)",
        )

    t0 = time.perf_counter()
    try:
        resp = await client.get(endpoint, headers=headers)
        latency_ms = int((time.perf_counter() - t0) * 1000)
        if resp.status_code == 200:
            try:
                data = resp.json()
            except Exception:
                data = {}
            ids = extract_ids(data)
            return ProviderCheckResult(
                provider=provider,
                configured=True,
                key_mask=mask,
                endpoint=endpoint,
                http_status=200,
                ok=True,
                latency_ms=latency_ms,
                model_count=len(ids),
                sample_models=ids[:8],
            )
        return ProviderCheckResult(
            provider=provider,
            configured=True,
            key_mask=mask,
            endpoint=endpoint,
            http_status=resp.status_code,
            ok=False,
            latency_ms=latency_ms,
            model_count=0,
            sample_models=[],
            error=f"HTTP {resp.status_code}",
        )
    except Exception as exc:
        latency_ms = int((time.perf_counter() - t0) * 1000)
        return ProviderCheckResult(
            provider=provider,
            configured=True,
            key_mask=mask,
            endpoint=endpoint,
            http_status=None,
            ok=False,
            latency_ms=latency_ms,
            model_count=0,
            sample_models=[],
            error=type(exc).__name__,
        )


def _extract_gemini_ids(data: Dict[str, Any]) -> List[str]:
    out: List[str] = []
    for item in data.get("models") or []:
        name = str(item.get("name") or "").replace("models/", "").strip()
        if name:
            out.append(name)
    return out


def _extract_openai_ids(data: Dict[str, Any]) -> List[str]:
    out: List[str] = []
    for item in data.get("data") or []:
        mid = str(item.get("id") or "").strip()
        if mid:
            out.append(mid)
    return out


def _extract_cf_ids(data: Dict[str, Any]) -> List[str]:
    out: List[str] = []
    for item in data.get("result") or []:
        name = str(item.get("name") or "").strip()
        if name:
            out.append(name)
    return out


async def run_verification(dry_run: bool = False) -> Dict[str, Any]:
    gemini_key = _first_key("GEMINI_API_KEY") or _first_key("GOOGLE_API_KEY")
    groq_key = _first_key("GROQ_API_KEY")
    openrouter_key = _first_key("OPENROUTER_API_KEY")
    cf_token = _first_key("CLOUDFLARE_API_TOKEN")
    cf_account = (os.getenv("CLOUDFLARE_ACCOUNT_ID") or "").strip()

    timeout = httpx.Timeout(connect=3.0, read=12.0, write=5.0, pool=5.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        tasks = [
            _check_provider(
                client=client,
                provider="gemini",
                endpoint="https://generativelanguage.googleapis.com/v1beta/models",
                api_key=gemini_key,
                headers={"x-goog-api-key": gemini_key, "User-Agent": "GokboruAI/5.3"},
                extract_ids=_extract_gemini_ids,
                dry_run=dry_run,
            ),
            _check_provider(
                client=client,
                provider="groq",
                endpoint="https://api.groq.com/openai/v1/models",
                api_key=groq_key,
                headers={"Authorization": f"Bearer {groq_key}", "User-Agent": "GokboruAI/5.3"},
                extract_ids=_extract_openai_ids,
                dry_run=dry_run,
            ),
            _check_provider(
                client=client,
                provider="openrouter",
                endpoint="https://openrouter.ai/api/v1/models",
                api_key=openrouter_key,
                headers={"Authorization": f"Bearer {openrouter_key}", "User-Agent": "GokboruAI/5.3"},
                extract_ids=_extract_openai_ids,
                dry_run=dry_run,
            ),
            _check_provider(
                client=client,
                provider="cloudflare",
                endpoint=(
                    f"https://api.cloudflare.com/client/v4/accounts/{cf_account}/ai/models/search"
                    if cf_account
                    else "https://api.cloudflare.com/client/v4/accounts/<ACCOUNT_ID>/ai/models/search"
                ),
                api_key=cf_token if (cf_token and cf_account) else "",
                headers={"Authorization": f"Bearer {cf_token}", "User-Agent": "GokboruAI/5.3"},
                extract_ids=_extract_cf_ids,
                dry_run=dry_run,
            ),
        ]
        results = await asyncio.gather(*tasks)

    return {
        "schema_version": "verify_live_models_v1",
        "dry_run": dry_run,
        "providers": [asdict(r) for r in results],
        "ok_count": sum(1 for r in results if r.ok),
        "configured_count": sum(1 for r in results if r.configured),
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Gökbörü AI canlı model uç noktası doğrulayıcı (Faz 46)")
    parser.add_argument("--dry-run", action="store_true", help="Ağ çağrısı yapmadan şema kontrolü yap")
    parser.add_argument("--json", action="store_true", help="Yalnızca JSON çıktısı üret")
    args = parser.parse_args(argv)

    report = asyncio.run(run_verification(dry_run=args.dry_run))
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"Gökbörü Canlı Model Doğrulama (dry_run={report['dry_run']})")
        for row in report["providers"]:
            status = "OK" if row["ok"] else "SKIP/ERR"
            print(
                f"  - {row['provider']:<11} | {status:<8} | HTTP={row['http_status']} "
                f"| {row['latency_ms']}ms | models={row['model_count']} | key={row['key_mask']} "
                f"| {row['error']}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
