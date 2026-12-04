from __future__ import annotations

import unittest
from typing import Any, cast
from unittest.mock import AsyncMock

from app.enums.stars_order import StarsOrderStatus
from app.models.dto.stars_order import StarsOrderDto
from app.services.crud.stars_order_support.runtime_ops import mark_failed_and_refund


class _FakeService:
    def __init__(
        self,
        *,
        failed: StarsOrderDto | None,
        latest: StarsOrderDto | None,
    ) -> None:
        self.failed = failed
        self.latest = latest
        self.fail_calls: list[dict[str, Any]] = []
        self.get_calls: list[int] = []
        self._credit_user_balance = AsyncMock()
        self._update_order = AsyncMock()

    async def _fail_and_refund_order(
        self,
        *,
        order_id: int,
        error_text: str,
    ) -> StarsOrderDto | None:
        self.fail_calls.append({"order_id": order_id, "error_text": error_text})
        return self.failed

    async def get(self, *, order_id: int) -> StarsOrderDto | None:
        self.get_calls.append(order_id)
        return self.latest


def _order(status: StarsOrderStatus) -> StarsOrderDto:
    return cast(StarsOrderDto, type("Order", (), {"id": 42, "status": status})())


class RefundFailureTests(unittest.IsolatedAsyncioTestCase):
    async def test_atomic_failure_path_returns_refunded_order(self) -> None:
        failed = _order(StarsOrderStatus.FAILED)
        service = _FakeService(failed=failed, latest=None)

        result = await mark_failed_and_refund(
            service=cast(Any, service),
            order=_order(StarsOrderStatus.FULFILLING),
            error_text="boom",
            order_error_cls=RuntimeError,
            logger=cast(Any, None),
        )

        self.assertIs(result, failed)
        self.assertEqual(service.fail_calls, [{"order_id": 42, "error_text": "boom"}])
        self.assertEqual(service.get_calls, [])
        service._credit_user_balance.assert_not_awaited()
        service._update_order.assert_not_awaited()

    async def test_concurrent_completion_is_not_refunded(self) -> None:
        completed = _order(StarsOrderStatus.COMPLETED)
        service = _FakeService(failed=None, latest=completed)

        result = await mark_failed_and_refund(
            service=cast(Any, service),
            order=_order(StarsOrderStatus.FULFILLING),
            error_text="boom",
            order_error_cls=RuntimeError,
            logger=cast(Any, None),
        )

        self.assertIs(result, completed)
        self.assertEqual(service.get_calls, [42])
        service._credit_user_balance.assert_not_awaited()
        service._update_order.assert_not_awaited()

    async def test_missing_order_still_raises(self) -> None:
        service = _FakeService(failed=None, latest=None)

        with self.assertRaises(RuntimeError):
            await mark_failed_and_refund(
                service=cast(Any, service),
                order=_order(StarsOrderStatus.FULFILLING),
                error_text="boom",
                order_error_cls=RuntimeError,
                logger=cast(Any, None),
            )


if __name__ == "__main__":
    unittest.main()
