"""
GÖKBÖRÜ AI — Üretim Veritabanı Yazma Koruması (db_guard.py)
Dosya: gokboru/app/db_guard.py

Test, CI ve denetim sunucularının üretim veritabanına (`gokboru/gokboru.db` ile
`-wal` / `-shm` eşlikçilerine) yanlışlıkla bağlanmasını veya yazmasını mekanik
olarak engeller.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Mapping, Optional, Union
from urllib.parse import unquote, urlsplit


PRODUCTION_DB_PATH: Path = (Path(__file__).resolve().parents[1] / "gokboru.db").resolve()

_TRUTHY_FLAGS = frozenset({"1", "true", "yes", "on"})
_GUARD_ENV_FLAGS = (
    "GOKBORU_TEST_MODE",
    "GOKBORU_DB_GUARD",
    "GOKBORU_AUDIT_MODE",
    "CI",
)


class ProductionDBAccessError(RuntimeError):
    """Test veya denetim bağlamında üretim veritabanına erişim engellendiğinde fırlatılır."""


def _is_truthy(value: Optional[str]) -> bool:
    return (value or "").strip().lower() in _TRUTHY_FLAGS


def is_test_or_audit_context(env: Optional[Mapping[str, str]] = None) -> bool:
    """Aktif sürecin test, CI veya denetim bağlamında çalışıp çalışmadığını belirler."""
    source = os.environ if env is None else env
    if (source.get("PYTEST_CURRENT_TEST") or "").strip():
        return True
    for flag in _GUARD_ENV_FLAGS:
        if _is_truthy(source.get(flag)):
            return True
    if env is None and "pytest" in sys.modules:
        return True
    return False


def _normalize_sqlite_target(db_path: Union[str, Path]) -> Optional[Path]:
    """SQLite yolunu (URI ve symlink dahil) çözümlenmiş Path'e çevirir; bellek DB için None döner."""
    raw = str(db_path).strip()
    if not raw or raw == ":memory:":
        return None

    lowered = raw.lower()
    if lowered.startswith("file:"):
        parsed = urlsplit(raw)
        uri_path = unquote(parsed.path or "")
        if uri_path == ":memory:" or "mode=memory" in (parsed.query or "").lower():
            return None
        if not uri_path:
            return None
        candidate = Path(uri_path)
    else:
        candidate = Path(raw)

    return candidate.expanduser().resolve(strict=False)


def _production_targets(prod_path: Optional[Path] = None) -> tuple[Path, Path, Path]:
    base = (prod_path or PRODUCTION_DB_PATH).expanduser().resolve(strict=False)
    return (
        base,
        base.with_name(f"{base.name}-wal"),
        base.with_name(f"{base.name}-shm"),
    )


def is_production_db_path(
    db_path: Union[str, Path],
    *,
    prod_path: Optional[Path] = None,
) -> bool:
    """Verilen yolun üretim DB dosyası veya WAL/SHM eşlikçisi olup olmadığını doğrular."""
    resolved = _normalize_sqlite_target(db_path)
    if resolved is None:
        return False
    return resolved in _production_targets(prod_path)


def assert_safe_db_path(
    db_path: Union[str, Path],
    *,
    env: Optional[Mapping[str, str]] = None,
    strict: bool = False,
    prod_path: Optional[Path] = None,
) -> str:
    """Test/denetim bağlamında üretim DB yoluna erişimi mekanik olarak reddeder."""
    guarded = strict or is_test_or_audit_context(env)
    if guarded and is_production_db_path(db_path, prod_path=prod_path):
        target = (prod_path or PRODUCTION_DB_PATH).expanduser().resolve(strict=False)
        raise ProductionDBAccessError(
            f"Üretim veritabanı koruması aktif: test/denetim bağlamında '{target}' "
            "yoluna erişim engellendi. Geçici/izole bir veritabanı yolu veya ':memory:' kullanın."
        )
    return str(db_path)


def resolve_safe_db_path(
    default_path: Union[str, Path],
    *,
    env: Optional[Mapping[str, str]] = None,
    strict: bool = False,
    prod_path: Optional[Path] = None,
) -> str:
    """GOKBORU_DB_PATH geçersiz kılmasını uygular ve yolun güvenli olduğunu doğrular."""
    source = os.environ if env is None else env
    override = (source.get("GOKBORU_DB_PATH") or "").strip()
    chosen: Union[str, Path] = override if override else default_path
    return assert_safe_db_path(chosen, env=source, strict=strict, prod_path=prod_path)
