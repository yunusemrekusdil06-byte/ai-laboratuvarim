import runpy
import subprocess
import sys
from pathlib import Path

import pytest


GUARD = Path(__file__).resolve().parents[2] / "scripts" / "ast_guard.py"
SCOPES = ("gokboru/app", "scripts", "tests/contracts")


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    for scope in SCOPES:
        directory = root / scope
        directory.mkdir(parents=True)
        (directory / "sample.py").write_text(
            "raise RuntimeError('source must never be executed')\n", encoding="utf-8"
        )
    return root


def run_guard(repo):
    return subprocess.run(
        [
            sys.executable,
            "-IB",
            "-c",
            "import runpy, sys; from pathlib import Path; "
            "raise SystemExit(runpy.run_path(sys.argv[1])['main'](Path(sys.argv[2])))",
            str(GUARD),
            str(repo),
        ],
        cwd=repo,
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )


def assert_failure(result, finding):
    assert result.returncode == 1, (result.stdout, result.stderr)
    assert "AST_GUARD_FAIL" in result.stdout
    assert finding in result.stdout
    assert "AST_GUARD_OK" not in result.stdout


def test_counts_valid_sources_without_executing_them(repo):
    nested = repo / "gokboru/app/nested"
    nested.mkdir()
    (nested / "encoded.py").write_bytes(b"# coding: latin-1\nvalue = '\xe9'\n")
    (repo / "scripts/.env.py").write_text("invalid !\n", encoding="utf-8")
    uploads = repo / "gokboru/uploads"
    uploads.mkdir()
    (uploads / "archive.py").write_text("invalid !\n", encoding="utf-8")

    result = run_guard(repo)

    assert result.returncode == 0, (result.stdout, result.stderr)
    assert result.stdout.splitlines() == [
        "AST_GUARD_OK 4 Python dosyası",
        "gokboru/app: 2",
        "scripts: 1",
        "tests/contracts: 1",
    ]


@pytest.mark.parametrize(
    ("source", "error"),
    [("def invalid(:\n", "PARSE_ERR"), ("return 1\n", "COMPILE_ERR")],
)
def test_rejects_invalid_python(repo, source, error):
    (repo / "gokboru/app/sample.py").write_text(source, encoding="utf-8")

    assert_failure(run_guard(repo), f"gokboru/app/sample.py:1: {error}")


@pytest.mark.parametrize("scope", SCOPES)
@pytest.mark.parametrize("missing", [False, True])
def test_requires_python_in_each_scope(repo, scope, missing):
    directory = repo / scope
    (directory / "sample.py").unlink()
    if missing:
        directory.rmdir()
    else:
        (directory / "notes.txt").touch()

    error = "MISSING_SCOPE" if missing else "EMPTY_SCOPE"
    assert_failure(run_guard(repo), f"{scope}: {error}")


@pytest.mark.parametrize("link_type", ["file", "directory", "scope_parent"])
def test_rejects_external_symlinks(repo, link_type):
    outside = repo.parent / "outside"
    outside.mkdir()
    outside_source = outside / "sample.py"
    outside_source.write_text("invalid !\n", encoding="utf-8")
    if link_type == "scope_parent":
        (repo / "gokboru").rename(repo.parent / "original")
        link = repo / "gokboru"
    elif link_type == "directory":
        link = repo / "scripts/external"
    else:
        link = repo / "scripts/external.py"
    link.symlink_to(outside_source if link_type == "file" else outside)

    result = run_guard(repo)

    assert_failure(result, f"{link.relative_to(repo)}: OUT_OF_SCOPE_SYMLINK")
    assert "PARSE_ERR" not in result.stdout


def test_counts_an_internal_symlink_target_once(repo):
    (repo / "scripts/alias.py").symlink_to("sample.py")

    result = run_guard(repo)

    assert result.returncode == 0, (result.stdout, result.stderr)
    assert "AST_GUARD_OK 3 Python dosyası" in result.stdout
    assert "scripts: 1" in result.stdout.splitlines()


def test_rejects_unreadable_source(repo, monkeypatch, capsys):
    main = runpy.run_path(str(GUARD))["main"]
    unreadable = repo / "gokboru/app/sample.py"
    read_bytes = Path.read_bytes

    def deny_read(path):
        if path == unreadable:
            raise PermissionError(path)
        return read_bytes(path)

    monkeypatch.setattr(Path, "read_bytes", deny_read)

    assert main(repo) == 1
    output = capsys.readouterr().out
    assert "gokboru/app/sample.py: UNREADABLE_SOURCE" in output
    assert "AST_GUARD_OK" not in output


def test_allows_application_skip_methods(repo):
    source = "workflow.skip()\nworkflow.xfail()\nimport pytest\npytest.skip()\n"
    (repo / "gokboru/app/sample.py").write_text(source, encoding="utf-8")
    (repo / "tests/contracts/sample.py").write_text("workflow.skip()\n", encoding="utf-8")

    result = run_guard(repo)

    assert result.returncode == 0, (result.stdout, result.stderr)


def test_allows_successful_script_exit(repo):
    (repo / "scripts/sample.py").write_text("import sys\nsys.exit(0)\n", encoding="utf-8")

    result = run_guard(repo)

    assert result.returncode == 0, (result.stdout, result.stderr)


def test_rejects_assert_true(repo):
    (repo / "tests/contracts/sample.py").write_text(
        "def test_case():\n    assert True\n", encoding="utf-8"
    )

    assert_failure(run_guard(repo), "tests/contracts/sample.py:2: FORBIDDEN_ASSERT_TRUE")


@pytest.mark.parametrize(
    ("source", "action"),
    [
        ("import pytest\n@pytest.mark.skip\ndef test_case(): pass\n", "SKIP"),
        ("import pytest as pt\n@pt.mark.skipif(True)\ndef test_case(): pass\n", "SKIPIF"),
        ("from pytest import mark as marks\n@marks.xfail()\ndef test_case(): pass\n", "XFAIL"),
        ("import pytest\npytest.importorskip('example')\n", "IMPORTORSKIP"),
        ("from pytest import importorskip as optional\noptional('example')\n", "IMPORTORSKIP"),
        ("import pytest as pt\npt.skip('reason')\n", "SKIP"),
        ("from pytest import xfail as expected_failure\nexpected_failure('reason')\n", "XFAIL"),
    ],
)
def test_rejects_static_pytest_bypasses(repo, source, action):
    (repo / "tests/contracts/sample.py").write_text(source, encoding="utf-8")

    assert_failure(run_guard(repo), f"tests/contracts/sample.py:2: FORBIDDEN_TEST_SKIP_{action}")
