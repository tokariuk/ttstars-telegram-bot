from __future__ import annotations

import unittest
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

from app.enums.stars_order import StarsOrderStatus, StarsPaymentProvider
from app.models.dto.stars_order import StarsOrderDto
from app.services.crud.stars_order_support.webhooks import (
    process_heleket_webhook_invoice,
    process_monobank_webhook_event,
    process_platega_webhook_payment,
    process_xrocket_webhook_invoice,
)


def _order(
    *,
    provider: StarsPaymentProvider,
    status: StarsOrderStatus = StarsOrderStatus.PENDING_PAYMENT,
    provider_amount_minor: int | None = None,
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
            "payment_provider": provider,
            "payment_currency": "USD",
            "status": status,
            "payment_payload": "stars-order-41",
            "provider_reference": "stored-reference",
            "provider_amount_minor": provider_amount_minor,
            "created_at": now,
            "updated_at": now,
        }
    )


class _OrderModel:
    def __init__(self, dto: StarsOrderDto) -> None:
        self._dto = dto

    def dto(self) -> StarsOrderDto:
        return self._dto


class _FakeOrdersRepository:
    def __init__(self, order: StarsOrderDto) -> None:
        self.order = order
        self.reference_lookups: list[dict[str, Any]] = []
        self.payload_lookups: list[dict[str, Any]] = []

    async def get_by_provider_reference(self, **kwargs: Any) -> _OrderModel | None:
        self.reference_lookups.append(kwargs)
        return None

    async def get_by_provider_payload(self, **kwargs: Any) -> _OrderModel | None:
        self.payload_lookups.append(kwargs)
        return _OrderModel(self.order)


class _FakeContext:
    def __init__(self, repository: _FakeOrdersRepository) -> None:
        self.repository = repository

    async def __aenter__(self) -> tuple[Any, None]:
        return SimpleNamespace(stars_orders=self.repository), None

    async def __aexit__(self, *_exc_info: object) -> None:
        return None


class _FakeMonobankService:
    def __init__(self, *, trust_webhook: bool = True) -> None:
        self.trust_webhook = trust_webhook

    def extract_code(self, value: str | None) -> str | None:
        return "TTABCDEF" if value and "TTABCDEF" in value else None

    def webhook_payment_status(
        self,
        *,
        amount_minor: int,
        expected_amount_minor: int,
    ) -> tuple[bool, str]:
        if amount_minor <= 0 or expected_amount_minor <= 0:
            return False, "amount_missing"
        if amount_minor < expected_amount_minor:
            return False, "underpaid"
        return True, "paid_webhook"


def _service(*, order: StarsOrderDto, paid: bool) -> Any:
    return SimpleNamespace(
        session_pool=object(),
        monobank_pay_service=_FakeMonobankService(),
        _is_order_paid=AsyncMock(return_value=(paid, "confirmed" if paid else "pending")),
        _update_order=AsyncMock(return_value=order),
        _transition_order_status=AsyncMock(return_value=order),
        _fulfill_paid_order=AsyncMock(return_value=order),
    )


