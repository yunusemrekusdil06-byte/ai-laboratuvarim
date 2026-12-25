"""Faz 48 — Sohbet Bazlı Kilitleme (gokboru/app/chat_lock.py).

Aynı chat_id için eşzamanlı gelen isteklerin veritabanında yetim kullanıcı mesajı
veya üst üste binmiş asistan balonları oluşturmasını engeller.
"""

from __future__ import annotations

import asyncio
import threading
from typing import Dict

_REGISTRY_GUARD = threading.Lock()
_THREAD_LOCKS: Dict[int, threading.RLock] = {}
_ASYNC_LOCKS: Dict[int, asyncio.Lock] = {}


def get_chat_thread_lock(chat_id: int) -> threading.RLock:
    """Verilen chat_id için iş parçacığı güvenli yeniden girilebilir kilit döndürür."""
    cid = int(chat_id)
    with _REGISTRY_GUARD:
        lock = _THREAD_LOCKS.get(cid)
        if lock is None:
            lock = threading.RLock()
            _THREAD_LOCKS[cid] = lock
        return lock


def get_chat_async_lock(chat_id: int) -> asyncio.Lock:
    """Verilen chat_id için asenkron asyncio.Lock döndürür."""
    cid = int(chat_id)
    with _REGISTRY_GUARD:
        lock = _ASYNC_LOCKS.get(cid)
        if lock is None:
            lock = asyncio.Lock()
            _ASYNC_LOCKS[cid] = lock
        return lock


def clear_chat_locks() -> None:
    """Test izolasyonu için kilit kayıtlarını temizler."""
    with _REGISTRY_GUARD:
        _THREAD_LOCKS.clear()
        _ASYNC_LOCKS.clear()
