from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from app.enums.stars_order import StarsOrderStatus, StarsPaymentProvider
from app.models.dto.balance_topup import BalanceTopupDto
from app.models.dto.stars_order import StarsOrderDto
from app.models.sql.stars_order import StarsOrder
from app.services.postgres import SQLSessionContext
from app.utils.time import datetime_now

logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from app.services.crud.stars_order import StarsOrderService


async def _try_fulfill_after_paid(
    *,
    service: StarsOrderService,
    order: StarsOrderDto,
) -> StarsOrderDto:
    if order.status not in {
        StarsOrderStatus.PAYMENT_CONFIRMED,
        StarsOrderStatus.FULFILLING,
    }:
        return order
    try:
        return await service._fulfill_paid_order(order_id=order.id)
    except Exception:
        logger.exception(
            "Immediate fulfillment after webhook failed for order %s.",
            order.id,
        )
        return order


async def process_crypto_webhook_invoice(
    *,
    service: StarsOrderService,
    invoice_id: int,
) -> StarsOrderDto | None:
    async with SQLSessionContext(session_pool=service.session_pool) as (repository, _uow):
        order = await repository.stars_orders.get_by_provider_invoice(
            provider=StarsPaymentProvider.CRYPTO_BOT,
            provider_invoice_id=invoice_id,
        )
    if order is None:
        return None
    dto = order.dto()
    if dto.status in {
        StarsOrderStatus.COMPLETED,
        StarsOrderStatus.FAILED,
        StarsOrderStatus.CANCELED,
    }:
        return dto

    transitioned = await service._transition_order_status(
        order_id=dto.id,
        from_statuses=[
            StarsOrderStatus.PENDING_PAYMENT,
            StarsOrderStatus.CREATING_PAYMENT,
        ],
        to_status=StarsOrderStatus.PAYMENT_CONFIRMED,
        provider_status="paid",
        paid_at=datetime_now(),
    )
    if transitioned is not None:
        dto = transitioned

    return await _try_fulfill_after_paid(service=service, order=dto)


async def process_lzt_webhook_invoice(
    *,
    service: StarsOrderService,
    invoice_id: int | None = None,
    payment_id: str | None = None,
) -> StarsOrderDto | None:
    order: StarsOrder | None = None
    normalized_payment_id = payment_id.strip() if isinstance(payment_id, str) else ""

    async with SQLSessionContext(session_pool=service.session_pool) as (repository, _uow):
        if invoice_id is not None and invoice_id > 0:
            order = await repository.stars_orders.get_by_provider_invoice(
                provider=StarsPaymentProvider.LZT_PAY,
                provider_invoice_id=invoice_id,
            )
        if order is None and normalized_payment_id:
            order = await repository.stars_orders.get_by_provider_payload(
                provider=StarsPaymentProvider.LZT_PAY,
                payment_payload=normalized_payment_id,
            )

    if order is None:
        return None

    dto = order.dto()
    if dto.status in {
        StarsOrderStatus.COMPLETED,
        StarsOrderStatus.FAILED,
        StarsOrderStatus.CANCELED,
    }:
        return dto

    is_paid, provider_status = await service._is_order_paid(order=dto)
    dto = (
        await service._update_order(
            order_id=dto.id,
            provider_status=provider_status,
        )
        or dto
    )
    if not is_paid:
        return dto

    transitioned = await service._transition_order_status(
        order_id=dto.id,
        from_statuses=[
            StarsOrderStatus.PENDING_PAYMENT,
            StarsOrderStatus.CREATING_PAYMENT,
        ],
        to_status=StarsOrderStatus.PAYMENT_CONFIRMED,
        provider_status=provider_status,
        paid_at=datetime_now(),
    )
    return await _try_fulfill_after_paid(service=service, order=transitioned or dto)


