"""One-shot live text-provider acceptance, separate from autonomous workers.

The pinned probe uses only a fixed synthetic prompt and configured text-provider
credentials. No application server, agent, checkout change or production DB.
Only schema-validated results are written to issue 22.
"""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile

BASE = "326d600c675b564d9d8d9d36158f27e81174bf27"
ENDPOINT = "repos/yunusemrekusdil06-byte/ai-laboratuvarim/issues/22/comments"
OLD_MARK = "GOKBORU_PROVIDER_ACCEPTANCE_V1 " + BASE
MARK = "GOKBORU_PROVIDER_ACCEPTANCE_V2 " + BASE
SPECS = {
    "scripts/provider_acceptance.py": "8e0d484251ec9d5a78067978fa86f4adc76ae9219754a912887fc1ef8eb47e53",
    "gokboru/app/providers.py": "05a65a27d26ca9dd87cef76369eb87a7c64fdb821757caf35edbb72bd74608ce",
    "gokboru/app/voice_tts.py": "8abc8a7ce40847de9637f64bb7db2e97cc5951cbc319f41374afa22f65a53827",
    "gokboru/app/turkish_quality.py": "e436b707ed71350169b0ece70a91f72f598d92b1f49cf823939e7a7e438e94f4",
    "gokboru/config/models.json": "7bf62fd0589f04cc1d86bd5887aff1aefc1afc67e120961caea85611ffe13f61",
}
TIERS = ("yalin", "alaz", "kun")
KEY = re.compile(r"(?:NVIDIA_API_KEY|GEMINI_API_KEY|GROQ_API_KEY|OPENROUTER_API_KEY|CEREBRAS_API_KEY|CLOUDFLARE_API_TOKEN|CF_AI_TOKEN|CLOUDFLARE_ACCOUNT_ID|CF_ACCOUNT_ID)(?:S|_(?:[1-9]|1[0-5]))?\Z")
FAILURE = {"status": "NOT_VERIFIED"}

def command(args, env=None, cwd=None, timeout=30):
    return subprocess.run(args, env=env, cwd=cwd, stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          timeout=timeout, check=False)

def verified_blob(path, data):
    if len(data) > 200000 or hashlib.sha256(data).hexdigest() != SPECS[path]:
        raise ValueError("pinned blob mismatch")
    return data

def stage(root, folder):
    for path in SPECS:
        r = command(["git", "--no-optional-locks", "show", f"{BASE}:{path}"], cwd=root)
        if r.returncode:
            raise ValueError("missing pinned source")
        dest = folder / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(verified_blob(path, r.stdout))
    return json.loads((folder / "gokboru/config/models.json").read_text())

def integer(value, low, high):
    return type(value) is int and low <= value <= high

def validate(code, raw, config, tiers=TIERS):
    if code not in (0, 1) or len(raw) > 8192:
        raise ValueError("invalid result")
    report = json.loads(raw)
    if report == {"mode": "live", "status": "setup_error"} and code == 1:
        return {"status": "SETUP_ERROR"}
    if (not isinstance(report, dict)
        or set(report) != {"mode", "max_output_tokens_per_request", "requests", "tiers"}
        or report["mode"] != "live" or report["max_output_tokens_per_request"] != 128
        or not integer(report["requests"], 0, len(tiers))
        or not isinstance(report["tiers"], list) or len(report["tiers"]) != len(tiers)):
        raise ValueError("invalid report")
    for tier, row in zip(tiers, report["tiers"]):
        if not isinstance(row, dict) or row.get("tier") != tier or not integer(row.get("requests"), 0, 1):
            raise ValueError("invalid tier")
        status = row.get("status")
        expected = {"tier", "status", "requests"}
        if status == "not_configured":
            if row["requests"] != 0:
                raise ValueError("unexpected request")
        else:
            expected |= {"provider", "model"}
            if [row.get("provider"), row.get("model")] not in config["tiers"][tier]["model_pool"]:
                raise ValueError("unknown provider/model")
            if status == "unsupported_endpoint":
                if row["requests"] != 0:
                    raise ValueError("unexpected request")
            else:
                expected.add("elapsed_ms")
                if status not in ("pass", "provider_error", "probe_error", "unexpected_answer") or not integer(row.get("elapsed_ms"), 0, 120000):
                    raise ValueError("invalid status")
                if status == "pass" and row["requests"] != 1:
                    raise ValueError("pass without request")
                if status == "provider_error":
                    expected.add("http_status")
                    if not integer(row.get("http_status"), 0, 599):
                        raise ValueError("invalid HTTP status")
        if set(row) != expected:
            raise ValueError("unexpected output fields")
    if report["requests"] != sum(r["requests"] for r in report["tiers"]):
        raise ValueError("request count mismatch")
    passed = all(r["status"] == "pass" for r in report["tiers"])
    if (code == 0) != passed:
        raise ValueError("exit mismatch")
    return {"status": "PASS" if passed else "NOT_ACCEPTED", "report": report}

