from __future__ import annotations

import contextlib
import unittest
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

from app.enums.stars_order import StarsOrderStatus, StarsPaymentProvider
from app.models.dto.stars_order import StarsOrderDto
from app.telegram.notifications import notify_order_terminal, plain_text


class _FakeI18nContext:
    def use_locale(self, _locale: str) -> Any:
        return contextlib.nullcontext()

    def get(self, _key: str, **_kwargs: Any) -> str:
        return "<b>Оплата прошла</b>"

    @property
    def messages(self) -> Any:
        return SimpleNamespace(check_notice_close_button=lambda: "Закрыть")


class _FakeI18nMiddleware:
    def new_context(self, *, locale: str, data: dict[str, Any]) -> _FakeI18nContext:
        del locale, data
        return _FakeI18nContext()


class _FakeUserService:
    async def get(self, *, user_id: int) -> Any:
        del user_id
        return SimpleNamespace(language="ru")


class _FakeBot:
    def __init__(self, *, rich_fails: bool = False, plain_fails: bool = False) -> None:
        self.rich_fails = rich_fails
        self.plain_fails = plain_fails
        self.rich_calls = 0
        self.plain_calls = 0
        self.deleted: list[int] = []

    async def send_rich_message(self, **_kwargs: Any) -> None:
        self.rich_calls += 1
        if self.rich_fails:
            raise RuntimeError("rich failed")

    async def send_message(self, **_kwargs: Any) -> None:
        self.plain_calls += 1
        if self.plain_fails:
            raise RuntimeError("plain failed")

    async def delete_message(self, *, chat_id: int, message_id: int) -> None:
        del chat_id
        self.deleted.append(message_id)


class _FakeRedis:
    def __init__(self, *, acquired: bool = True) -> None:
        self.acquired = acquired
        self.keys: list[str] = []

    async def set(self, key: str, value: str, **_kwargs: Any) -> bool | None:
        del value
        self.keys.append(key)
        return True if self.acquired else None


def _order(status: StarsOrderStatus = StarsOrderStatus.COMPLETED) -> StarsOrderDto:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    return StarsOrderDto.model_validate(
        {
            "id": 1_000_000_900,
            "user_id": 7,
            "recipient_username": "balance",
            "stars_count": 0,
            "product_type": "topup",
            "amount_cents": 100,
            "payment_provider": StarsPaymentProvider.TON_PAY,
            "payment_currency": "TON",
            "status": status,
            "checkout_message_id": 555,
            "created_at": now,
            "updated_at": now,
        }
    )


class TerminalNotificationTests(unittest.IsolatedAsyncioTestCase):
    async def _notify(self, bot: _FakeBot, redis: _FakeRedis | None = None) -> bool:
        return await notify_order_terminal(
            bot=bot,  # type: ignore[arg-type]
            i18n_middleware=_FakeI18nMiddleware(),  # type: ignore[arg-type]
            user_service=_FakeUserService(),  # type: ignore[arg-type]
            order=_order(),
            redis=redis,
        )

    async def test_rich_message_is_sent_before_the_invoice_is_deleted(self) -> None:
        bot = _FakeBot()

        sent = await self._notify(bot)

        self.assertTrue(sent)
        self.assertEqual(bot.rich_calls, 1)
        self.assertEqual(bot.plain_calls, 0)
        self.assertEqual(bot.deleted, [555])

    async def test_plain_message_fallback_when_rich_send_fails(self) -> None:
        bot = _FakeBot(rich_fails=True)

        sent = await self._notify(bot)

        self.assertTrue(sent)
        self.assertEqual(bot.plain_calls, 1)
        self.assertEqual(bot.deleted, [555])

    async def test_invoice_is_kept_when_both_sends_fail(self) -> None:
        bot = _FakeBot(rich_fails=True, plain_fails=True)

        sent = await self._notify(bot)

        self.assertFalse(sent)
        self.assertEqual(bot.deleted, [])

    async def test_duplicate_notification_is_skipped(self) -> None:
        bot = _FakeBot()
        redis = _FakeRedis(acquired=False)

        sent = await self._notify(bot, redis)

        self.assertFalse(sent)
        self.assertEqual(bot.rich_calls, 0)
        self.assertEqual(bot.deleted, [])
        self.assertEqual(redis.keys, ["order:terminal_notify:1000000900"])

    async def test_non_terminal_order_is_ignored(self) -> None:
        bot = _FakeBot()

        sent = await notify_order_terminal(
            bot=bot,  # type: ignore[arg-type]
            i18n_middleware=_FakeI18nMiddleware(),  # type: ignore[arg-type]
            user_service=_FakeUserService(),  # type: ignore[arg-type]
            order=_order(status=StarsOrderStatus.PENDING_PAYMENT),
        )

        self.assertFalse(sent)
        self.assertEqual(bot.rich_calls, 0)

    def test_plain_text_strips_telegram_markup(self) -> None:
        self.assertEqual(
            plain_text('<tg-emoji emoji-id="1">✅</tg-emoji> <b>Оплата</b> прошла'),
            "✅ Оплата прошла",
        )


if __name__ == "__main__":
    unittest.main()