async def process_platega_webhook_payment(
    *,
    service: StarsOrderService,
    transaction_id: str | None = None,
    payment_payload: str | None = None,
    webhook_status: str | None = None,
) -> StarsOrderDto | None:
    order: StarsOrder | None = None
    normalized_transaction_id = transaction_id.strip() if isinstance(transaction_id, str) else ""
    normalized_payment_payload = (
        payment_payload.strip() if isinstance(payment_payload, str) else ""
    )

    async with SQLSessionContext(session_pool=service.session_pool) as (repository, _uow):
        if normalized_transaction_id:
            order = await repository.stars_orders.get_by_provider_reference(
                provider=StarsPaymentProvider.PLATEGA_PAY,
                provider_reference=normalized_transaction_id,
            )
        if order is None and normalized_payment_payload:
            order = await repository.stars_orders.get_by_provider_payload(
                provider=StarsPaymentProvider.PLATEGA_PAY,
                payment_payload=normalized_payment_payload,
            )

    if order is None:
        return None

    dto = order.dto()
    if dto.status in {
        StarsOrderStatus.COMPLETED,
        StarsOrderStatus.FAILED,
        StarsOrderStatus.CANCELED,
    }:
        return dto

    # Callback values only locate the order. Verification uses the invoice data
    # stored at creation time, so a forged callback cannot repoint the order at
    # someone else's transaction.
    is_paid, verified_status = await service._is_order_paid(order=dto)
    dto = (
        await service._update_order(
            order_id=dto.id,
            provider_status=verified_status,
        )
        or dto
    )
    if not is_paid:
        return dto

    transitioned = await service._transition_order_status(
        order_id=dto.id,
        from_statuses=[
            StarsOrderStatus.PENDING_PAYMENT,
            StarsOrderStatus.CREATING_PAYMENT,
        ],
        to_status=StarsOrderStatus.PAYMENT_CONFIRMED,
        provider_status=verified_status,
        paid_at=datetime_now(),
    )
    return await _try_fulfill_after_paid(service=service, order=transitioned or dto)


async def process_heleket_webhook_invoice(
    *,
    service: StarsOrderService,
    invoice_uuid: str | None = None,
    order_id: str | None = None,
    webhook_status: str | None = None,
) -> StarsOrderDto | None:
    order: StarsOrder | None = None
    normalized_invoice_uuid = invoice_uuid.strip() if isinstance(invoice_uuid, str) else ""
    normalized_order_id = order_id.strip() if isinstance(order_id, str) else ""

    async with SQLSessionContext(session_pool=service.session_pool) as (repository, _uow):
        if normalized_invoice_uuid:
            order = await repository.stars_orders.get_by_provider_payload(
                provider=StarsPaymentProvider.HELEKET_PAY,
                payment_payload=normalized_invoice_uuid,
            )
        if order is None and normalized_order_id:
            order = await repository.stars_orders.get_by_provider_reference(
                provider=StarsPaymentProvider.HELEKET_PAY,
                provider_reference=normalized_order_id,
            )

    if order is None:
        return None

    dto = order.dto()
    if dto.status in {
        StarsOrderStatus.COMPLETED,
        StarsOrderStatus.FAILED,
        StarsOrderStatus.CANCELED,
    }:
        return dto

    is_paid, verified_status = await service._is_order_paid(order=dto)
    dto = (
        await service._update_order(
            order_id=dto.id,
            provider_status=verified_status,
        )
        or dto
    )
    if not is_paid:
        return dto

    transitioned = await service._transition_order_status(
        order_id=dto.id,
        from_statuses=[
            StarsOrderStatus.PENDING_PAYMENT,
            StarsOrderStatus.CREATING_PAYMENT,
        ],
        to_status=StarsOrderStatus.PAYMENT_CONFIRMED,
        provider_status=verified_status,
        paid_at=datetime_now(),
    )
    return await _try_fulfill_after_paid(service=service, order=transitioned or dto)


async def _monobank_payment_result(
    *,
    service: StarsOrderService,
    order: StarsOrderDto,
    amount_minor: int | None,
) -> tuple[bool, str]:
    monobank_service = service.monobank_pay_service
    if monobank_service.trust_webhook:
        # The endpoint already validated the account, currency and hold flag, so
        # the webhook item alone is enough to credit the payment.
        return monobank_service.webhook_payment_status(
            amount_minor=int(amount_minor or 0),
            expected_amount_minor=int(order.provider_amount_minor or 0),
        )
    return await service._is_order_paid(order=order)