def preflight(folder, config):
    # Exercise the actual staged entry point, with fake keys, no real cwd,
    # no inherited secrets, no site packages and no --live option.
    env = {"HOME": str(folder), "PATH": os.defpath, "LANG": "C.UTF-8",
           "GROQ_API_KEY": "synthetic", "GEMINI_API_KEY": "synthetic",
           "NVIDIA_API_KEY": "synthetic"}
    r = command([sys.executable, "-I", "-S", "-B", str(folder / "scripts/provider_acceptance.py")],
                env=env, cwd=folder, timeout=20)
    report = json.loads(r.stdout)
    if (r.returncode != 0 or not isinstance(report, dict)
        or set(report) != {"mode", "max_output_tokens_per_request", "requests", "tiers"}
        or report["mode"] != "dry_run" or report["max_output_tokens_per_request"] != 128
        or not integer(report["requests"], 0, 0)
        or not isinstance(report["tiers"], list) or len(report["tiers"]) != 3):
        raise ValueError("preflight failed")
    for tier, row in zip(TIERS, report["tiers"]):
        if (not isinstance(row, dict)
            or set(row) != {"tier", "status", "requests", "provider", "model"}
            or row["tier"] != tier or row["status"] != "configured_not_tested"
            or not integer(row["requests"], 0, 0)
            or [row["provider"], row["model"]] not in config["tiers"][tier]["model_pool"]):
            raise ValueError("preflight tier failed")


def provider_env(folder):
    home = folder / "home"
    home.mkdir()
    env = {k: v for k, v in os.environ.items() if KEY.fullmatch(k)}
    env.update(HOME=str(home), PATH=os.defpath, LANG="C.UTF-8")
    return env

def github(args):
    env = {k: os.environ[k] for k in ("PATH", "HOME", "USER", "LOGNAME", "LANG",
            "GH_CONFIG_DIR", "GITHUB_TOKEN", "SSL_CERT_FILE", "SSL_CERT_DIR") if k in os.environ}
    env["GH_PROMPT_DISABLED"] = "1"
    r = command(["gh", "api", "--hostname", "github.com", *args], env=env)
    if r.returncode:
        raise ValueError("GitHub receipt unverified")
    return json.loads(r.stdout)

def check_unused():
    pages = github([ENDPOINT, "--paginate", "--slurp"])
    if not isinstance(pages, list):
        raise ValueError("invalid history")
    previous = []
    for page in pages:
        if not isinstance(page, list):
            raise ValueError("invalid page")
        for comment in page:
            if not isinstance(comment, dict) or not isinstance(comment.get("body"), str):
                raise ValueError("invalid comment")
            if comment["body"].startswith(MARK):
                raise ValueError("prior attempt; no retry")
            if comment["body"].startswith(OLD_MARK):
                previous.append(comment["body"])
    if previous != [OLD_MARK + "\nSTARTED", OLD_MARK + '\n{"status":"NOT_VERIFIED"}']:
        raise ValueError("unexpected prior history")

def post(body):
    receipt = github(["--method", "POST", ENDPOINT, "-f", "body=" + body])
    if not isinstance(receipt, dict) or not integer(receipt.get("id"), 1, 10**18) or receipt.get("body") != body:
        raise ValueError("receipt unverified")

def reserve(label="v2"):
    # Persistent local attempt marker, not a distributed lock. No retries.
    path = Path(tempfile.gettempdir()) / f"gokboru-provider-{os.getuid()}-{BASE}-{label}.attempt"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as file:
        if not stat.S_ISREG(os.fstat(file.fileno()).st_mode):
            raise ValueError("invalid marker")
        file.write(b"reserved\n")
        file.flush()
        os.fsync(file.fileno())

