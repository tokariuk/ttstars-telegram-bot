from __future__ import annotations

from typing import TYPE_CHECKING

from app.enums.stars_order import (
    StarsOrderProductType,
    StarsOrderStatus,
    StarsPaymentProvider,
)
from app.models.dto.stars_order import StarsOrderDto
from app.services.postgres import SQLSessionContext

from .webhooks import (
    process_crypto_webhook_invoice as process_crypto_order_invoice,
)
from .webhooks import (
    process_heleket_webhook_invoice as process_heleket_order_invoice,
)
from .webhooks import (
    process_lzt_webhook_invoice as process_lzt_order_invoice,
)
from .webhooks import (
    process_monobank_topup_event as process_monobank_topup_payment,
)
from .webhooks import (
    process_monobank_webhook_event as process_monobank_order_event,
)
from .webhooks import (
    process_platega_webhook_payment as process_platega_order_payment,
)
from .webhooks import (
    process_xrocket_webhook_invoice as process_xrocket_order_invoice,
)

if TYPE_CHECKING:
    from app.services.crud.stars_order import StarsOrderService


def _is_legacy_topup_order(order: StarsOrderDto) -> bool:
    """Legacy top-up copies live in store_orders but are credited via balance_topups."""

    return order.product_type == StarsOrderProductType.TOPUP


async def process_ton_invoice_webhook_payment(
    *,
    service: StarsOrderService,
    invoice_id: str | None = None,
    webhook_status: str | None = None,
) -> StarsOrderDto | None:
    """Resolve a TONConsole invoice webhook against orders first, then top-ups."""

    normalized_invoice_id = (invoice_id or "").strip()
    if not normalized_invoice_id:
        return None

    normalized_status = (webhook_status or "").strip().lower() or None
    service.ton_pay_service.clear_invoice_status_cache(invoice_id=normalized_invoice_id)

    async with SQLSessionContext(session_pool=service.session_pool) as (repository, _uow):
        order_raw = await repository.stars_orders.get_by_provider_reference(
            provider=StarsPaymentProvider.TON_PAY,
            provider_reference=normalized_invoice_id,
        )
    if order_raw is not None and _is_legacy_topup_order(order_raw.dto()):
        # Migration 019 cancels these copies; the canonical balance_topups row
        # must receive the webhook instead.
        order_raw = None
    if order_raw is not None:
        order = order_raw.dto()
        if normalized_status is not None and order.provider_status != normalized_status:
            order = (
                await service._update_order(
                    order_id=order.id,
                    provider_status=normalized_status,
                )
                or order
            )
        if normalized_status != "paid" or order.status in {
            StarsOrderStatus.COMPLETED,
            StarsOrderStatus.FAILED,
            StarsOrderStatus.CANCELED,
        }:
            return order
        result = await service.verify_order(order_id=order.id)
        if result.order is not None:
            return result.order
        return await service.get(order_id=order.id)

    topup = await service._find_topup_for_webhook(
        providers=[StarsPaymentProvider.TON_PAY],
        provider_reference=normalized_invoice_id,
    )
    if topup is None:
        return None
    if normalized_status != "paid" and normalized_status is not None:
        updated = await service._update_topup(
            topup_id=topup.id,
            provider_status=normalized_status,
        )
        return service._topup_to_order_dto(topup=updated or topup)
    return await service._process_topup_webhook(
        topup=topup,
        provider_status=normalized_status,
        provider_reference=normalized_invoice_id,
    )


async def process_crypto_webhook_invoice(
    *,
    service: StarsOrderService,
    invoice_id: int,
) -> StarsOrderDto | None:
    order = await process_crypto_order_invoice(service=service, invoice_id=invoice_id)
    if order is not None and not _is_legacy_topup_order(order):
        return order
    return await _process_topup_fallback(
        service=service,
        providers=[StarsPaymentProvider.CRYPTO_BOT],
        provider_status="paid",
        provider_invoice_id=invoice_id,
    )


