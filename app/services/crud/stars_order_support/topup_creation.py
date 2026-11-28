from __future__ import annotations

import asyncio
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from aiohttp import ClientError

from app.enums.stars_order import (
    StarsOrderProductType,
    StarsOrderStatus,
    StarsPaymentProvider,
)
from app.models.dto.balance_topup import BalanceTopupDto
from app.models.dto.stars_order import StarsOrderDto
from app.models.sql.balance_topup import BalanceTopup
from app.services.postgres import SQLSessionContext
from app.stars import price_usd_for_cents
from app.utils.time import datetime_now

from .constants import EXTERNAL_PAYMENT_PROVIDERS

if TYPE_CHECKING:
    from app.services.crud.stars_order import StarsOrderService


async def create_topup_record(
    *,
    service: StarsOrderService,
    user_id: int,
    amount_cents: int,
    payment_provider: StarsPaymentProvider,
    payment_currency: str,
    status: StarsOrderStatus,
    validation_error_cls: type[Exception],
    auto_product_type: StarsOrderProductType | None = None,
    auto_recipient_username: str | None = None,
    auto_stars_count: int = 0,
    auto_premium_months: int | None = None,
    auto_recipient_user_id: int | None = None,
) -> BalanceTopupDto:
    if auto_product_type == StarsOrderProductType.GIFT:
        raise validation_error_cls("Unsupported order product type.")
    topup = BalanceTopup(
        user_id=user_id,
        amount_cents=amount_cents,
        payment_provider=payment_provider.value,
        payment_currency=payment_currency,
        status=status.value,
        auto_product_type=auto_product_type.value if auto_product_type is not None else None,
        auto_recipient_username=auto_recipient_username,
        auto_stars_count=auto_stars_count,
        auto_premium_months=auto_premium_months,
        auto_recipient_user_id=auto_recipient_user_id,
    )
    async with SQLSessionContext(session_pool=service.session_pool) as (_repository, uow):
        await uow.commit(topup)
    return topup.dto()


async def update_topup(
    *,
    service: StarsOrderService,
    topup_id: int,
    **data: Any,
) -> BalanceTopupDto | None:
    serialized = {
        key: value.value if isinstance(value, StrEnum) else value for key, value in data.items()
    }
    async with SQLSessionContext(session_pool=service.session_pool) as (repository, _uow):
        updated = await repository.balance_topups.update(topup_id=topup_id, **serialized)
        if updated is None:
            return None
        return updated.dto()


async def transition_topup_status(
    *,
    service: StarsOrderService,
    topup_id: int,
    from_statuses: list[StarsOrderStatus],
    to_status: StarsOrderStatus,
    **data: Any,
) -> BalanceTopupDto | None:
    serialized = {
        key: value.value if isinstance(value, StrEnum) else value for key, value in data.items()
    }
    async with SQLSessionContext(session_pool=service.session_pool) as (repository, _uow):
        updated = await repository.balance_topups.update_if_status(
            topup_id=topup_id,
            current_statuses=from_statuses,
            status=to_status.value,
            **serialized,
        )
        if updated is None:
            return None
        return updated.dto()


async def get_topup(*, service: StarsOrderService, topup_id: int) -> BalanceTopupDto | None:
    async with SQLSessionContext(session_pool=service.session_pool) as (repository, _uow):
        topup = await repository.balance_topups.get(topup_id=topup_id)
        if topup is None:
            return None
        return topup.dto()


async def is_topup_paid(*, service: StarsOrderService, topup: BalanceTopupDto) -> tuple[bool, str]:
    topup_order = service._topup_to_order_dto(topup=topup)
    return await service._is_order_paid(order=topup_order)


async def create_external_topup(
    *,
    service: StarsOrderService,
    user_id: int,
    provider: StarsPaymentProvider,
    amount_cents: int,
    description: str,
    validation_error_cls: type[Exception],
    provider_unavailable_error_cls: type[Exception],
    stars_order_error_cls: type[Exception],
    auto_product_type: StarsOrderProductType | None = None,
    auto_recipient_username: str | None = None,
    auto_stars_count: int = 0,
    auto_premium_months: int | None = None,
    auto_recipient_user_id: int | None = None,
) -> StarsOrderDto:
    """Create a balance top-up record and attach the provider invoice to it."""

    service._validate_provider_min_payment_amount(
        provider=provider,
        amount_cents=amount_cents,
    )
    checkout_pricing = service._build_checkout_pricing(
        provider=provider,
        net_amount_cents=amount_cents,
    )
    checkout_amount_usd = price_usd_for_cents(checkout_pricing.invoice_amount_cents)

    created = await create_topup_record(
        service=service,
        user_id=user_id,
        amount_cents=amount_cents,
        payment_provider=provider,
        payment_currency=service._provider_currency(provider=provider),
        status=StarsOrderStatus.CREATING_PAYMENT,
        validation_error_cls=validation_error_cls,
        auto_product_type=auto_product_type,
        auto_recipient_username=auto_recipient_username,
        auto_stars_count=auto_stars_count,
        auto_premium_months=auto_premium_months,
        auto_recipient_user_id=auto_recipient_user_id,
    )

    try:
        updated = await service._create_and_attach_topup_invoice(
            topup=created,
            provider=provider,
            user_id=user_id,
            checkout_pricing=checkout_pricing,
            checkout_amount_usd=checkout_amount_usd,
            description=description,
        )
    except Exception as error:
        error_text = str(error).strip() or error.__class__.__name__
        await update_topup(
            service=service,
            topup_id=created.id,
            status=StarsOrderStatus.FAILED,
            failed_at=datetime_now(),
            error_message=error_text,
        )
        if isinstance(error, validation_error_cls):
            raise
        if isinstance(error, (asyncio.TimeoutError, TimeoutError, ClientError)):
            raise provider_unavailable_error_cls("Payment provider is unavailable.") from error
        raise stars_order_error_cls("Failed to create payment invoice.") from error

    if updated is None:
        raise stars_order_error_cls("Failed to persist top-up invoice.")
    return service._topup_to_order_dto(topup=updated)


async def create_topup_order(
    *,
    service: StarsOrderService,
    provider: StarsPaymentProvider,
    user_id: int,
    amount_cents: int,
    provider_unavailable_error_cls: type[Exception],
    validation_error_cls: type[Exception],
    stars_order_error_cls: type[Exception],
) -> StarsOrderDto:
    """Create a balance top-up paid through an external provider."""

    if provider == StarsPaymentProvider.BALANCE:
        raise provider_unavailable_error_cls(
            "Balance provider is not supported for top-up orders."
        )
    if provider not in EXTERNAL_PAYMENT_PROVIDERS:
        raise provider_unavailable_error_cls(f"{provider.value} payment is not supported.")
    service._ensure_provider_configured(provider=provider)
    prepared = await service._prepare_external_order_payload(
        user_id=user_id,
        recipient_username="balance",
        stars_count=0,
        product_type=StarsOrderProductType.TOPUP,
        premium_months=None,
        forced_amount_cents=amount_cents,
        recipient_user_id=None,
        validation_error_cls=validation_error_cls,
    )
    return await create_external_topup(
        service=service,
        user_id=user_id,
        provider=provider,
        amount_cents=prepared.amount_cents,
        description=prepared.description,
        validation_error_cls=validation_error_cls,
        provider_unavailable_error_cls=provider_unavailable_error_cls,
        stars_order_error_cls=stars_order_error_cls,
    )