KUN_MARK = "GOKBORU_KUN_ALTERNATE_V1 " + BASE
KUN_PAIR = ["openrouter", "nvidia/nemotron-3.5-super-vl:free"]
# Exact previous target acceptance receipt; do not repeat successful tiers.
V2_RESULT = '{"report":{"max_output_tokens_per_request":128,"mode":"live","requests":3,"tiers":[{"elapsed_ms":219,"model":"qwen/qwen3.8-27b","provider":"groq","requests":1,"status":"pass","tier":"yalin"},{"elapsed_ms":338,"model":"openai/gpt-oss-120b","provider":"groq","requests":1,"status":"pass","tier":"alaz"},{"elapsed_ms":202,"http_status":404,"model":"nvidia/nemotron-3-ultra-550b-a55b","provider":"nvidia","requests":1,"status":"provider_error","tier":"kun"}]},"status":"NOT_ACCEPTED"}'
# Reuse the pinned transport guard. Only the pre-existing Kün backup and its
# own provider credentials are eligible; no automatic model substitution.
KUN_SETUP_CODE = """
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv[1]) / "scripts"))
import provider_acceptance as p
p.TIERS = ("kun",)
keys = p.load_all_env_keys(extra_env_paths=[Path.cwd() / "gokboru" / ".env"])
router = p.ModelRouter({"OPENROUTER_API_KEY": keys.get("OPENROUTER_API_KEY", "")})
expected = ("openrouter", "nvidia/nemotron-3.5-super-vl:free")
chain = router.plan_candidate_chain(p.MESSAGES, tier="kun", task_type="general")
if chain and chain != [expected]:
    raise SystemExit(2)
live = sys.argv[2:] == ["--live"]
"""
KUN_CODE = KUN_SETUP_CODE + """
report = p.run(router, live=live)
print(json.dumps(report, sort_keys=True))
raise SystemExit(int(live and report["tiers"][0]["status"] != "pass"))
"""

KUN_DIAG_MARK = "GOKBORU_KUN_DIAGNOSTIC_V1 " + BASE
KUN_PRIOR_RESULT = '{"report":{"max_output_tokens_per_request":128,"mode":"live","requests":1,"tiers":[{"elapsed_ms":7045,"http_status":0,"model":"nvidia/nemotron-3.5-super-vl:free","provider":"openrouter","requests":1,"status":"provider_error","tier":"kun"}]},"status":"NOT_ACCEPTED"}'
KUN_DIAG_CODE = KUN_SETUP_CODE + """
import socket, ssl, urllib.error, urllib.request
meta = {"stage": "not_called", "http_status": None, "finish": "none",
        "sse_error": False, "invalid_frame": False, "reasoning_seen": False,
        "content_seen": False, "done": False, "eof": False}

def classify(exc):
    reason = exc.reason if isinstance(exc, urllib.error.URLError) else exc
    if isinstance(reason, TimeoutError):
        return "timeout"
    if isinstance(reason, ssl.SSLError):
        return "tls"
    if isinstance(reason, socket.gaierror):
        return "dns"
    return "transport"

class Tap:
    def __init__(self, response):
        self.response = response
        self.total = 0
    def __enter__(self):
        self.response.__enter__()
        return self
    def __exit__(self, *args):
        return self.response.__exit__(*args)
    def __iter__(self):
        try:
            for raw in self.response:
                self.total += len(raw)
                if len(raw) > 65536 or self.total > 262144:
                    meta["stage"] = "stream_limit"
                    raise ValueError("response size limit")
                line = raw.strip()
                if line.startswith(b"data:"):
                    payload = line[5:].strip()
                    if payload == b"[DONE]":
                        meta["done"] = True
                    elif payload:
                        try:
                            chunk = json.loads(payload)
                            if not isinstance(chunk, dict):
                                raise ValueError("invalid frame")
                            if "error" in chunk:
                                meta["sse_error"] = True
                            choices = chunk.get("choices") or []
                            if choices:
                                choice = choices[0]
                                finish = choice.get("finish_reason")
                                if finish:
                                    meta["finish"] = finish if finish in ("stop","length","content_filter","tool_calls","error") else "other"
                                delta = choice.get("delta") or {}
                                meta["reasoning_seen"] |= bool(delta.get("reasoning") or delta.get("reasoning_content"))
                                meta["content_seen"] |= bool(delta.get("content"))
                        except (ValueError, TypeError, KeyError, IndexError, AttributeError):
                            meta["invalid_frame"] = True
                yield raw
            meta["eof"] = True
        except Exception as exc:
            if meta["stage"] != "stream_limit":
                meta["stage"] = "stream_" + classify(exc)
            raise

def transport(req, timeout):
    meta["stage"] = "opening"
    try:
        response = opener.open(req, timeout=timeout)
    except urllib.error.HTTPError as exc:
        meta["stage"] = "http_error"
        meta["http_status"] = exc.code
        raise
    except Exception as exc:
        meta["stage"] = "open_" + classify(exc)
        raise
    status = getattr(response, "status", None)
    if type(status) is int and 100 <= status <= 599:
        meta["http_status"] = status
    meta["stage"] = "stream_started"
    return Tap(response)

opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), p.NoRedirect())
report = p.run(router, live=live, transport=transport)
print(json.dumps({"report": report, "diagnostic": meta}, sort_keys=True))
raise SystemExit(int(live and report["tiers"][0]["status"] != "pass"))
"""
DIAG_BOOL = {"sse_error", "invalid_frame", "reasoning_seen", "content_seen", "done", "eof"}
DIAG_STAGES = {"not_called", "opening", "http_error", "stream_started", "stream_limit"} | {
    f"{phase}_{cause}" for phase in ("open", "stream") for cause in ("timeout", "tls", "dns", "transport")}
