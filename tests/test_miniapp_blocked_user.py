from __future__ import annotations

import time
import unittest
from datetime import UTC, datetime
from types import SimpleNamespace

from starlette.requests import Request

from app.endpoints.miniapp import deps
from app.endpoints.miniapp.errors import ApiError, ErrorCode
from app.models.dto.user import UserDto
from app.utils import mjson


class _FakeRedis:
    async def get(self, _key: str) -> str:
        return mjson.encode({"user_id": 7, "issued_at": int(time.time())})

    async def expire(self, _key: str, _ttl: int) -> bool:
        return True


def _user(*, blocked: bool) -> UserDto:
    return UserDto(
        id=7,
        name="Mini App User",
        language="en",
        language_code="en",
        banned_at=datetime(2026, 1, 1, tzinfo=UTC) if blocked else None,
    )


def _request(*, blocked: bool) -> Request:
    async def get_user(*, user_id: int) -> UserDto:
        return _user(blocked=blocked)

    state = SimpleNamespace(
        config=SimpleNamespace(
            telegram=SimpleNamespace(
                miniapp_session_ttl_seconds=86_400,
                miniapp_session_max_ttl_seconds=2_592_000,
            ),
        ),
        redis=_FakeRedis(),
        user_service=SimpleNamespace(get=get_user),
    )
    return Request({"type": "http", "app": SimpleNamespace(state=state), "headers": []})


class MiniAppBlockedUserTests(unittest.IsolatedAsyncioTestCase):
    async def test_blocked_user_token_is_rejected(self) -> None:
        with self.assertRaises(ApiError) as raised:
            await deps.require_user(_request(blocked=True), authorization="Bearer token")

        self.assertEqual(raised.exception.status_code, 403)
        self.assertEqual(raised.exception.code, ErrorCode.FORBIDDEN)

    async def test_active_user_token_is_accepted(self) -> None:
        context = await deps.require_user(_request(blocked=False), authorization="Bearer token")

        self.assertEqual(context.user.id, 7)
        self.assertEqual(context.token, "token")


class MiniAppLoginBlockedUserTests(unittest.IsolatedAsyncioTestCase):
    def test_blocked_helper_raises_forbidden(self) -> None:
        with self.assertRaises(ApiError) as raised:
            deps.ensure_user_not_banned(_user(blocked=True))

        self.assertEqual(raised.exception.status_code, 403)
        self.assertEqual(raised.exception.code, ErrorCode.FORBIDDEN)

    def test_delivery_telemetry_is_not_a_ban(self) -> None:
        user = UserDto(
            id=7,
            name="Telemetry User",
            language="en",
            blocked_at=datetime(2026, 1, 1, tzinfo=UTC),
            banned_at=None,
        )

        deps.ensure_user_not_banned(user)


if __name__ == "__main__":
    unittest.main()
