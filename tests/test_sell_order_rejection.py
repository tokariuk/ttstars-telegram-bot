from __future__ import annotations

import unittest
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import patch

from app.enums.stars_sell_order import StarsSellOrderResolutionReason, StarsSellOrderStatus
from app.services.crud.stars_sell_order import (
    StarsSellOrderService,
    StatusConflictError,
)


class _Order:
    def __init__(self, status: StarsSellOrderStatus) -> None:
        self.id = 42
        self.user_id = 7
        self.status = status

    def dto(self) -> "_Order":
        return self


class _FakeSellOrdersRepository:
    def __init__(self, status: StarsSellOrderStatus) -> None:
        self.order = _Order(status)
        self.update_calls: list[dict[str, Any]] = []

    async def get(self, *, order_id: int) -> Any:
        return self.order

    async def update_if_status(self, **kwargs: Any) -> Any:
        self.update_calls.append(kwargs)
        self.order.status = kwargs["status"]
        return self.order


class _FakeSessionContext:
    def __init__(self, repository: _FakeSellOrdersRepository) -> None:
        self.repository = repository

    async def __aenter__(self) -> tuple[Any, None]:
        return SimpleNamespace(stars_sell_orders=self.repository), None

    async def __aexit__(self, *_exc_info: object) -> None:
        return None


def _service() -> StarsSellOrderService:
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


class SellOrderRejectionTests(unittest.IsolatedAsyncioTestCase):
    async def test_paid_order_cannot_be_rejected_without_refund(self) -> None:
        repository = _FakeSellOrdersRepository(StarsSellOrderStatus.PAID_HOLD)
        service = _service()

        with patch(
            "app.services.crud.stars_sell_order.SQLSessionContext",
            new=lambda *, session_pool: _FakeSessionContext(repository),
        ):
            with self.assertRaises(StatusConflictError):
                await service.mark_rejected(
                    order_id=42,
                    reason=StarsSellOrderResolutionReason.OTHER,
                )

        self.assertEqual(repository.update_calls, [])

    async def test_unpaid_order_can_be_rejected(self) -> None:
        repository = _FakeSellOrdersRepository(StarsSellOrderStatus.PENDING_PAYMENT)
        service = _service()

        with patch(
            "app.services.crud.stars_sell_order.SQLSessionContext",
            new=lambda *, session_pool: _FakeSessionContext(repository),
        ):
            result = await service.mark_rejected(
                order_id=42,
                reason=StarsSellOrderResolutionReason.OTHER,
            )

        self.assertEqual(result.status, StarsSellOrderStatus.REJECTED)
        self.assertEqual(len(repository.update_calls), 1)
        self.assertEqual(
            repository.update_calls[0]["current_statuses"],
            [StarsSellOrderStatus.PENDING_PAYMENT],
        )


if __name__ == "__main__":
    unittest.main()
