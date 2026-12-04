from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from app.enums.stars_order import StarsOrderProductType, StarsOrderStatus, StarsPaymentProvider
from app.models.dto.balance_topup import BalanceTopupDto
from app.models.dto.stars_order import StarsOrderDto
from app.services.postgres import SQLSessionContext

if TYPE_CHECKING:
    from app.services.crud.stars_order import StarsOrderService


def topup_to_order_dto(*, service: StarsOrderService, topup: BalanceTopupDto) -> StarsOrderDto:
    """Render a balance top-up as an order so both share one history feed."""

    product_type = topup.auto_product_type or StarsOrderProductType.TOPUP
    recipient_username = (
        topup.auto_recipient_username
        if isinstance(topup.auto_recipient_username, str) and topup.auto_recipient_username
        else "balance"
    )
    fulfilled_at = topup.completed_at or topup.credited_at
    return StarsOrderDto(
        id=service._encode_topup_order_id(topup_id=topup.id),
        user_id=topup.user_id,
        recipient_username=recipient_username,
        stars_count=int(topup.auto_stars_count or 0),
        product_type=product_type,
        premium_months=topup.auto_premium_months,
        recipient_user_id=topup.auto_recipient_user_id,
        gift_id=topup.auto_gift_id,
        gift_message=topup.auto_gift_message,
        gift_sender_private=topup.auto_gift_sender_private,
        amount_cents=topup.amount_cents,
        payment_provider=topup.payment_provider,
        payment_currency=topup.payment_currency,
        status=topup.status,
        payment_payload=topup.payment_payload,
        provider_invoice_id=topup.provider_invoice_id,
        provider_reference=topup.provider_reference,
        provider_amount_minor=topup.provider_amount_minor,
        provider_status=topup.provider_status,
        checkout_url=topup.checkout_url,
        checkout_message_id=topup.checkout_message_id,
        funding_topup_id=topup.id,
        funding_provider=topup.payment_provider,
        fragment_tx_hash=None,
        fragment_error=topup.error_message,
        referral_reward_total_cents=0,
        referral_reward_level1_cents=0,
        referral_reward_level2_cents=0,
        referral_reward_level3_cents=0,
        referral_processed_at=None,
        paid_at=topup.paid_at,
        fulfilled_at=fulfilled_at,
        canceled_at=topup.canceled_at,
        failed_at=topup.failed_at,
        created_at=topup.created_at,
        updated_at=topup.updated_at,
    )


async def get_order(*, service: StarsOrderService, order_id: int) -> StarsOrderDto | None:
    topup_id = service._decode_topup_order_id(order_id=order_id)
    if topup_id is not None:
        async with SQLSessionContext(session_pool=service.session_pool) as (repository, _uow):
            topup = await repository.balance_topups.get(topup_id=topup_id)
            if topup is None:
                return None
            return topup_to_order_dto(service=service, topup=topup.dto())

    async with SQLSessionContext(session_pool=service.session_pool) as (repository, _uow):
        order = await repository.stars_orders.get(order_id=order_id)
        if order is None:
            return None
        return order.dto()


async def get_order_by_provider_payload(
    *,
    service: StarsOrderService,
    provider: StarsPaymentProvider,
    payment_payload: str,
) -> StarsOrderDto | None:
    normalized_payload = payment_payload.strip()
    if not normalized_payload:
        return None
    async with SQLSessionContext(session_pool=service.session_pool) as (repository, _uow):
        order = await repository.stars_orders.get_by_provider_payload(
            provider=provider,
            payment_payload=normalized_payload,
        )
        if order is not None:
            return order.dto()
        topup = await repository.balance_topups.get_by_provider_payload(
            provider=provider,
            payment_payload=normalized_payload,
        )
        if topup is None:
            return None
        return topup_to_order_dto(service=service, topup=topup.dto())


async def list_recent_orders(
    *,
    service: StarsOrderService,
    user_id: int,
    limit: int,
) -> list[StarsOrderDto]:
    if limit <= 0:
        return []
    async with SQLSessionContext(session_pool=service.session_pool) as (repository, _uow):
        orders = await repository.stars_orders.list_recent_by_user(
            user_id=user_id,
            limit=limit,
        )
        topups = await repository.balance_topups.list_recent_by_user(
            user_id=user_id,
            limit=limit,
            include_linked=False,
        )
    merged = [order.dto() for order in orders]
    merged.extend(topup_to_order_dto(service=service, topup=item.dto()) for item in topups)
    merged.sort(key=lambda item: (item.created_at, item.id), reverse=True)
    return merged[:limit]


_MAX_PAGE_FETCH_LIMIT = 10_000


def _clamped_fetch_limit(*, page: int, page_size: int) -> int:
    safe_page = max(0, page)
    safe_page_size = max(1, page_size)
    return min(safe_page * safe_page_size + safe_page_size + 1, _MAX_PAGE_FETCH_LIMIT)


