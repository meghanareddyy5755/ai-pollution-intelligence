"""Thread-safe in-memory TTL cache with optional stale-read fallback."""

from __future__ import annotations

import threading
import time
from typing import Any


class TTLCache:
    """Simple TTL cache that keeps last-known values for graceful external API degradation."""

    def __init__(self, ttl_seconds: int = 300) -> None:
        self.ttl_seconds = ttl_seconds
        self._store: dict[str, tuple[float, Any]] = {}
        self._lock = threading.Lock()

    def get(self, key: str) -> Any | None:
        with self._lock:
            entry = self._store.get(key)
            if not entry:
                return None
            expires_at, value = entry
            if time.monotonic() <= expires_at:
                return value
            return None

    def get_stale(self, key: str) -> Any | None:
        """Return cached value even if expired (used only when live provider fails)."""
        with self._lock:
            entry = self._store.get(key)
            return entry[1] if entry else None

    def set(self, key: str, value: Any, ttl_seconds: int | None = None) -> None:
        ttl = self.ttl_seconds if ttl_seconds is None else ttl_seconds
        with self._lock:
            self._store[key] = (time.monotonic() + ttl, value)
