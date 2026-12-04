from __future__ import annotations

import unittest
from datetime import UTC, datetime
from typing import Any, cast

from app.enums.stars_order import StarsOrderStatus, StarsPaymentProvider
from app.models.dto.stars_order import StarsOrderDto
from app.services.crud.stars_order import PaymentCheckOutcome, PaymentCheckResult
from app.services.crud.stars_order_support.order_verification import _force_reopen_failed


def _order(
    *,
    status: StarsOrderStatus = StarsOrderStatus.FAILED,
    provider_status: str | None = "delivery_failed_refunded_to_balance",
) -> StarsOrderDto:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    return StarsOrderDto.model_validate(
        {
            "id": 41,
            "user_id": 7,
            "recipient_username": "alice",
            "stars_count": 100,
            "product_type": "stars",
            "amount_cents": 125,
            "payment_provider": StarsPaymentProvider.CRYPTO_BOT,
            "payment_currency": "USD",
            "status": status,
            "provider_status": provider_status,
            "created_at": now,
            "updated_at": now,
        }
    )


class _FakeService:
    def __init__(
        self,
        *,
        result: tuple[StarsOrderDto | None, bool],
        latest: StarsOrderDto | None = None,
    ) -> None:
        self.result = result
        self.latest = latest
        self.get_calls: list[int] = []

    async def _reopen_failed_and_debit(
        self,
        *,
        order: StarsOrderDto,
    ) -> tuple[StarsOrderDto | None, bool]:
        return self.result

    async def get(self, *, order_id: int) -> StarsOrderDto | None:
        self.get_calls.append(order_id)
        return self.latest


class ForceReopenAtomicityTests(unittest.IsolatedAsyncioTestCase):
    async def _reopen(self, service: _FakeService, order: StarsOrderDto) -> Any:
        return await _force_reopen_failed(
            service=cast(Any, service),
            current=order,
            outcome_enum=PaymentCheckOutcome,
            result_cls=PaymentCheckResult,
        )

    async def test_insufficient_balance_reports_failure_without_reopen(self) -> None:
        order = _order()
        service = _FakeService(result=(None, True))

        result = await self._reopen(service, order)

        self.assertIsInstance(result, PaymentCheckResult)
        self.assertEqual(result.outcome, PaymentCheckOutcome.FAILED)
        self.assertEqual(result.provider_status, "force_debit_failed")
        self.assertEqual(service.get_calls, [])

    async def test_lost_cas_returns_latest_state(self) -> None:
        order = _order()
        latest = _order(status=StarsOrderStatus.COMPLETED, provider_status=None)
        service = _FakeService(result=(None, False), latest=latest)

        result = await self._reopen(service, order)

        self.assertEqual(result.outcome, PaymentCheckOutcome.PROCESSING)
        self.assertIs(result.order, latest)
        self.assertEqual(service.get_calls, [41])

    async def test_successful_reopen_returns_order(self) -> None:
        order = _order()
        reopened = _order(status=StarsOrderStatus.PAYMENT_CONFIRMED, provider_status=None)
        service = _FakeService(result=(reopened, False))

        result = await self._reopen(service, order)

        self.assertIsInstance(result, tuple)
        self.assertEqual(result, (reopened,))


if __name__ == "__main__":
    unittest.main()