def _page_window(*, total_count: int, page: int, page_size: int) -> tuple[bool, int]:
    # Only the first _MAX_PAGE_FETCH_LIMIT rows are reachable through the API, so
    # pagination must not advertise pages beyond that window.
    safe_page_size = max(1, page_size)
    reachable = min(max(total_count, 0), _MAX_PAGE_FETCH_LIMIT)
    total_pages = max(1, (reachable + safe_page_size - 1) // safe_page_size)
    return max(0, page) + 1 < total_pages, total_pages


async def list_recent_orders_page(
    *,
    service: StarsOrderService,
    user_id: int,
    page: int,
    page_size: int,
) -> tuple[list[StarsOrderDto], bool, int]:
    safe_page = max(0, page)
    safe_page_size = max(1, page_size)
    offset = safe_page * safe_page_size
    fetch_limit = _clamped_fetch_limit(page=safe_page, page_size=safe_page_size)
    async with SQLSessionContext(session_pool=service.session_pool) as (repository, _uow):
        orders_count = await repository.stars_orders.count_by_user(user_id=user_id)
        topups_count = await repository.balance_topups.count_by_user(
            user_id=user_id,
            include_linked=False,
        )
        orders = await repository.stars_orders.list_recent_by_user_page(
            user_id=user_id,
            limit=fetch_limit,
            offset=0,
        )
        topups = await repository.balance_topups.list_recent_by_user_page(
            user_id=user_id,
            limit=fetch_limit,
            offset=0,
            include_linked=False,
        )
    merged = [order.dto() for order in orders]
    merged.extend(topup_to_order_dto(service=service, topup=item.dto()) for item in topups)
    merged.sort(key=lambda item: (item.created_at, item.id), reverse=True)

    total_count = orders_count + topups_count
    has_next, total_pages = _page_window(
        total_count=total_count,
        page=safe_page,
        page_size=safe_page_size,
    )
    page_orders = merged[offset : offset + safe_page_size]
    return page_orders, has_next, total_pages


async def list_admin_orders_page(
    *,
    service: StarsOrderService,
    page: int,
    page_size: int,
    user_id: int | None = None,
    status: StarsOrderStatus | None = None,
    provider: StarsPaymentProvider | None = None,
    allowed_providers: Sequence[StarsPaymentProvider] | None = None,
    product_type: StarsOrderProductType | None = None,
    search: str | None = None,
) -> tuple[list[StarsOrderDto], bool, int]:
    safe_page = max(0, page)
    safe_page_size = max(1, page_size)
    safe_offset = safe_page * safe_page_size
    fetch_limit = _clamped_fetch_limit(page=safe_page, page_size=safe_page_size)
    async with SQLSessionContext(session_pool=service.session_pool) as (repository, _uow):
        orders_count = await repository.stars_orders.count_for_admin(
            user_id=user_id,
            status=status,
            provider=provider,
            allowed_providers=allowed_providers,
            product_type=product_type,
            search=search,
        )
        topups_count = await repository.balance_topups.count_for_admin(
            user_id=user_id,
            status=status,
            provider=provider,
            allowed_providers=allowed_providers,
            product_type=product_type,
            search=search,
            include_linked=False,
        )
        orders = await repository.stars_orders.list_for_admin(
            limit=fetch_limit,
            offset=0,
            user_id=user_id,
            status=status,
            provider=provider,
            allowed_providers=allowed_providers,
            product_type=product_type,
            search=search,
        )
        topups = await repository.balance_topups.list_for_admin(
            limit=fetch_limit,
            offset=0,
            user_id=user_id,
            status=status,
            provider=provider,
            allowed_providers=allowed_providers,
            product_type=product_type,
            search=search,
            include_linked=False,
        )
    merged = [order.dto() for order in orders]
    merged.extend(topup_to_order_dto(service=service, topup=item.dto()) for item in topups)
    merged.sort(key=lambda item: (item.created_at, item.id), reverse=True)

    total_count = orders_count + topups_count
    has_next, total_pages = _page_window(
        total_count=total_count,
        page=safe_page,
        page_size=safe_page_size,
    )
    page_orders = merged[safe_offset : safe_offset + safe_page_size]
    return page_orders, has_next, total_pages


async def get_user_order(
    *,
    service: StarsOrderService,
    user_id: int,
    order_id: int,
) -> StarsOrderDto | None:
    topup_id = service._decode_topup_order_id(order_id=order_id)
    if topup_id is not None:
        async with SQLSessionContext(session_pool=service.session_pool) as (repository, _uow):
            topup = await repository.balance_topups.get_by_user(
                user_id=user_id,
                topup_id=topup_id,
            )
            if topup is None:
                return None
            return topup_to_order_dto(service=service, topup=topup.dto())

    async with SQLSessionContext(session_pool=service.session_pool) as (repository, _uow):
        order = await repository.stars_orders.get_by_user(
            user_id=user_id,
            order_id=order_id,
        )
        if order is None:
            return None
        return order.dto()


async def get_open_order(*, service: StarsOrderService, user_id: int) -> StarsOrderDto | None:
    async with SQLSessionContext(session_pool=service.session_pool) as (repository, _uow):
        order = await repository.stars_orders.get_open_for_user(user_id=user_id)
        topup = await repository.balance_topups.get_open_for_user(user_id=user_id)
        order_dto = order.dto() if order is not None else None
        topup_dto = (
            topup_to_order_dto(service=service, topup=topup.dto()) if topup is not None else None
        )
    if order_dto is None:
        return topup_dto
    if topup_dto is None:
        return order_dto
    if topup_dto.created_at >= order_dto.created_at:
        return topup_dto
    return order_dto


async def set_checkout_message_id(
    *,
    service: StarsOrderService,
    order_id: int,
    message_id: int,
) -> None:
    topup_id = service._decode_topup_order_id(order_id=order_id)
    if topup_id is not None:
        async with SQLSessionContext(session_pool=service.session_pool) as (repository, _uow):
            await repository.balance_topups.update(
                topup_id=topup_id,
                checkout_message_id=message_id,
            )
        return
    async with SQLSessionContext(session_pool=service.session_pool) as (repository, _uow):
        await repository.stars_orders.update(order_id=order_id, checkout_message_id=message_id)
