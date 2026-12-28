"""
Distributed Redis-Backed Rate Limiter (Phase B4).

Uses an atomic Redis Lua token-bucket script (shared Redis TIME clock)
across multiple API workers/serverless instances.
- When REDIS_URL is configured and Redis is unreachable in production, fails closed (503)
  rather than silently degrading to unsafe per-worker in-memory counters.
- When REDIS_URL is not configured, uses a thread-safe in-memory sliding window.
- Bypassed during pytest runs unless force_in_tests=True.
"""
from collections import defaultdict
import logging
import sys
from threading import Lock
import time
from typing import Optional

from fastapi import HTTPException, Request, status

from app.core.config import settings

logger = logging.getLogger(__name__)

RATE_LIMIT_LUA = """
local capacity = tonumber(ARGV[1])
local window_ms = tonumber(ARGV[2]) * 1000
local t = redis.call('TIME')
local now_ms = tonumber(t[1]) * 1000 + math.floor(tonumber(t[2]) / 1000)
local state = redis.call('HMGET', KEYS[1], 'tokens', 'updated_at_ms')
local tokens = tonumber(state[1])
local updated_at_ms = tonumber(state[2])

if tokens == nil then
  tokens = capacity
  updated_at_ms = now_ms
end

local refill_per_ms = capacity / window_ms
local elapsed_ms = math.max(0, now_ms - updated_at_ms)
tokens = math.min(capacity, tokens + elapsed_ms * refill_per_ms)

local allowed = 0
local retry_after = 0
if tokens >= 1 then
  allowed = 1
  tokens = tokens - 1
else
  retry_after = math.ceil((1 - tokens) / refill_per_ms / 1000)
end

redis.call('HSET', KEYS[1], 'tokens', tokens, 'updated_at_ms', now_ms)
redis.call('PEXPIRE', KEYS[1], math.max(window_ms * 2, 1000))
return {allowed, math.floor(tokens), retry_after}
"""

_redis_client = None
_redis_lock = Lock()


def _get_redis_client():
    global _redis_client
    if not settings.REDIS_URL:
        return None
    if _redis_client is None:
        with _redis_lock:
            if _redis_client is None:
                import redis

                _redis_client = redis.Redis.from_url(
                    settings.REDIS_URL,
                    socket_connect_timeout=1.5,
                    socket_timeout=1.5,
                    decode_responses=True,
                )
    return _redis_client


class DistributedRateLimiter:
    """
    Tiered rate limiter supporting Redis Lua token-bucket in production
    and in-memory sliding window when Redis is not configured.
    """

    def __init__(
        self,
        namespace: str,
        max_requests: int,
        window_seconds: int,
        *,
        fail_closed_in_prod: bool = True,
    ):
        self.namespace = namespace
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.fail_closed_in_prod = fail_closed_in_prod
        self._requests: dict[str, list[float]] = defaultdict(list)
        self._lock = Lock()

    def _is_production(self) -> bool:
        return str(getattr(settings, "ENVIRONMENT", "")).lower() == "production" and not getattr(
            settings, "DEBUG", True
        )

    def _check_in_memory(self, key: str) -> None:
        now = time.time()
        with self._lock:
            window_start = now - self.window_seconds
            timestamps = [t for t in self._requests[key] if t > window_start]
            if len(timestamps) >= self.max_requests:
                retry_after = max(1, int(self.window_seconds - (now - timestamps[0])))
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"Rate limit exceeded for {self.namespace}. Please try again in {retry_after} seconds.",
                    headers={"Retry-After": str(retry_after)},
                )
            timestamps.append(now)
            self._requests[key] = timestamps

    def check_rate_limit(
        self,
        request: Request,
        *,
        subject_id: Optional[str] = None,
        force_in_tests: bool = False,
    ) -> None:
        if not force_in_tests and (
            "pytest" in sys.modules or getattr(settings, "ENVIRONMENT", "").lower() == "testing"
        ):
            return

        client_ip = request.client.host if request.client else "127.0.0.1"
        identity = subject_id or client_ip
        key = f"rl:{self.namespace}:{identity}"

        client = _get_redis_client()
        if client is None:
            if self.fail_closed_in_prod and self._is_production():
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Distributed rate limiting requires REDIS_URL in production.",
                )
            self._check_in_memory(key)
            return

        try:
            res = client.eval(RATE_LIMIT_LUA, 1, key, self.max_requests, self.window_seconds)
            allowed = int(res[0])
            retry_after = max(1, int(res[2])) if len(res) > 2 else self.window_seconds
            if not allowed:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"Rate limit exceeded for {self.namespace}. Please try again in {retry_after} seconds.",
                    headers={"Retry-After": str(retry_after)},
                )
            return
        except HTTPException:
            raise
        except Exception as exc:
            logger.warning("Redis rate limiter error for %s: %s", key, exc)
            if self.fail_closed_in_prod and self._is_production():
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Rate limiting service temporarily unavailable.",
                ) from exc

        self._check_in_memory(key)


# Backwards-compatible alias
SimpleRateLimiter = DistributedRateLimiter

# Tiered limiters
auth_rate_limiter = DistributedRateLimiter("auth", max_requests=10, window_seconds=60)
financial_mutation_rate_limiter = DistributedRateLimiter("financial_mutation", max_requests=60, window_seconds=60)
import_rate_limiter = DistributedRateLimiter("bank_import", max_requests=10, window_seconds=3600)
copilot_rate_limiter = DistributedRateLimiter("copilot", max_requests=20, window_seconds=60)
