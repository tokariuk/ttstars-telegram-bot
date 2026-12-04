from __future__ import annotations

import hashlib
import time
import unittest
from typing import Any, cast

from app.endpoints.miniapp.sessions import (
    issue_session,
    resolve_session,
    revoke_session,
)
from app.utils import mjson


class _FakeRedis:
    def __init__(self) -> None:
        self.values: dict[str, Any] = {}
        self.expirations: dict[str, int] = {}

    async def set(self, key: str, value: Any, ex: int | None = None) -> bool:
        self.values[key] = value
        if ex is not None:
            self.expirations[key] = ex
        return True

    async def get(self, key: str) -> Any:
        return self.values.get(key)

    async def delete(self, key: str) -> int:
        self.expirations.pop(key, None)
        return 1 if self.values.pop(key, None) is not None else 0

    async def expire(self, key: str, ttl: int) -> bool:
        if key not in self.values:
            return False
        self.expirations[key] = ttl
        return True


def _redis() -> Any:
    return cast(Any, _FakeRedis())


class SessionTokenStorageTests(unittest.IsolatedAsyncioTestCase):
    async def test_token_is_not_stored_in_plaintext(self) -> None:
        redis = _redis()
        issued = await issue_session(redis=redis, user_id=7, ttl_seconds=3600)

        self.assertTrue(redis.values)
        for key in redis.values:
            self.assertNotIn(issued.token, key)
            self.assertIn(
                hashlib.sha256(issued.token.encode("utf-8")).hexdigest(),
                key,
            )

        resolved = await resolve_session(redis=redis, token=issued.token, ttl_seconds=3600)
        self.assertIsNotNone(resolved)
        assert resolved is not None
        self.assertEqual(resolved.user_id, 7)

    async def test_legacy_plaintext_session_is_migrated(self) -> None:
        redis = _redis()
        issued = await issue_session(redis=redis, user_id=7, ttl_seconds=3600)
        hashed_key = next(iter(redis.values))
        payload = redis.values.pop(hashed_key)
        redis.expirations.pop(hashed_key, None)
        redis.values[f"miniapp_session:{issued.token}"] = payload

        resolved = await resolve_session(redis=redis, token=issued.token, ttl_seconds=3600)

        self.assertIsNotNone(resolved)
        self.assertNotIn(f"miniapp_session:{issued.token}", redis.values)
        self.assertIn(hashed_key, redis.values)

    async def test_revoke_removes_hashed_and_legacy_keys(self) -> None:
        redis = _redis()
        issued = await issue_session(redis=redis, user_id=7, ttl_seconds=3600)
        redis.values[f"miniapp_session:{issued.token}"] = b'{"user_id":7}'

        await revoke_session(redis=redis, token=issued.token)

        self.assertEqual(redis.values, {})

    async def test_absolute_lifetime_is_enforced(self) -> None:
        redis = _redis()
        issued = await issue_session(redis=redis, user_id=7, ttl_seconds=3600)
        key = f"miniapp_session:{hashlib.sha256(issued.token.encode('utf-8')).hexdigest()}"
        redis.values[key] = mjson.encode({"user_id": 7, "issued_at": int(time.time()) - 7200})

        resolved = await resolve_session(
            redis=redis,
            token=issued.token,
            ttl_seconds=3600,
            max_ttl_seconds=3600,
        )

        self.assertIsNone(resolved)
        self.assertNotIn(key, redis.values)

    async def test_future_issued_at_is_rejected(self) -> None:
        redis = _redis()
        issued = await issue_session(redis=redis, user_id=7, ttl_seconds=3600)
        key = f"miniapp_session:{hashlib.sha256(issued.token.encode('utf-8')).hexdigest()}"
        redis.values[key] = mjson.encode({"user_id": 7, "issued_at": int(time.time()) + 86_400})

        resolved = await resolve_session(redis=redis, token=issued.token, ttl_seconds=3600)

        self.assertIsNone(resolved)
        self.assertNotIn(key, redis.values)


if __name__ == "__main__":
    unittest.main()
