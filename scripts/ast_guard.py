from __future__ import annotations

import ast
import stat
import sys
import warnings
from collections.abc import Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCAN_DIRS = (Path("gokboru/app"), Path("scripts"), Path("tests/contracts"))
EXCLUDED_NAMES = {".venv", "__pycache__", "uploads"}
PYTEST_BYPASSES = {
    "pytest.skip",
    "pytest.xfail",
    "pytest.importorskip",
    "pytest.mark.skip",
    "pytest.mark.skipif",
    "pytest.mark.xfail",
}


def excluded(name: str) -> bool:
    return name in EXCLUDED_NAMES or name.startswith(".env")


def sources(root: Path, scope: Path, findings: list[str]) -> Iterator[Path]:
    base = root
    for part in scope.parts:
        base /= part
        try:
            mode = base.lstat().st_mode
        except FileNotFoundError:
            findings.append(f"{scope}: MISSING_SCOPE")
            return
        except OSError:
            findings.append(f"{base.relative_to(root)}: UNREADABLE_SCOPE")
            return
        if stat.S_ISLNK(mode):
            findings.append(f"{base.relative_to(root)}: OUT_OF_SCOPE_SYMLINK")
            return
        if not stat.S_ISDIR(mode):
            findings.append(f"{base.relative_to(root)}: INVALID_SCOPE")
            return

    pending = [base]
    while pending:
        directory = pending.pop()
        try:
            entries = sorted(directory.iterdir())
        except OSError:
            findings.append(f"{directory.relative_to(root)}: UNREADABLE_SCOPE")
            continue
        for path in entries:
            if excluded(path.name):
                continue
            relative = path.relative_to(root)
            try:
                mode = path.lstat().st_mode
            except OSError:
                findings.append(f"{relative}: UNREADABLE_ENTRY")
                continue
            if stat.S_ISLNK(mode):
                try:
                    target = path.resolve(strict=True).relative_to(base)
                    if any(excluded(part) for part in target.parts):
                        raise ValueError
                    if not (base / target).is_dir() and target.suffix != ".py":
                        raise ValueError
                except (OSError, RuntimeError, ValueError):
                    findings.append(f"{relative}: OUT_OF_SCOPE_SYMLINK")
                # The physical target is visited through its own path.
            elif stat.S_ISDIR(mode):
                pending.append(path)
            elif path.suffix == ".py":
                if stat.S_ISREG(mode):
                    yield path
                else:
                    findings.append(f"{relative}: UNREADABLE_SOURCE")


def pytest_references(tree: ast.AST) -> Iterator[tuple[int, str]]:
    aliases = {"pytest": "pytest"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for name in node.names:
                if name.name == "pytest":
                    aliases[name.asname or name.name] = "pytest"
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module == "pytest":
            for name in node.names:
                aliases[name.asname or name.name] = f"pytest.{name.name}"

    for node in ast.walk(tree):
        if not isinstance(node, (ast.Attribute, ast.Name)):
            continue
        parts = []
        current = node
        while isinstance(current, ast.Attribute):
            parts.append(current.attr)
            current = current.value
        if isinstance(current, ast.Name) and current.id in aliases:
            reference = ".".join([aliases[current.id], *reversed(parts)])
            if reference in PYTEST_BYPASSES:
                yield node.lineno, reference.rsplit(".", 1)[-1].upper()


def check_file(path: Path, root: Path, *, contract: bool) -> list[str]:
    filename = str(path.relative_to(root))
    try:
        source = path.read_bytes()
    except OSError:
        return [f"{filename}: UNREADABLE_SOURCE"]

    # Compiler warnings can display source lines. Report only file and position.
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        warnings.simplefilter("ignore", DeprecationWarning)
        try:
            tree = ast.parse(source, filename=filename)
        except (SyntaxError, ValueError, RecursionError) as error:
            return [f"{filename}:{getattr(error, 'lineno', 0) or 0}: PARSE_ERR"]
        try:
            compile(tree, filename, "exec", dont_inherit=True)
        except (SyntaxError, ValueError, RecursionError) as error:
            return [f"{filename}:{getattr(error, 'lineno', 0) or 0}: COMPILE_ERR"]

    findings: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Assert):
            test = node.test
            if isinstance(test, ast.Constant) and test.value is True:
                findings.append(f"{filename}:{node.lineno}: FORBIDDEN_ASSERT_TRUE")
    if contract:
        findings.extend(
            f"{filename}:{lineno}: FORBIDDEN_TEST_SKIP_{name}"
            for lineno, name in pytest_references(tree)
        )
    return findings


def main(root: Path = ROOT) -> int:
    findings: list[str] = []
    counts: dict[Path, int] = {}
    for scope in SCAN_DIRS:
        findings_before_scan = len(findings)
        paths = list(sources(root, scope, findings))
        counts[scope] = len(paths)
        if not paths and len(findings) == findings_before_scan:
            findings.append(f"{scope}: EMPTY_SCOPE")
        for path in paths:
            findings.extend(check_file(path, root, contract=scope == Path("tests/contracts")))

    if findings:
        print("AST_GUARD_FAIL")
        for finding in findings:
            print(finding)
        return 1
    print(f"AST_GUARD_OK {sum(counts.values())} Python dosyası")
    for scope, count in counts.items():
        print(f"{scope}: {count}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
