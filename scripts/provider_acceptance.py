"""Opt-in, bounded real text-provider acceptance; no app, DB, or user data."""
import argparse
import json
from pathlib import Path
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "gokboru"))
from app.providers import ModelRouter, ProviderError, load_all_env_keys

TIERS = ("yalin", "alaz", "kun")
HOSTS = {
    "gemini": "generativelanguage.googleapis.com",
    "groq": "api.groq.com",
    "nvidia": "integrate.api.nvidia.com",
    "openrouter": "openrouter.ai",
    "cerebras": "api.cerebras.ai",
    "cloudflare": "api.cloudflare.com",
}
MESSAGES = [{"role": "user", "content": "What is 2+2? Reply with exactly one digit."}]
MAX_TOKENS = 128


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class OneRequest:
    def __init__(self, provider, transport):
        self.host = HOSTS[provider]
        self.transport = transport
        self.calls = 0
        self.status = 0

    def __call__(self, request, timeout):
        url = urllib.parse.urlsplit(request.full_url)
        if (url.scheme != "https" or url.hostname != self.host
                or url.port not in (None, 443) or url.username or url.password
                or request.get_method() != "POST"):
            raise ProviderError.safe(0)
        if self.calls:
            raise ProviderError.safe(self.status)
        payload = json.loads(request.data)
        limit = payload.get("max_tokens", payload.get("generationConfig", {}).get("maxOutputTokens"))
        if type(limit) is not int or not 1 <= limit <= MAX_TOKENS:
            raise ProviderError.safe(0)
        self.calls += 1
        try:
            return self.transport(request, timeout=min(timeout, 15))
        except urllib.error.HTTPError as exc:
            self.status = exc.code
            raise


def run(router, live=False, transport=None):
    if live and transport is None:
        transport = urllib.request.build_opener(
            urllib.request.ProxyHandler({}), NoRedirect()
        ).open
    results = []
    for tier in TIERS:
        row = {"tier": tier, "status": "not_configured", "requests": 0}
        results.append(row)
        chain = router.plan_candidate_chain(MESSAGES, tier=tier, task_type="general")
        if not chain:
            continue
        pid, model = chain[0]
        row.update(provider=pid, model=model)
        if pid not in HOSTS:
            row["status"] = "unsupported_endpoint"
            continue
        if not live:
            row["status"] = "configured_not_tested"
            continue
        guard = OneRequest(pid, transport)
        start = time.monotonic()
        try:
            parts = []
            for event, value in router.providers[pid].stream_chat(
                MESSAGES, model, temperature=0, max_tokens=MAX_TOKENS,
                enable_thinking=False, reasoning_effort="low",
                http_timeout_sec=15, max_thought_sec=10, max_thought_chars=1000,
                request_opener=guard,
            ):
                if event == "token":
                    parts.append(value)
            row["status"] = "pass" if guard.calls == 1 and "".join(parts).strip() == "4" else "unexpected_answer"
        except ProviderError as exc:
            row.update(status="provider_error", http_status=guard.status or exc.status_code)
        except Exception:
            row["status"] = "probe_error"
        finally:
            row.update(requests=guard.calls, elapsed_ms=round((time.monotonic() - start) * 1000))
    return {"mode": "live" if live else "dry_run", "max_output_tokens_per_request": MAX_TOKENS,
            "requests": sum(row["requests"] for row in results), "tiers": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Allow up to three actual API requests.")
    args = parser.parse_args()
    try:
        keys = load_all_env_keys(extra_env_paths=[Path.cwd() / "gokboru" / ".env"])
        report = run(ModelRouter(keys), live=args.live)
    except Exception:
        # Never print arbitrary configuration or provider exception messages.
        print(json.dumps({"mode": "live" if args.live else "dry_run", "status": "setup_error"}))
        return 1
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return int(args.live and not all(row["status"] == "pass" for row in report["tiers"]))


if __name__ == "__main__":
    raise SystemExit(main())
