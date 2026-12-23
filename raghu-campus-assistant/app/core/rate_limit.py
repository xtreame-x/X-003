from __future__ import annotations

import hashlib
import secrets
import threading
import time
from collections import OrderedDict, deque


class EphemeralRateLimiter:
    """Sliding-window in-memory rate limiter using a salted ephemeral key hash.

    Bounded by `max_buckets` so distributed floods cannot exhaust RAM, and
    never retains raw IP addresses on disk or long-term.
    """

    def __init__(self, max_buckets: int = 10_000) -> None:
        self._salt = secrets.token_bytes(16)
        self._max_buckets = max_buckets
        self._buckets: OrderedDict[str, deque[float]] = OrderedDict()
        self._lock = threading.Lock()
        self._last_cleanup = time.monotonic()

    def _hash_key(self, namespace: str, raw_key: str) -> str:
        h = hashlib.blake2b(digest_size=16, key=self._salt)
        h.update(f"{namespace}:{raw_key}".encode("utf-8", errors="ignore"))
        return h.hexdigest()

    def allow(self, namespace: str, raw_key: str, limit: int, window_seconds: int = 60) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - window_seconds
        key = self._hash_key(namespace, raw_key)

        with self._lock:
            if now - self._last_cleanup > 120:
                stale_keys = [k for k, dq in self._buckets.items() if not dq or dq[-1] < cutoff]
                for k in stale_keys:
                    del self._buckets[k]
                self._last_cleanup = now

            bucket = self._buckets.get(key)
            if bucket is None:
                if len(self._buckets) >= self._max_buckets:
                    self._buckets.popitem(last=False)
                bucket = deque()
                self._buckets[key] = bucket
            else:
                self._buckets.move_to_end(key)

            while bucket and bucket[0] < cutoff:
                bucket.popleft()

            if len(bucket) >= limit:
                retry_after = max(1, int(window_seconds - (now - bucket[0])) + 1)
                return False, retry_after

            bucket.append(now)
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()
