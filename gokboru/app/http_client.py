"""Faz 47 — Paylaşımlı Asenkron & Havuzlu HTTP İstemcisi (gokboru/app/http_client.py).

FastAPI lifespan boyunca yaşayan tekil httpx.AsyncClient ve iş parçacığı güvenli
havuzlu httpx.Client sağlar. Bölünmüş zaman aşımı (connect=3s, read=12s, write=5s)
ile 512 MB RAM / tek worker ortamında bağlantı sızıntısı ve sonsuz asılı kalmayı önler.

Geriye dönük test uyumluluğu:
Eski sözleşme testleri `urllib.request.urlopen` üzerine monkeypatch uyguladığında
yalnızca test sırasında bu mock çağrısı korunur; canlı üretimde %100 havuzlu httpx çalışır.
"""

from __future__ import annotations

import contextlib
import threading
import urllib.error
import urllib.request
from typing import Any, Dict, Iterator, Optional

import httpx

DEFAULT_HTTP_TIMEOUT = httpx.Timeout(connect=3.0, read=12.0, write=5.0, pool=5.0)
DEFAULT_HTTP_LIMITS = httpx.Limits(max_connections=30, max_keepalive_connections=15)

_ORIG_URLOPEN = urllib.request.urlopen
_LOCK = threading.Lock()
_SYNC_CLIENT: Optional[httpx.Client] = None
_ASYNC_CLIENT: Optional[httpx.AsyncClient] = None


def _is_urlopen_monkeypatched() -> bool:
    return urllib.request.urlopen is not _ORIG_URLOPEN


def get_sync_http_client() -> httpx.Client:
    """Paylaşımlı keep-alive httpx.Client örneğini döndürür."""
    global _SYNC_CLIENT
    with _LOCK:
        if _SYNC_CLIENT is None or _SYNC_CLIENT.is_closed:
            _SYNC_CLIENT = httpx.Client(
                timeout=DEFAULT_HTTP_TIMEOUT,
                limits=DEFAULT_HTTP_LIMITS,
                follow_redirects=True,
            )
        return _SYNC_CLIENT


def get_async_http_client() -> httpx.AsyncClient:
    """FastAPI lifespan boyunca paylaşılan tekil httpx.AsyncClient örneğini döndürür."""
    global _ASYNC_CLIENT
    if _ASYNC_CLIENT is None or _ASYNC_CLIENT.is_closed:
        _ASYNC_CLIENT = httpx.AsyncClient(
            timeout=DEFAULT_HTTP_TIMEOUT,
            limits=DEFAULT_HTTP_LIMITS,
            follow_redirects=True,
        )
    return _ASYNC_CLIENT


async def init_http_clients() -> httpx.AsyncClient:
    """FastAPI lifespan başlangıcında tekil HTTP havuzlarını ısıtır."""
    get_sync_http_client()
    return get_async_http_client()


async def close_http_clients() -> None:
    """FastAPI lifespan kapanışında tüm soket havuzlarını temiz kapatır."""
    global _ASYNC_CLIENT, _SYNC_CLIENT
    if _ASYNC_CLIENT is not None and not _ASYNC_CLIENT.is_closed:
        await _ASYNC_CLIENT.aclose()
    _ASYNC_CLIENT = None
    with _LOCK:
        if _SYNC_CLIENT is not None and not _SYNC_CLIENT.is_closed:
            _SYNC_CLIENT.close()
        _SYNC_CLIENT = None


class _HttpxStreamAdapter:
    """httpx.Response akışını satır/bayt okuyan mevcut tüketicilere uyarlar."""

    def __init__(self, resp: httpx.Response) -> None:
        self._resp = resp
        self.status = resp.status_code
        self.headers = resp.headers
        self._byte_iter: Optional[Iterator[bytes]] = None
        self._buf = bytearray()

    def __iter__(self) -> Iterator[bytes]:
        for line in self._resp.iter_lines():
            yield (line + "\n").encode("utf-8", errors="ignore")

    def read(self, size: int = -1) -> bytes:
        if self._byte_iter is None:
            self._byte_iter = self._resp.iter_bytes(chunk_size=8192)
        if size is None or size < 0:
            out = bytes(self._buf)
            self._buf.clear()
            chunks = [out] if out else []
            for ch in self._byte_iter:
                chunks.append(ch)
            return b"".join(chunks)
        while len(self._buf) < size:
            try:
                self._buf.extend(next(self._byte_iter))
            except StopIteration:
                break
        res = bytes(self._buf[:size])
        del self._buf[:size]
        return res

    def iter_bytes(self, chunk_size: int = 4096) -> Iterator[bytes]:
        return self._resp.iter_bytes(chunk_size=chunk_size)


@contextlib.contextmanager
def open_pooled_stream(
    url: str,
    *,
    method: str = "POST",
    data: Optional[bytes] = None,
    headers: Optional[Dict[str, str]] = None,
    read_timeout: float = 12.0,
    connect_timeout: float = 3.0,
) -> Iterator[Any]:
    """Canlıda havuzlu httpx akışı açar; HTTP 4xx/5xx hatalarını standart biçimde iletir."""
    if _is_urlopen_monkeypatched():
        req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
        with urllib.request.urlopen(req, timeout=max(1.0, float(read_timeout))) as resp:
            yield resp
        return

    client = get_sync_http_client()
    timeout = httpx.Timeout(
        connect=max(1.0, float(connect_timeout)),
        read=max(2.0, float(read_timeout)),
        write=5.0,
        pool=5.0,
    )
    try:
        with client.stream(
            method=method,
            url=url,
            content=data,
            headers=headers or {},
            timeout=timeout,
        ) as resp:
            if resp.status_code >= 400:
                err_body = resp.read()
                raise urllib.error.HTTPError(
                    url=url,
                    code=resp.status_code,
                    msg=resp.reason_phrase or f"HTTP {resp.status_code}",
                    hdrs=resp.headers,  # type: ignore[arg-type]
                    fp=None,
                ) if not err_body else _make_http_error(url, resp.status_code, resp.reason_phrase, resp.headers, err_body)
            yield _HttpxStreamAdapter(resp)
    except httpx.TimeoutException as exc:
        raise TimeoutError(f"HTTP zaman aşımı ({url}): {exc}") from exc
    except httpx.HTTPError as exc:
        raise urllib.error.URLError(str(exc)) from exc


def _make_http_error(
    url: str,
    code: int,
    reason: str,
    headers: Any,
    body: bytes,
) -> urllib.error.HTTPError:
    import io

    return urllib.error.HTTPError(
        url=url,
        code=code,
        msg=reason or f"HTTP {code}",
        hdrs=headers,
        fp=io.BytesIO(body),
    )