async def process_lzt_webhook_invoice(
    *,
    service: StarsOrderService,
    invoice_id: int | None = None,
    payment_id: str | None = None,
) -> StarsOrderDto | None:
    order = await process_lzt_order_invoice(
        service=service,
        invoice_id=invoice_id,
        payment_id=payment_id,
    )
    if order is not None and not _is_legacy_topup_order(order):
        return order
    return await _process_topup_fallback(
        service=service,
        providers=[StarsPaymentProvider.LZT_PAY],
        provider_invoice_id=invoice_id,
        payment_payload=payment_id,
    )


async def process_platega_webhook_payment(
    *,
    service: StarsOrderService,
    transaction_id: str | None = None,
    payment_payload: str | None = None,
    webhook_status: str | None = None,
) -> StarsOrderDto | None:
    order = await process_platega_order_payment(
        service=service,
        transaction_id=transaction_id,
        payment_payload=payment_payload,
        webhook_status=webhook_status,
    )
    if order is not None and not _is_legacy_topup_order(order):
        return order
    return await _process_topup_fallback(
        service=service,
        providers=[StarsPaymentProvider.PLATEGA_PAY],
        provider_status=webhook_status,
        payment_payload=payment_payload,
        provider_reference=transaction_id,
    )


async def process_heleket_webhook_invoice(
    *,
    service: StarsOrderService,
    invoice_uuid: str | None = None,
    order_id: str | None = None,
    webhook_status: str | None = None,
) -> StarsOrderDto | None:
    order = await process_heleket_order_invoice(
        service=service,
        invoice_uuid=invoice_uuid,
        order_id=order_id,
        webhook_status=webhook_status,
    )
    if order is not None and not _is_legacy_topup_order(order):
        return order
    return await _process_topup_fallback(
        service=service,
        providers=[StarsPaymentProvider.HELEKET_PAY],
        provider_status=webhook_status,
        payment_payload=invoice_uuid,
        provider_reference=order_id,
    )


async def process_monobank_webhook_event(
    *,
    service: StarsOrderService,
    comment: str | None = None,
    amount_minor: int | None = None,
    item_id: str | None = None,
) -> StarsOrderDto | None:
    order = await process_monobank_order_event(
        service=service,
        comment=comment,
        amount_minor=amount_minor,
        item_id=item_id,
    )
    if order is not None and not _is_legacy_topup_order(order):
        return order
    code = service.monobank_pay_service.extract_code(comment)
    if code is None:
        return None
    topup = await service._find_topup_for_webhook(
        providers=[StarsPaymentProvider.MONOBANK_PAY],
        payment_payload=code,
    )
    if topup is None:
        return None
    return await process_monobank_topup_payment(
        service=service,
        topup=topup,
        amount_minor=amount_minor,
        item_id=item_id,
    )


async def process_xrocket_webhook_invoice(
    *,
    service: StarsOrderService,
    payment_payload: str | None = None,
    invoice_id: str | None = None,
    webhook_status: str | None = None,
) -> StarsOrderDto | None:
    order = await process_xrocket_order_invoice(
        service=service,
        payment_payload=payment_payload,
        invoice_id=invoice_id,
        webhook_status=webhook_status,
    )
    if order is not None and not _is_legacy_topup_order(order):
        return order
    return await _process_topup_fallback(
        service=service,
        providers=[StarsPaymentProvider.XROCKET_PAY],
        provider_status=webhook_status,
        payment_payload=payment_payload,
        provider_reference=invoice_id,
    )


async def _process_topup_fallback(
    *,
    service: StarsOrderService,
    providers: list[StarsPaymentProvider],
    provider_status: str | None = None,
    provider_invoice_id: int | None = None,
    payment_payload: str | None = None,
    provider_reference: str | None = None,
) -> StarsOrderDto | None:
    """Credit a balance top-up when the webhook belongs to one instead of an order."""

    topup = await service._find_topup_for_webhook(
        providers=providers,
        provider_invoice_id=provider_invoice_id,
        payment_payload=payment_payload,
        provider_reference=provider_reference,
    )
    if topup is None:
        return None
    return await service._process_topup_webhook(
        topup=topup,
        provider_status=provider_status,
        provider_invoice_id=provider_invoice_id,
        payment_payload=payment_payload,
        provider_reference=provider_reference,
    )