class WebhookOrderBindingTests(unittest.IsolatedAsyncioTestCase):
    async def _run(
        self,
        *,
        provider: StarsPaymentProvider,
        call: Any,
        paid: bool,
    ) -> tuple[Any, _FakeOrdersRepository]:
        order = _order(provider=provider)
        repository = _FakeOrdersRepository(order)
        service = _service(order=order, paid=paid)
        with patch(
            "app.services.crud.stars_order_support.webhooks.SQLSessionContext",
            new=lambda *, session_pool: _FakeContext(repository),
        ):
            await call(service=service)
        return service, repository

    async def test_platega_uses_stored_reference_and_ignores_callback_status(self) -> None:
        service, _ = await self._run(
            provider=StarsPaymentProvider.PLATEGA_PAY,
            paid=False,
            call=lambda *, service: process_platega_webhook_payment(
                service=service,
                transaction_id="attacker-tx",
                payment_payload="stars-order-41",
                webhook_status="confirmed",
            ),
        )

        verified_order = service._is_order_paid.await_args.kwargs["order"]
        self.assertEqual(verified_order.provider_reference, "stored-reference")
        service._update_order.assert_awaited_once_with(
            order_id=41,
            provider_status="pending",
        )
        service._transition_order_status.assert_not_awaited()

    async def test_heleket_does_not_overwrite_stored_identifiers(self) -> None:
        service, _ = await self._run(
            provider=StarsPaymentProvider.HELEKET_PAY,
            paid=False,
            call=lambda *, service: process_heleket_webhook_invoice(
                service=service,
                invoice_uuid="attacker-invoice",
                order_id="stars-order-41",
                webhook_status="paid",
            ),
        )

        service._update_order.assert_awaited_once_with(
            order_id=41,
            provider_status="pending",
        )
        service._transition_order_status.assert_not_awaited()

    async def test_xrocket_does_not_overwrite_stored_identifiers(self) -> None:
        service, _ = await self._run(
            provider=StarsPaymentProvider.XROCKET_PAY,
            paid=False,
            call=lambda *, service: process_xrocket_webhook_invoice(
                service=service,
                payment_payload="stars-order-41",
                invoice_id="attacker-invoice",
                webhook_status="paid",
            ),
        )

        service._update_order.assert_awaited_once_with(
            order_id=41,
            provider_status="pending",
        )
        service._transition_order_status.assert_not_awaited()

    async def test_paid_transition_uses_verified_status_only(self) -> None:
        service, _ = await self._run(
            provider=StarsPaymentProvider.PLATEGA_PAY,
            paid=True,
            call=lambda *, service: process_platega_webhook_payment(
                service=service,
                transaction_id="attacker-tx",
                payment_payload="stars-order-41",
                webhook_status="pending",
            ),
        )

        transition_kwargs = service._transition_order_status.await_args.kwargs
        self.assertEqual(transition_kwargs["provider_status"], "confirmed")
        self.assertNotIn("provider_reference", transition_kwargs)
        self.assertNotIn("payment_payload", transition_kwargs)
        self.assertEqual(transition_kwargs["to_status"], StarsOrderStatus.PAYMENT_CONFIRMED)


class MonobankWebhookFastPathTests(unittest.IsolatedAsyncioTestCase):
    async def _run(self, *, amount_minor: int) -> tuple[Any, _FakeOrdersRepository]:
        order = _order(
            provider=StarsPaymentProvider.MONOBANK_PAY,
            provider_amount_minor=40_000,
        )
        repository = _FakeOrdersRepository(order)
        service = _service(order=order, paid=False)
        with patch(
            "app.services.crud.stars_order_support.webhooks.SQLSessionContext",
            new=lambda *, session_pool: _FakeContext(repository),
        ):
            await process_monobank_webhook_event(
                service=service,
                comment="ref TTABCDEF",
                amount_minor=amount_minor,
                item_id="item-1",
            )
        return service, repository

    async def test_credits_from_webhook_without_statement_lookup(self) -> None:
        service, repository = await self._run(amount_minor=40_000)

        service._is_order_paid.assert_not_awaited()
        self.assertEqual(repository.payload_lookups[0]["payment_payload"], "TTABCDEF")
        transition_kwargs = service._transition_order_status.await_args.kwargs
        self.assertEqual(transition_kwargs["to_status"], StarsOrderStatus.PAYMENT_CONFIRMED)
        self.assertEqual(transition_kwargs["provider_status"], "paid_webhook")
        self.assertEqual(transition_kwargs["provider_reference"], "item-1")
        # Fulfillment stays in the polling loop, which also notifies the buyer.
        service._fulfill_paid_order.assert_not_awaited()

    async def test_underpayment_does_not_credit(self) -> None:
        service, _ = await self._run(amount_minor=10_000)

        service._update_order.assert_awaited_once_with(
            order_id=41,
            provider_status="underpaid",
        )
        service._transition_order_status.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