DIAG_FINISH = {"none", "stop", "length", "content_filter", "tool_calls", "error", "other"}

def check_kun_diagnostic_unused():
    pages = github([ENDPOINT, "--paginate", "--slurp"])
    if not isinstance(pages, list):
        raise ValueError("invalid history")
    history = []
    for page in pages:
        if not isinstance(page, list):
            raise ValueError("invalid page")
        for comment in page:
            if not isinstance(comment, dict) or not isinstance(comment.get("body"), str):
                raise ValueError("invalid comment")
            body = comment["body"]
            if body.startswith(KUN_DIAG_MARK):
                raise ValueError("diagnostic already attempted")
            if body.startswith(MARK) or body.startswith(KUN_MARK):
                history.append((comment.get("id"), body))
    if history != [(8023032086, MARK+"\nSTARTED"), (8023032763, MARK+"\n"+V2_RESULT),
                   (8023202791, KUN_MARK+"\nSTARTED"), (8023206106, KUN_MARK+"\n"+KUN_PRIOR_RESULT)]:
        raise ValueError("unexpected prior receipt")

def validate_diagnostic(meta, count):
    if (not isinstance(meta, dict) or set(meta) != DIAG_BOOL | {"stage", "http_status", "finish"}
        or meta["stage"] not in DIAG_STAGES or meta["finish"] not in DIAG_FINISH
        or any(type(meta[k]) is not bool for k in DIAG_BOOL)
        or (meta["http_status"] is not None and not integer(meta["http_status"], 100, 599))):
        raise ValueError("invalid diagnostic")
    if count == 0 and (meta["stage"] != "not_called" or meta["http_status"] is not None
        or meta["finish"] != "none" or any(meta[k] for k in DIAG_BOOL)):
        raise ValueError("diagnostic without request")
    if count == 1 and meta["stage"] == "not_called":
        raise ValueError("missing transport evidence")
    return meta

def validate_kun_diagnostic(code, raw, config):
    if len(raw) > 8192:
        raise ValueError("oversized diagnostic")
    data = json.loads(raw)
    if not isinstance(data, dict) or set(data) != {"report", "diagnostic"}:
        raise ValueError("invalid diagnostic envelope")
    result = validate_kun(code, json.dumps(data["report"]).encode(), config)
    result["diagnostic"] = validate_diagnostic(data["diagnostic"], result["report"]["requests"])
    return result

def check_kun_unused():
    pages = github([ENDPOINT, "--paginate", "--slurp"])
    if not isinstance(pages, list):
        raise ValueError("invalid history")
    previous = []
    for page in pages:
        if not isinstance(page, list):
            raise ValueError("invalid page")
        for comment in page:
            if not isinstance(comment, dict) or not isinstance(comment.get("body"), str):
                raise ValueError("invalid comment")
            body = comment["body"]
            if body.startswith(KUN_MARK):
                raise ValueError("prior Kün attempt; no retry")
            if body.startswith(MARK):
                previous.append((comment.get("id"), body))
    if previous != [(8023032086, MARK + "\nSTARTED"),
                    (8023032763, MARK + "\n" + V2_RESULT)]:
        raise ValueError("unexpected V2 history")

