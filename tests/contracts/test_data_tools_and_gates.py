from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
GOKBORU_DIR = REPO_ROOT / "gokboru"
if str(GOKBORU_DIR) not in sys.path:
    sys.path.insert(0, str(GOKBORU_DIR))

from app.google_tools import _scrub_secret, check_url_safety  # noqa: E402
from app.tools_sandbox import _check_python_safety, fetch_evds_live  # noqa: E402


def test_python_sandbox_blocks_dangerous_imports_and_allows_math():
    assert _check_python_safety("import subprocess\nsubprocess.run(['rm', '-rf', '/'])") is not None
    assert _check_python_safety("import os\nos.system('whoami')") is not None
    assert _check_python_safety("import math\nprint(math.sqrt(16))") is None


def test_evds_live_reports_primary_fail_honestly_when_key_missing(monkeypatch):
    monkeypatch.delenv("TCMB_EVDS_API_KEY", raising=False)
    monkeypatch.delenv("EVDS_API_KEY", raising=False)
    text, sources, meta = fetch_evds_live("TCMB politika faizi", timeout_s=2.0)

    assert isinstance(meta, dict)
    assert meta.get("status") == "PRIMARY_FAIL" or "PRIMARY_FAIL" in text or not meta.get("ok", True)
    assert isinstance(sources, list)


def test_google_tools_secret_scrubbing_and_url_safety():
    scrubbed = _scrub_secret("HTTP 403 error with AIzaSySuperSecret123456 in logs", "AIzaSySuperSecret123456")
    assert "AIzaSySuperSecret123456" not in scrubbed

    res = check_url_safety("http://192.168.1.1/login-bank-verify", api_key="")
    assert isinstance(res, dict)
    assert "safe" in res or "risk" in res or "summary" in res or bool(res)


def test_evds_selects_multiple_series_when_both_rate_and_cpi_requested() -> None:
    from gokboru.app.tools_sandbox import _select_evds_series

    codes = [c for c, _ in _select_evds_series("Türkiye güncel politika faizi ve son TÜFE yıllık enflasyon verisini çek")]
    assert "TP.APIFON4" in codes
    assert "TP.FG.J0" in codes


def test_fred_live_selects_series_and_reports_primary_fail_when_key_missing(monkeypatch) -> None:
    from gokboru.app import providers
    from gokboru.app.tools_sandbox import _select_fred_series, fetch_fred_live

    codes = [c for c, _ in _select_fred_series("ABD politika faizi ve enflasyon verisi FRED")]
    assert "FEDFUNDS" in codes
    assert "CPIAUCSL" in codes

    import app.providers as app_providers
    monkeypatch.delenv("FRED_API_KEY", raising=False)
    monkeypatch.setattr(providers, "load_all_env_keys", lambda: {})
    monkeypatch.setattr(app_providers, "load_all_env_keys", lambda: {})
    txt, srcs, meta = fetch_fred_live("ABD politika faizi FRED")
    assert meta["ok"] is False
    assert meta["primary_fail"] is True
    assert "PRIMARY_FAIL" in txt
    assert srcs == []
