"""Regression contracts for secret-safe trusted templates and runtime code quarantine."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import importlib
import subprocess

import pytest


@pytest.fixture
def runtime(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "gokboru"))
    chart = importlib.import_module("app.chart_studio")
    tools = importlib.import_module("app.tools_sandbox")
    monkeypatch.setattr(chart, "GOKBORU_ROOT", tmp_path)
    monkeypatch.setattr(chart, "PLOTS_DIR", tmp_path / "static" / "generated_plots")
    monkeypatch.setattr(tools, "APP_DIR", tmp_path)
    monkeypatch.setattr(tools, "BACKUPS_DIR", tmp_path / "backups")
    monkeypatch.setenv("SYNTHETIC_API_KEY", "not-for-child")
    return chart, tools


def test_arbitrary_python_and_self_patch_never_execute(runtime, monkeypatch, tmp_path):
    _, tools = runtime
    source = tmp_path / "db.py"
    source.write_text("original", encoding="utf-8")
    marker = tmp_path / "marker"
    code = f"from pathlib import Path; Path({str(marker)!r}).touch()"
    run = Mock(side_effect=AssertionError("untrusted subprocess"))
    monkeypatch.setattr(subprocess, "run", run)
    result = tools.run_python_sandbox(code, plots_output_dir=tmp_path / "plots")
    assert result["ok"] is False and result["error_code"] == "ISOLATION_REQUIRED"
    for apply in (False, True):
        result = tools.test_and_apply_code_patch("db.py", code, apply_if_valid=apply)
        assert result["ok"] is False and result["applied"] is False
    run.assert_not_called()
    assert not marker.exists()
    assert source.read_text() == "original"
    assert not (tmp_path / "plots").exists()
    assert not (tmp_path / "backups").exists()


def test_raw_chart_code_and_unknown_template_refused(runtime, monkeypatch):
    chart, _ = runtime
    run = Mock(side_effect=AssertionError("untrusted subprocess"))
    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(TypeError):
        chart._run_scientific_sandbox("print('arbitrary')")
    for template_id, request in [("unknown", "print('arbitrary')"), ("islm", "Solow çiz")]:
        assert chart._run_scientific_sandbox(template_id=template_id, user_message=request)["ok"] is False
    run.assert_not_called()


def test_non_template_chart_does_not_request_or_run_python(runtime, monkeypatch):
    chart, _ = runtime
    studio = chart.ChartStudio(router=SimpleNamespace(keys={}))
    generator = Mock(side_effect=AssertionError("must not request arbitrary Python"))
    monkeypatch.setattr(studio, "_generate_or_revise_code", generator)
    monkeypatch.setattr(chart, "should_use_svg_diagram", lambda *a, **k: False)
    monkeypatch.setattr(subprocess, "run", Mock(side_effect=AssertionError("untrusted subprocess")))
    events = list(studio.generate_chart_stream("TPL, MPL ve APL üretim eğrileri çiz"))
    result = dict(events)["result"]
    assert result["ok"] is False and result["engine"] == "execution-isolation-required"
    generator.assert_not_called()


def test_svg_route_still_reachable(runtime, monkeypatch):
    chart, _ = runtime
    studio = chart.ChartStudio(router=SimpleNamespace(keys={}))
    monkeypatch.setattr(chart, "should_use_svg_diagram", lambda *a, **k: True)
    expected = [("result", {"ok": True, "plots": ["synthetic.svg"]})]
    svg = Mock(return_value=iter(expected))
    monkeypatch.setattr(studio, "_generate_svg_stream", svg)
    assert list(studio.generate_chart_stream("Venn diyagramı çiz")) == expected
    svg.assert_called_once()


def test_verified_template_failure_does_not_switch_to_untrusted_code(runtime, monkeypatch):
    chart, _ = runtime
    studio = chart.ChartStudio(router=SimpleNamespace(keys={}))
    monkeypatch.setattr(chart, "_run_scientific_sandbox", lambda **kwargs: {"ok": False})
    monkeypatch.setattr(studio, "_generate_or_revise_code", Mock(side_effect=AssertionError("fallback")))
    result = dict(studio.generate_chart_stream("IS-LM grafiği çiz"))["result"]
    assert result["ok"] is False and result["plots"] == []


@pytest.mark.parametrize("template_id,prompt", [
    ("islm", "IS-LM grafiğini çiz"),
    ("phillips", "Phillips eğrisi çiz, doğal işsizlik 6"),
    ("solow", "Solow modeli çiz"),
    ("adas", "AD-AS grafiği çiz"),
    ("edgeworth", "Edgeworth kutusunu çiz"),
    ("monopoly_monopolistic", "Tekel kısa dönem grafik çiz"),
])
def test_real_template_renderer_uses_fixed_source_and_clean_env(runtime, monkeypatch, tmp_path,
                                                                 template_id, prompt):
    chart, _ = runtime
    original = subprocess.run
    called = []
    marker = tmp_path / "marker"
    # This inert text must not enter the generated program as executable source.
    prompt += f" ; print('UNTRUSTED_MARKER'); Path({str(marker)!r}).touch()"
    def inspect(command, **kwargs):
        called.append(True)
        assert set(kwargs["env"]) == {"PATH", "HOME", "MPLCONFIGDIR", "MPLBACKEND", "TMPDIR", "LANG"}
        assert "SYNTHETIC_API_KEY" not in kwargs["env"]
        assert command[1:3] == ["-I", "-B"]
        assert Path(kwargs["cwd"]) == Path(command[-1]).parent
        assert "UNTRUSTED_MARKER" not in Path(command[-1]).read_text()
        return original(command, **kwargs)
    monkeypatch.setattr(subprocess, "run", inspect)
    if template_id == "islm":
        studio = chart.ChartStudio(router=SimpleNamespace(keys={}))
        result = dict(studio.generate_chart_stream(prompt))["result"]
        assert result["engine"] == "layer1-econ-template+sympy:islm"
        assert result["vision_report"]["sympy_verified"] is True
        proof = result["vision_report"]["proof"]
    else:
        result = chart._run_scientific_sandbox(template_id=template_id, user_message=prompt)
        proof = result["proof"]
    assert called == [True]
    assert result["ok"], result["stderr"]
    assert proof["verified"] is True
    assert len(result["plots"]) == 1
    png = chart._resolve_plot_path(result["plots"][0])
    assert png.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    assert png.stat().st_size > 8000
    assert not marker.exists()
