"""Test the acceptance harness itself, including fail-closed asset staging."""
import importlib
from pathlib import Path

import pytest


@pytest.fixture
def harness(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2]))
    return importlib.import_module("scripts.isolated_http_acceptance")


@pytest.mark.parametrize("html,css", [
    ('<script src="https://example.invalid/a.js"></script>', ""),
    ('<script src="/static/missing.js"></script>', ""),
    ('<link href="/static/style.css">', "body {src:url(../private.woff2)}"),
    ('<link href="/static/style.css">', "body {src:url(https://example.invalid/font.woff2)}"),
    ('<link href="/static/style.css">', "body {src:url(/private.woff2)}"),
    ("<html></html>", ""),
])
def test_missing_or_external_assets_fail(harness, tmp_path, html, css):
    source = tmp_path / "source"
    source.mkdir()
    (source / "index.html").write_text(html)
    (source / "style.css").write_text(css)
    (tmp_path / "private.woff2").write_bytes(b"synthetic")
    with pytest.raises(ValueError):
        harness.stage_assets(source, tmp_path / "staged")


def test_declared_assets_only(harness, tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "index.html").write_text('<link href="/static/style.css?v=1">')
    (source / "style.css").write_text("body {src:url(fonts/a.woff2)}")
    (source / "fonts").mkdir()
    (source / "fonts/a.woff2").write_bytes(b"synthetic")
    (source / "not-referenced.js").write_text("not staged")
    dest = tmp_path / "staged"
    assert set(harness.stage_assets(source, dest)) == {"index.html", "style.css", "fonts/a.woff2"}
    assert not (dest / "not-referenced.js").exists()


def test_symlink_outside_source_rejected(harness, tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "index.html").write_text('<script src="/static/a.js"></script>')
    (tmp_path / "private.js").write_text("synthetic")
    (source / "a.js").symlink_to(tmp_path / "private.js")
    with pytest.raises(ValueError):
        harness.stage_assets(source, tmp_path / "staged")


def test_real_loopback_http_acceptance(harness):
    result = harness.run()
    assert result["status"] == "PASS"
    assert result["http_api"] == 3 and result["http_static"] > 1
    assert result["blocked_routes"] == 8
    assert result["synthetic_db_unchanged"] and result["synthetic_db_hygiene"] == 2
    assert result["live_provider_calls"] == 0
