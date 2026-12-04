from __future__ import annotations

import unittest
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock

from app.models.dto.user import UserDto
from app.telegram.middlewares.user import UserMiddleware


def _user(*, blocked: bool) -> UserDto:
    return UserDto(
        id=7,
        name="Blocked User",
        language="en",
        language_code="en",
        banned_at=datetime(2026, 1, 1, tzinfo=UTC) if blocked else None,
    )


class BlockedUserMiddlewareTests(unittest.IsolatedAsyncioTestCase):
    async def test_blocked_user_update_is_dropped(self) -> None:
        handler = AsyncMock(return_value="handled")
        user_service = SimpleNamespace(get=AsyncMock(return_value=_user(blocked=True)))
        middleware = UserMiddleware()
        data: dict[str, Any] = {
            "event_from_user": SimpleNamespace(id=7, is_bot=False),
            "user_service": user_service,
        }

        result = await middleware(handler, cast(Any, object()), data)

        self.assertIsNone(result)
        handler.assert_not_awaited()

    async def test_active_user_update_reaches_handler(self) -> None:
        user = _user(blocked=False)
        handler = AsyncMock(return_value="handled")
        user_service = SimpleNamespace(get=AsyncMock(return_value=user))
        middleware = UserMiddleware()
        data: dict[str, Any] = {
            "event_from_user": SimpleNamespace(id=7, is_bot=False),
            "user_service": user_service,
        }

        result = await middleware(handler, cast(Any, object()), data)

        self.assertEqual(result, "handled")
        handler.assert_awaited_once()
        self.assertIs(data["user"], user)

    async def test_blocked_telemetry_does_not_drop_updates(self) -> None:
        user = _user(blocked=False)
        user.blocked_at = datetime(2026, 1, 1, tzinfo=UTC)
        handler = AsyncMock(return_value="handled")
        user_service = SimpleNamespace(get=AsyncMock(return_value=user))
        middleware = UserMiddleware()
        data: dict[str, Any] = {
            "event_from_user": SimpleNamespace(id=7, is_bot=False),
            "user_service": user_service,
        }

        result = await middleware(handler, cast(Any, object()), data)

        self.assertEqual(result, "handled")
        handler.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()