def kun_command(folder, root, env, live=False, diagnostic=False):
    code = KUN_DIAG_CODE if diagnostic else KUN_CODE
    return command([sys.executable, "-I", "-S", "-B", "-c", code, str(folder)]
                   + (["--live"] if live else []), cwd=root, env=env, timeout=45 if live else 20)

def kun_preflight(folder, config, diagnostic=False):
    env = {"HOME": str(folder), "PATH": os.defpath, "LANG": "C.UTF-8",
           "OPENROUTER_API_KEY": "synthetic"}
    r = kun_command(folder, folder, env, diagnostic=diagnostic)
    expected = {"mode": "dry_run", "max_output_tokens_per_request": 128,
                "requests": 0, "tiers": [{"tier": "kun", "status": "configured_not_tested",
                "requests": 0, "provider": KUN_PAIR[0], "model": KUN_PAIR[1]}]}
    parsed = json.loads(r.stdout)
    if diagnostic:
        if set(parsed) != {"report", "diagnostic"}:
            raise ValueError("invalid preflight envelope")
        validate_diagnostic(parsed["diagnostic"], 0)
        parsed = parsed["report"]
    if (r.returncode or parsed != expected
        or KUN_PAIR not in config["tiers"]["kun"]["model_pool"]):
        raise ValueError("Kün preflight failed")

def validate_kun(code, raw, config):
    result = validate(code, raw, config, tiers=("kun",))
    if "report" in result:
        row = result["report"]["tiers"][0]
        if row["status"] != "not_configured" and [row.get("provider"), row.get("model")] != KUN_PAIR:
            raise ValueError("Kün candidate mismatch")
    return result

PATCHED_COMMIT = "0c7c23abfad92c1f2a324de05575c6151f46002f"
PATCHED_HASH = "a4638f69fbb335a84b69ed5bd6b0c501561fbe8a96b8794bf16eb11cd30b9708"
PATCHED_MARK = "GOKBORU_KUN_PATCHED_V1 " + PATCHED_COMMIT
DIAG_PRIOR_RESULT = '{"diagnostic":{"content_seen":true,"done":false,"eof":false,"finish":"stop","http_status":200,"invalid_frame":false,"reasoning_seen":true,"sse_error":false,"stage":"stream_started"},"report":{"max_output_tokens_per_request":128,"mode":"live","requests":1,"tiers":[{"elapsed_ms":1358,"http_status":0,"model":"nvidia/nemotron-3.5-super-vl:free","provider":"openrouter","requests":1,"status":"provider_error","tier":"kun"}]},"status":"NOT_ACCEPTED"}'

def check_patched_unused():
    pages = github([ENDPOINT, "--paginate", "--slurp"])
    if not isinstance(pages, list):
        raise ValueError("invalid history")
    history = []
    for page in pages:
        if not isinstance(page, list):
            raise ValueError("invalid page")
        for comment in page:
            if not isinstance(comment, dict) or not isinstance(comment.get("body"), str):
                raise ValueError("invalid comment")
            body = comment["body"]
            if body.startswith(PATCHED_MARK):
                raise ValueError("patched candidate already attempted")
            if any(body.startswith(mark) for mark in (MARK,KUN_MARK,KUN_DIAG_MARK)):
                history.append((comment.get("id"),body))
    if history != [(8023032086,MARK+"\nSTARTED"),(8023032763,MARK+"\n"+V2_RESULT),
                   (8023202791,KUN_MARK+"\nSTARTED"),(8023206106,KUN_MARK+"\n"+KUN_PRIOR_RESULT),
                   (8023354095,KUN_DIAG_MARK+"\nSTARTED"),(8023355005,KUN_DIAG_MARK+"\n"+DIAG_PRIOR_RESULT)]:
        raise ValueError("unexpected prior receipt")

