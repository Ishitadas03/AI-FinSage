"""
Live Redis 7 Distributed Rate-Limiting Integration Tests.

Requires a live Redis instance via TEST_REDIS_URL, e.g.:
  TEST_REDIS_URL=redis://localhost:6381/0

Skipped automatically when TEST_REDIS_URL is not configured.
"""
from concurrent.futures import ThreadPoolExecutor
import os
import uuid

from fastapi import HTTPException
import pytest
from starlette.requests import Request

import app.core.rate_limiter as rl_mod
from app.core.config import settings
from app.core.rate_limiter import DistributedRateLimiter

TEST_REDIS_URL = os.getenv("TEST_REDIS_URL")

pytestmark = pytest.mark.skipif(
    not TEST_REDIS_URL or not TEST_REDIS_URL.startswith("redis"),
    reason="Set TEST_REDIS_URL to a Redis URL to run live Redis integration tests.",
)


def _fake_request(ip: str = "10.0.0.1") -> Request:
    return Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/api/v1/transactions",
            "headers": [],
            "client": (ip, 50000),
        }
    )


def test_redis7_atomic_lua_multi_worker_shared_limit(monkeypatch):
    monkeypatch.setattr(settings, "REDIS_URL", TEST_REDIS_URL)
    monkeypatch.setattr(rl_mod, "_redis_client", None)
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "DEBUG", False)

    ns = f"mw_{uuid.uuid4().hex[:8]}"
    # Simulate 2 independent worker processes with separate DistributedRateLimiter instances
    worker_1 = DistributedRateLimiter(ns, max_requests=5, window_seconds=60)
    worker_2 = DistributedRateLimiter(ns, max_requests=5, window_seconds=60)
    req = _fake_request()

    def hit(idx: int) -> int:
        limiter = worker_1 if idx % 2 == 0 else worker_2
        try:
            limiter.check_rate_limit(req, subject_id="shared-user", force_in_tests=True)
            return 200
        except HTTPException as exc:
            return exc.status_code

    with ThreadPoolExecutor(max_workers=8) as pool:
        codes = list(pool.map(hit, range(10)))

    assert codes.count(200) == 5
    assert codes.count(429) == 5


def test_redis7_failure_and_recovery_and_missing_url_in_prod(monkeypatch):
    req = _fake_request()
    ns = f"rec_{uuid.uuid4().hex[:8]}"
    limiter = DistributedRateLimiter(ns, max_requests=3, window_seconds=60)

    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "DEBUG", False)

    # 1. Missing REDIS_URL in production -> 503 (never silent in-memory fallback)
    monkeypatch.setattr(settings, "REDIS_URL", None)
    monkeypatch.setattr(rl_mod, "_redis_client", None)
    with pytest.raises(HTTPException) as exc1:
        limiter.check_rate_limit(req, subject_id="u1", force_in_tests=True)
    assert exc1.value.status_code == 503

    # 2. Unreachable Redis in production -> 503
    monkeypatch.setattr(settings, "REDIS_URL", "redis://localhost:6399/0")
    monkeypatch.setattr(rl_mod, "_redis_client", None)
    with pytest.raises(HTTPException) as exc2:
        limiter.check_rate_limit(req, subject_id="u1", force_in_tests=True)
    assert exc2.value.status_code == 503

    # 3. Recovery once live Redis 7 is available
    monkeypatch.setattr(settings, "REDIS_URL", TEST_REDIS_URL)
    monkeypatch.setattr(rl_mod, "_redis_client", None)
    limiter.check_rate_limit(req, subject_id="u1", force_in_tests=True)
    limiter.check_rate_limit(req, subject_id="u1", force_in_tests=True)
    limiter.check_rate_limit(req, subject_id="u1", force_in_tests=True)
    with pytest.raises(HTTPException) as exc3:
        limiter.check_rate_limit(req, subject_id="u1", force_in_tests=True)
    assert exc3.value.status_code == 429
    assert int(exc3.value.headers["Retry-After"]) >= 1
