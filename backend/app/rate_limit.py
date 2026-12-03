from __future__ import annotations

import time
from collections import defaultdict, deque
from typing import Deque, Dict, Tuple

from fastapi import Request


class SlidingWindowRateLimiter:
    """Lightweight in-memory per-IP hourly rate limiter for public deployment."""

    def __init__(self, window_seconds: int = 3600) -> None:
        self.window_seconds = window_seconds
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)

    @staticmethod
    def extract_client_ip(request: Request) -> str:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
        real_ip = request.headers.get("x-real-ip")
        if real_ip:
            return real_ip.strip()
        if request.client and request.client.host:
            return request.client.host
        return "unknown"

    def check_and_consume(self, ip: str, cost: int, limit: int) -> Tuple[bool, int]:
        """Return (allowed, remaining_quota). If limit <= 0, rate limiting is disabled."""
        if limit <= 0:
            return True, 999999

        now = time.monotonic()
        cutoff = now - self.window_seconds
        bucket = self._hits[ip]
        while bucket and bucket[0] < cutoff:
            bucket.popleft()

        used = len(bucket)
        if used + cost > limit:
            return False, max(0, limit - used)

        for _ in range(max(1, cost)):
            bucket.append(now)
        return True, max(0, limit - len(bucket))


rate_limiter = SlidingWindowRateLimiter(window_seconds=3600)