def stage_patched(root, folder):
    config = stage(root,folder)
    path = "gokboru/app/providers.py"
    r = command(["git","--no-optional-locks","show",f"{PATCHED_COMMIT}:{path}"],cwd=root)
    if r.returncode or len(r.stdout)>200000 or hashlib.sha256(r.stdout).hexdigest()!=PATCHED_HASH:
        raise ValueError("patched provider blob mismatch")
    (folder/path).write_bytes(r.stdout)
    return config

def main_kun(diagnostic=False, patched=False):
    marker = PATCHED_MARK if patched else KUN_DIAG_MARK if diagnostic else KUN_MARK
    try:
        root = Path.cwd().resolve()
        r = command(["git", "rev-parse", "--show-toplevel"], cwd=root)
        if r.returncode or Path(r.stdout.decode().strip()).resolve() != root:
            raise ValueError("run from repository root")
        with tempfile.TemporaryDirectory(prefix="gokboru-kun-") as temp:
            folder = Path(temp)
            config = (stage_patched if patched else stage)(root, folder)
            (check_patched_unused if patched else check_kun_diagnostic_unused if diagnostic else check_kun_unused)()
            try:
                if diagnostic:
                    kun_preflight(folder, config, diagnostic=True)
                else:
                    kun_preflight(folder, config)
            except (ValueError, TypeError, KeyError, OSError, subprocess.SubprocessError):
                post(marker + "\nPREFLIGHT_FAILED_NO_REQUEST")
                print("PREFLIGHT_FAILED_NO_REQUEST")
                return 2
            env = provider_env(folder)
            env = {k:v for k,v in env.items() if not KEY.fullmatch(k) or k.startswith("OPENROUTER_API_KEY")}
            reserve("kun-patched-v1" if patched else "kun-diagnostic-v1" if diagnostic else "kun-alternate-v1")
            post(marker + "\nSTARTED")
            result = FAILURE
            try:
                r = kun_command(folder, root, env, live=True, diagnostic=diagnostic)
                validator = validate_kun_diagnostic if diagnostic else validate_kun
                result = validator(r.returncode, r.stdout, config)
            except (ValueError, TypeError, KeyError, OSError, subprocess.SubprocessError):
                pass
            post(marker + "\n" + json.dumps(result, sort_keys=True, separators=(",", ":")))
            print("RECEIPT_POSTED")
            return 0 if result["status"] == "PASS" else 1
    except (ValueError, TypeError, KeyError, OSError, subprocess.SubprocessError):
        print("NOT_VERIFIED_NO_AUTOMATIC_RETRY")
        return 2

def main():
    if sys.argv[1:] == ["--kun-patched"]:
        return main_kun(diagnostic=True, patched=True)
    if sys.argv[1:] == ["--kun-diagnose"]:
        return main_kun(diagnostic=True)
    if sys.argv[1:] == ["--kun-alternate"]:
        return main_kun()
    if sys.argv[1:] != ["--live-v2"]:
        print("LIVE_NOT_AUTHORIZED")
        return 2
    try:
        root = Path.cwd().resolve()
        r = command(["git", "rev-parse", "--show-toplevel"], cwd=root)
        if r.returncode or Path(r.stdout.decode().strip()).resolve() != root:
            raise ValueError("run from repository root")
        with tempfile.TemporaryDirectory(prefix="gokboru-provider-") as temp:
            folder = Path(temp)
            config = stage(root, folder)
            check_unused()
            try:
                preflight(folder, config)
            except (ValueError, TypeError, KeyError, OSError, subprocess.SubprocessError):
                post(MARK + "\nPREFLIGHT_FAILED_NO_REQUEST")
                print("PREFLIGHT_FAILED_NO_REQUEST")
                return 2
            env = provider_env(folder)
            reserve()
            post(MARK + "\nSTARTED")
            result = FAILURE
            try:
                r = command([sys.executable, "-I", "-S", "-B", str(folder / "scripts/provider_acceptance.py"), "--live"],
                            env=env, cwd=root, timeout=90)
                result = validate(r.returncode, r.stdout, config)
            except (ValueError, TypeError, KeyError, OSError, subprocess.SubprocessError):
                pass
            post(MARK + "\n" + json.dumps(result, sort_keys=True, separators=(",", ":")))
            print("RECEIPT_POSTED")
            return 0 if result["status"] == "PASS" else 1
    except (ValueError, TypeError, KeyError, OSError, subprocess.SubprocessError):
        print("NOT_VERIFIED_NO_AUTOMATIC_RETRY")
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
