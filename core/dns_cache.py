"""A small bounded, TTL-based cache for upstream DNS answers."""

import time
from collections import OrderedDict
from threading import Lock


class DnsCache:
    """Thread-safe cache keyed by (question name, question type).

    The cache is intentionally small and short-lived: it only avoids
    repeated upstream round-trips for identical questions, and never
    stores anything beyond the raw wire-format answer already obtained
    from the upstream resolver.
    """

    def __init__(self, maxsize: int = 512, ttl: int = 60) -> None:
        if maxsize < 1:
            raise ValueError("maxsize must be positive")
        if ttl < 1:
            raise ValueError("ttl must be positive")
        self.maxsize = maxsize
        self.ttl = ttl
        self._lock = Lock()
        self._entries: "OrderedDict[tuple[str, int], tuple[float, bytes]]" = (
            OrderedDict()
        )

    def get(self, key: tuple[str, int]) -> bytes | None:
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                return None
            expires_at, value = entry
            if expires_at < time.monotonic():
                del self._entries[key]
                return None
            self._entries.move_to_end(key)
            return value

    def set(self, key: tuple[str, int], value: bytes) -> None:
        with self._lock:
            self._entries[key] = (time.monotonic() + self.ttl, value)
            self._entries.move_to_end(key)
            while len(self._entries) > self.maxsize:
                self._entries.popitem(last=False)

    def __len__(self) -> int:
        with self._lock:
            return len(self._entries)
