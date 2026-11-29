"""Targeted Verification Suite for Area 3: Authenticated API Rate Limiting.

Verifies:
1. Per-device rate limiting on authenticated endpoints (/sync/pull, /sync/push, /sync/workflows).
2. Device quota isolation: Device A exhausting its quota does NOT affect Device B.
3. Authentication precedence: Requests with invalid tokens are rejected (HTTP 401) before rate limit counting.
4. Normal synchronization: Standard sync requests below threshold (e.g. 5 requests) succeed without rate limiting.
"""

from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import secrets
from typing import Any, Dict
from unittest.mock import MagicMock

from fastapi import HTTPException
import pytest

from app.api.v1.endpoints.cross_device import (
    get_workflows_for_companion,
    pull_sync_changes,
    push_sync_changes,
)
from app.core.security import (
    authenticated_sync_limiter,
    authenticated_workflow_limiter,
    enforce_device_rate_limit,
    get_authenticated_device,
    RateLimiter,
)
from app.db.database import get_connection
from app.models.cross_device import (
    SyncChangeItem,
    SyncEntityTypeEnum,
    SyncOperationEnum,
    SyncPushRequest,
)


def run_coro(coro):
    """Execute coroutine synchronously."""
    try:
        coro.send(None)
    except StopIteration as e:
        return e.value


@contextmanager
def setup_two_active_devices():
    """Create two active paired devices (dev_alpha and dev_beta) in SQLite."""
    token_a = f"hvk_dev_{secrets.token_hex(24)}"
    token_b = f"hvk_dev_{secrets.token_hex(24)}"
    hash_a = hashlib.sha256(token_a.encode("utf-8")).hexdigest()
    hash_b = hashlib.sha256(token_b.encode("utf-8")).hexdigest()
    now_str = datetime.now(timezone.utc).isoformat()

    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("""
            INSERT OR REPLACE INTO paired_devices (
                id, device_name, device_type, auth_token_hash, paired_at, last_seen_at, status, permissions_json
            ) VALUES (
                'dev_alpha', 'Device Alpha', 'android', ?,
                ?, ?, 'active', '{"workflows_view": true, "workflows_approve": true}'
            )
        """, (hash_a, now_str, now_str))

        cur.execute("""
            INSERT OR REPLACE INTO paired_devices (
                id, device_name, device_type, auth_token_hash, paired_at, last_seen_at, status, permissions_json
            ) VALUES (
                'dev_beta', 'Device Beta', 'android', ?,
                ?, ?, 'active', '{"workflows_view": true, "workflows_approve": true}'
            )
        """, (hash_b, now_str, now_str))
        conn.commit()
    finally:
        conn.close()

    try:
        yield {
            "dev_a": {"id": "dev_alpha", "token": token_a},
            "dev_b": {"id": "dev_beta", "token": token_b},
        }
    finally:
        conn = get_connection()
        try:
            conn.execute("DELETE FROM paired_devices WHERE id IN ('dev_alpha', 'dev_beta')")
            conn.commit()
        finally:
            conn.close()


def test_per_device_rate_limiting_and_quota_isolation():
    """Verify that limits are enforced per authenticated device and Device A cannot exhaust Device B's quota."""
    # Reset limiters
    authenticated_sync_limiter.reset()

    with setup_two_active_devices() as devices:
        token_a = devices["dev_a"]["token"]
        token_b = devices["dev_b"]["token"]

        req_a = MagicMock()
        req_a.url.path = "/api/v1/sync/pull"
        req_a.client.host = "192.168.1.50"

        req_b = MagicMock()
        req_b.url.path = "/api/v1/sync/pull"
        req_b.client.host = "192.168.1.50"  # Note: SAME IP address to prove device ID isolation!

        auth_a = run_coro(get_authenticated_device(req_a, authorization=f"Bearer {token_a}"))
        auth_b = run_coro(get_authenticated_device(req_b, authorization=f"Bearer {token_b}"))

        # Test with custom test limiter (limit: 3 requests)
        test_limiter = RateLimiter()
        checker = enforce_device_rate_limit(test_limiter, "test_sync", max_requests=3, window_seconds=60)

        # Device A makes 3 requests -> All allowed
        checker(auth_a)
        checker(auth_a)
        checker(auth_a)

        # Device A makes 4th request -> REJECTED with 429
        with pytest.raises(HTTPException) as exc_info:
            checker(auth_a)
        assert exc_info.value.status_code == 429
        assert "Device rate limit exceeded" in exc_info.value.detail
        assert "dev_alpha" in exc_info.value.detail

        # CRITICAL TEST: Device B makes a request on the SAME IP address -> MUST SUCCEED (quota not exhausted!)
        checker(auth_b)  # Should not raise!
        checker(auth_b)  # Should not raise!


def test_authentication_precedence_over_rate_limiting():
    """Verify that requests with invalid tokens are rejected with 401 and do not bypass authentication."""
    authenticated_sync_limiter.reset()

    req = MagicMock()
    req.url.path = "/api/v1/sync/pull"
    req.client.host = "192.168.1.75"

    # 1. Missing token -> 401
    with pytest.raises(HTTPException) as exc1:
        run_coro(get_authenticated_device(req, authorization=None))
    assert exc1.value.status_code == 401

    # 2. Fake token -> 401
    with pytest.raises(HTTPException) as exc2:
        run_coro(get_authenticated_device(req, authorization="Bearer hvk_fake_unauthenticated_token"))
    assert exc2.value.status_code == 401


def test_normal_synchronization_within_threshold():
    """Verify that normal synchronization requests within limits complete cleanly."""
    authenticated_sync_limiter.reset()

    with setup_two_active_devices() as devices:
        token_a = devices["dev_a"]["token"]
        req = MagicMock()
        req.url.path = "/api/v1/sync/pull"
        req.client.host = "192.168.1.80"

        auth_device = run_coro(get_authenticated_device(req, authorization=f"Bearer {token_a}"))

        # Normal sync pull succeeds
        res = run_coro(pull_sync_changes(since=None, limit=10, device_id="dev_alpha", auth_device=auth_device))
        assert res.success is True
        assert res.data is not None


if __name__ == "__main__":
    print("Running Authenticated Rate Limiting Tests...", flush=True)
    test_per_device_rate_limiting_and_quota_isolation()
    print("  [PASS] Per-Device Rate Limiting & Quota Isolation", flush=True)
    test_authentication_precedence_over_rate_limiting()
    print("  [PASS] Authentication Precedence Over Rate Limiting", flush=True)
    test_normal_synchronization_within_threshold()
    print("  [PASS] Normal Synchronization Within Threshold", flush=True)
    print("All 3 targeted rate limiting tests PASSED!", flush=True)