async def process_monobank_webhook_event(
    *,
    service: StarsOrderService,
    comment: str | None = None,
    amount_minor: int | None = None,
    item_id: str | None = None,
) -> StarsOrderDto | None:
    code = service.monobank_pay_service.extract_code(comment)
    if code is None:
        return None

    async with SQLSessionContext(session_pool=service.session_pool) as (repository, _uow):
        order = await repository.stars_orders.get_by_provider_payload(
            provider=StarsPaymentProvider.MONOBANK_PAY,
            payment_payload=code,
        )
    if order is None:
        return None

    dto = order.dto()
    if dto.status in {
        StarsOrderStatus.COMPLETED,
        StarsOrderStatus.FAILED,
        StarsOrderStatus.CANCELED,
    }:
        return dto
    if dto.status not in {
        StarsOrderStatus.CREATING_PAYMENT,
        StarsOrderStatus.PENDING_PAYMENT,
    }:
        return dto

    is_paid, provider_status = await _monobank_payment_result(
        service=service,
        order=dto,
        amount_minor=amount_minor,
    )
    if not is_paid:
        return await service._update_order(order_id=dto.id, provider_status=provider_status) or dto

    transitioned = await service._transition_order_status(
        order_id=dto.id,
        from_statuses=[
            StarsOrderStatus.PENDING_PAYMENT,
            StarsOrderStatus.CREATING_PAYMENT,
        ],
        to_status=StarsOrderStatus.PAYMENT_CONFIRMED,
        provider_status=provider_status,
        provider_reference=_monobank_item_id(service=service, item_id=item_id),
        paid_at=datetime_now(),
    )
    # The polling loop performs the fulfillment so it can also notify the user;
    # orders completed here would never produce a payment message.
    return transitioned or dto


async def process_monobank_topup_event(
    *,
    service: StarsOrderService,
    topup: BalanceTopupDto,
    amount_minor: int | None = None,
    item_id: str | None = None,
) -> StarsOrderDto:
    dto = service._topup_to_order_dto(topup=topup)
    if topup.status in {
        StarsOrderStatus.COMPLETED,
        StarsOrderStatus.FAILED,
        StarsOrderStatus.CANCELED,
    }:
        return dto
    if topup.status not in {
        StarsOrderStatus.CREATING_PAYMENT,
        StarsOrderStatus.PENDING_PAYMENT,
    }:
        return dto

    is_paid, provider_status = await _monobank_payment_result(
        service=service,
        order=dto,
        amount_minor=amount_minor,
    )
    if not is_paid:
        updated = await service._update_topup(
            topup_id=topup.id,
            provider_status=provider_status,
        )
        return service._topup_to_order_dto(topup=updated or topup)

    transitioned = await service._transition_topup_status(
        topup_id=topup.id,
        from_statuses=[
            StarsOrderStatus.PENDING_PAYMENT,
            StarsOrderStatus.CREATING_PAYMENT,
        ],
        to_status=StarsOrderStatus.PAYMENT_CONFIRMED,
        provider_status=provider_status,
        provider_reference=_monobank_item_id(service=service, item_id=item_id),
        paid_at=datetime_now(),
    )
    # See the order path: fulfillment and its notification stay in the poller.
    return service._topup_to_order_dto(topup=transitioned or topup)


def _monobank_item_id(*, service: StarsOrderService, item_id: str | None) -> str | None:
    if not service.monobank_pay_service.trust_webhook:
        return None
    return item_id


async def process_xrocket_webhook_invoice(
    *,
    service: StarsOrderService,
    payment_payload: str | None = None,
    invoice_id: str | None = None,
    webhook_status: str | None = None,
) -> StarsOrderDto | None:
    order: StarsOrder | None = None
    normalized_payment_payload = (
        payment_payload.strip() if isinstance(payment_payload, str) else ""
    )
    normalized_invoice_id = invoice_id.strip() if isinstance(invoice_id, str) else ""

    async with SQLSessionContext(session_pool=service.session_pool) as (repository, _uow):
        if normalized_payment_payload:
            order = await repository.stars_orders.get_by_provider_payload(
                provider=StarsPaymentProvider.XROCKET_PAY,
                payment_payload=normalized_payment_payload,
            )
        if order is None and normalized_invoice_id:
            order = await repository.stars_orders.get_by_provider_reference(
                provider=StarsPaymentProvider.XROCKET_PAY,
                provider_reference=normalized_invoice_id,
            )

    if order is None:
        return None

    dto = order.dto()
    if dto.status in {
        StarsOrderStatus.COMPLETED,
        StarsOrderStatus.FAILED,
        StarsOrderStatus.CANCELED,
    }:
        return dto

    is_paid, verified_status = await service._is_order_paid(order=dto)
    dto = (
        await service._update_order(
            order_id=dto.id,
            provider_status=verified_status,
        )
        or dto
    )
    if not is_paid:
        return dto

    transitioned = await service._transition_order_status(
        order_id=dto.id,
        from_statuses=[
            StarsOrderStatus.PENDING_PAYMENT,
            StarsOrderStatus.CREATING_PAYMENT,
        ],
        to_status=StarsOrderStatus.PAYMENT_CONFIRMED,
        provider_status=verified_status,
        paid_at=datetime_now(),
    )
    return await _try_fulfill_after_paid(service=service, order=transitioned or dto)
