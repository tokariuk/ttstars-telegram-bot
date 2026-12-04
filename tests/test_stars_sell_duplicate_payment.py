from __future__ import annotations

import unittest
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock, patch

from aiogram import Bot

from app.enums.stars_sell_order import StarsSellOrderStatus
from app.models.dto.stars_sell_order import StarsSellOrderDto
from app.services.crud.stars_sell_order import StarsSellOrderService
from app.telegram.handlers.extra.stars_orders import (
    _is_duplicate_sell_payment,
    refund_duplicate_sell_payment,
)


def _order(charge_id: str | None) -> StarsSellOrderDto:
    return cast(
        StarsSellOrderDto,
        SimpleNamespace(id=42, user_id=7, telegram_payment_charge_id=charge_id),
    )


class DuplicateSellPaymentDetectionTests(unittest.TestCase):
    def test_different_charge_is_duplicate(self) -> None:
        self.assertTrue(
            _is_duplicate_sell_payment(
                order=_order("first"),
                telegram_payment_charge_id="second",
            )
        )

    def test_same_charge_is_retry_not_duplicate(self) -> None:
        self.assertFalse(
            _is_duplicate_sell_payment(
                order=_order("same"),
                telegram_payment_charge_id="same",
            )
        )

    def test_missing_charge_is_never_treated_as_duplicate(self) -> None:
        self.assertFalse(
            _is_duplicate_sell_payment(
                order=_order(None),
                telegram_payment_charge_id="second",
            )
        )
        self.assertFalse(
            _is_duplicate_sell_payment(
                order=_order("first"),
                telegram_payment_charge_id=None,
            )
        )


class DuplicateSellPaymentRefundTests(unittest.IsolatedAsyncioTestCase):
    async def test_refund_calls_telegram_with_the_duplicate_charge(self) -> None:
        bot = SimpleNamespace(refund_star_payment=AsyncMock(return_value=True))

        refunded = await refund_duplicate_sell_payment(
            bot=cast(Bot, bot),
            order=_order("first"),
            telegram_payment_charge_id="second",
        )

        self.assertTrue(refunded)
        bot.refund_star_payment.assert_awaited_once_with(
            user_id=7,
            telegram_payment_charge_id="second",
        )

    async def test_refund_failure_is_reported_not_raised(self) -> None:
        bot = SimpleNamespace(
            refund_star_payment=AsyncMock(side_effect=RuntimeError("telegram down")),
        )

        refunded = await refund_duplicate_sell_payment(
            bot=cast(Any, bot),
            order=_order("first"),
            telegram_payment_charge_id="second",
        )

        self.assertFalse(refunded)


class _SellOrderModel:
    def __init__(self, dto: Any, status: Any) -> None:
        self.user_id = 7
        self.invoice_total_amount = 100
        self.status = status
        self._dto = dto

    def dto(self) -> Any:
        return self._dto


class _SellOrdersRepository:
    def __init__(self, model: _SellOrderModel) -> None:
        self.model = model

    async def get_by_invoice_payload(self, *, invoice_payload: str) -> _SellOrderModel:
        return self.model


class _SellContext:
    def __init__(self, repository: _SellOrdersRepository) -> None:
        self.repository = repository

    async def __aenter__(self) -> tuple[Any, None]:
        return SimpleNamespace(stars_sell_orders=self.repository), None

    async def __aexit__(self, *_exc_info: object) -> None:
        return None


def _sell_service() -> StarsSellOrderService:
    config = SimpleNamespace(
        payments=SimpleNamespace(
            stars_sell_min_stars=50,
            stars_sell_max_stars=25_000,
            stars_sell_hold_days=21,
            stars_sell_usd_per_star="0.0118",
        )
    )
    return StarsSellOrderService(
        session_pool=cast(Any, object()),
        redis=cast(Any, object()),
        config=cast(Any, config),
    )


class CanceledSellPaymentTests(unittest.IsolatedAsyncioTestCase):
    async def test_payment_for_canceled_order_is_returned_for_refund(self) -> None:
        sentinel = SimpleNamespace(id=42)
        model = _SellOrderModel(sentinel, StarsSellOrderStatus.CANCELED)
        repository = _SellOrdersRepository(model)

        with patch(
            "app.services.crud.stars_sell_order.SQLSessionContext",
            new=lambda *, session_pool: _SellContext(repository),
        ):
            result = await _sell_service().process_successful_payment(
                user_id=7,
                payload="stars_sell:abc",
                total_amount=100,
                telegram_payment_charge_id="charge-1",
                provider_payment_charge_id=None,
            )

        self.assertIs(result, sentinel)


if __name__ == "__main__":
    unittest.main()
