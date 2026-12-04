from __future__ import annotations

import unittest
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock, patch

from app.enums.stars_order import StarsOrderProductType, StarsOrderStatus, StarsPaymentProvider
from app.models.dto.stars_order import StarsOrderDto
from app.services.crud.stars_order_support.webhook_dispatch import (
    _is_legacy_topup_order,
    process_crypto_webhook_invoice,
)


def _order(*, product_type: StarsOrderProductType) -> StarsOrderDto:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    return StarsOrderDto.model_validate(
        {
            "id": 41,
            "user_id": 7,
            "recipient_username": "alice",
            "stars_count": 0,
            "product_type": product_type,
            "amount_cents": 125,
            "payment_provider": StarsPaymentProvider.CRYPTO_BOT,
            "payment_currency": "USD",
            "status": StarsOrderStatus.CANCELED,
            "created_at": now,
            "updated_at": now,
        }
    )


class LegacyTopupDispatchTests(unittest.IsolatedAsyncioTestCase):
    def test_detects_legacy_topup_orders(self) -> None:
        self.assertTrue(_is_legacy_topup_order(_order(product_type=StarsOrderProductType.TOPUP)))
        self.assertFalse(_is_legacy_topup_order(_order(product_type=StarsOrderProductType.STARS)))

    async def test_canceled_legacy_topup_falls_back_to_canonical_row(self) -> None:
        legacy = _order(product_type=StarsOrderProductType.TOPUP)
        canonical = _order(product_type=StarsOrderProductType.TOPUP)
        fallback = AsyncMock(return_value=canonical)

        with (
            patch(
                "app.services.crud.stars_order_support.webhook_dispatch"
                ".process_crypto_order_invoice",
                new=AsyncMock(return_value=legacy),
            ),
            patch(
                "app.services.crud.stars_order_support.webhook_dispatch._process_topup_fallback",
                new=fallback,
            ),
        ):
            result = await process_crypto_webhook_invoice(
                service=cast(Any, SimpleNamespace()),
                invoice_id=1,
            )

        self.assertIs(result, canonical)
        fallback.assert_awaited_once()

    async def test_real_order_does_not_fall_back(self) -> None:
        order = _order(product_type=StarsOrderProductType.STARS)
        fallback = AsyncMock()

        with (
            patch(
                "app.services.crud.stars_order_support.webhook_dispatch"
                ".process_crypto_order_invoice",
                new=AsyncMock(return_value=order),
            ),
            patch(
                "app.services.crud.stars_order_support.webhook_dispatch._process_topup_fallback",
                new=fallback,
            ),
        ):
            result = await process_crypto_webhook_invoice(
                service=cast(Any, SimpleNamespace()),
                invoice_id=1,
            )

        self.assertIs(result, order)
        fallback.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
