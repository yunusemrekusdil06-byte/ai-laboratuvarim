"""Faz 73 — Atıf Doğrulama & Hayalet Kaynak Engeli (gokboru/app/citation_guard.py).

Yanıt taslağındaki satır içi kaynak numaralarını (`[1]`), DOI kimliklerini
(`10.xxxx/...`) ve URL'leri doğrulanmış izinli kaynak listesiyle karşılaştırır;
uydurma (hayalet) atıf veya DOI sızıntısını yayınlanmadan yakalar.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, List, Set, Tuple

_BRACKET_CITE_RE = re.compile(r"\[(\d{1,3})\]")
_DOI_RE = re.compile(r"\b(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)\b")
_URL_RE = re.compile(r"https?://[^\s)\]>\"']+")


@dataclass(frozen=True)
class CitationAuditResult:
    valid: bool
    unknown_ids: Tuple[str, ...]
    unknown_dois: Tuple[str, ...]
    unknown_urls: Tuple[str, ...]


def audit_citations(
    answer_text: str,
    *,
    allowed_ids: Iterable[str] = (),
    allowed_dois: Iterable[str] = (),
    allowed_urls: Iterable[str] = (),
) -> CitationAuditResult:
    txt = answer_text or ""
    ok_ids: Set[str] = {str(x).strip() for x in allowed_ids}
    ok_dois: Set[str] = {str(x).strip().lower().rstrip(".,;:") for x in allowed_dois}
    ok_urls: Set[str] = {str(x).strip().rstrip(".,;:") for x in allowed_urls}

    bad_ids: List[str] = []
    for m in _BRACKET_CITE_RE.finditer(txt):
        cid = m.group(1)
        if cid not in ok_ids and cid not in bad_ids:
            bad_ids.append(cid)

    bad_dois: List[str] = []
    for m in _DOI_RE.finditer(txt):
        doi = m.group(1).strip().lower().rstrip(".,;:")
        if doi not in ok_dois and doi not in bad_dois:
            bad_dois.append(doi)

    bad_urls: List[str] = []
    for m in _URL_RE.finditer(txt):
        url = m.group(0).strip().rstrip(".,;:")
        if url not in ok_urls and url not in bad_urls:
            bad_urls.append(url)

    valid = (len(bad_ids) == 0) and (len(bad_dois) == 0) and (len(bad_urls) == 0)
    return CitationAuditResult(
        valid=valid,
        unknown_ids=tuple(bad_ids),
        unknown_dois=tuple(bad_dois),
        unknown_urls=tuple(bad_urls),
    )
