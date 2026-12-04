from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, cast

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.enums.stars_order import (
    StarsOrderProductType,
    StarsOrderStatus,
    StarsPaymentProvider,
)
from app.models.sql import User
from app.models.sql.stars_order import StarsOrder
from app.services.postgres import SQLSessionContext
from app.utils.time import datetime_now

from .constants import REFERRAL_LEVELS_COUNT

MONOBANK_WEBHOOK_PAID_STATUS = "paid_webhook"
MONOBANK_WEBHOOK_VERIFIED_STATUS = "paid"
MONOBANK_WEBHOOK_UNVERIFIED_STATUS = "webhook_unverified"
MONOBANK_WEBHOOK_RECONCILE_KEY = "monobank:webhook:reconcile"
MONOBANK_WEBHOOK_RECONCILE_TTL_SECONDS = 55
MONOBANK_WEBHOOK_UNVERIFIED_AFTER = timedelta(minutes=15)

if TYPE_CHECKING:
    from app.models.dto.stars_order import StarsOrderDto
    from app.services.crud.stars_order import PaymentCheckResult, StarsOrderService


async def poll_pending_orders(
    *,
    service: StarsOrderService,
    limit: int,
    logger: logging.Logger,
    provider: StarsPaymentProvider | None = None,
    pending_created_after: datetime | None = None,
) -> list[PaymentCheckResult]:
    if limit <= 0:
        return []
    async with SQLSessionContext(session_pool=service.session_pool) as (repository, _uow):
        pending_orders = await repository.stars_orders.list_pending_for_polling(
            limit=limit,
            provider=provider,
            pending_created_after=pending_created_after,
        )
        pending_topups = await repository.balance_topups.list_pending_for_polling(
            limit=limit,
            provider=provider,
            pending_created_after=pending_created_after,
        )

    semaphore = asyncio.Semaphore(service.poll_concurrency)

    async def verify_order_one(order_id: int) -> PaymentCheckResult | None:
        async with semaphore:
            try:
                return await service.verify_order(order_id=order_id)
            except Exception:
                logger.exception(
                    "Failed to verify pending order %s in polling loop.",
                    order_id,
                )
                return None

    async def verify_topup_one(topup_id: int) -> PaymentCheckResult | None:
        async with semaphore:
            try:
                return await service.verify_order(
                    order_id=service._encode_topup_order_id(topup_id=topup_id)
                )
            except Exception:
                logger.exception(
                    "Failed to verify pending top-up %s in polling loop.",
                    topup_id,
                )
                return None

    results = await asyncio.gather(
        *(verify_order_one(order.id) for order in pending_orders),
        *(verify_topup_one(int(topup.id)) for topup in pending_topups),
    )
    return [result for result in results if result is not None]


async def promote_monobank_webhook_credits(
    *,
    service: StarsOrderService,
    logger: logging.Logger,
) -> None:
    """Mark webhook-credited payments verified once the statement confirms them.

    Fast-path crediting relies on an unsigned webhook, so the statement remains
    the audit trail: an item that never appears in it is flagged for an operator.
    """

    monobank_service = service.monobank_pay_service
    if not monobank_service.configured or not monobank_service.trust_webhook:
        return

    try:
        acquired = await service.redis.set(
            MONOBANK_WEBHOOK_RECONCILE_KEY,
            "1",
            nx=True,
            ex=MONOBANK_WEBHOOK_RECONCILE_TTL_SECONDS,
        )
        if not acquired:
            return

        created_after = datetime_now() - timedelta(hours=2)
        async with SQLSessionContext(session_pool=service.session_pool) as (repository, _uow):
            orders = await repository.stars_orders.list_by_provider_status(
                provider=StarsPaymentProvider.MONOBANK_PAY,
                provider_status=MONOBANK_WEBHOOK_PAID_STATUS,
                created_after=created_after,
                limit=100,
            )
            topups = await repository.balance_topups.list_by_provider_status(
                provider=StarsPaymentProvider.MONOBANK_PAY,
                provider_status=MONOBANK_WEBHOOK_PAID_STATUS,
                created_after=created_after,
                limit=100,
            )
        if not orders and not topups:
            return

        seen_item_ids = await monobank_service.get_statement_item_ids()
        deadline = datetime_now() - MONOBANK_WEBHOOK_UNVERIFIED_AFTER

        for order in orders:
            await _promote_monobank_credit(
                service=service,
                logger=logger,
                row_id=order.id,
                reference=order.provider_reference,
                created_at=order.created_at,
                status=order.status,
                seen_item_ids=seen_item_ids,
                deadline=deadline,
                is_topup=False,
            )
        for topup in topups:
            await _promote_monobank_credit(
                service=service,
                logger=logger,
                row_id=topup.id,
                reference=topup.provider_reference,
                created_at=topup.created_at,
                status=topup.status,
                seen_item_ids=seen_item_ids,
                deadline=deadline,
                is_topup=True,
            )
    except Exception:
        logger.exception("Failed to reconcile Monobank webhook credits.")


async def _promote_monobank_credit(
    *,
    service: StarsOrderService,
    logger: logging.Logger,
    row_id: int,
    reference: str | None,
    created_at: datetime,
    status: str,
    seen_item_ids: set[str],
    deadline: datetime,
    is_topup: bool,
) -> None:
    if status in {StarsOrderStatus.FAILED, StarsOrderStatus.CANCELED}:
        return
    normalized_reference = (reference or "").strip()
    if normalized_reference and normalized_reference in seen_item_ids:
        await _set_monobank_provider_status(
            service=service,
            row_id=row_id,
            provider_status=MONOBANK_WEBHOOK_VERIFIED_STATUS,
            is_topup=is_topup,
        )
        return
    if created_at >= deadline:
        return
    await _set_monobank_provider_status(
        service=service,
        row_id=row_id,
        provider_status=MONOBANK_WEBHOOK_UNVERIFIED_STATUS,
        is_topup=is_topup,
    )
    logger.error(
        "Monobank webhook payment was not found in the statement: %s id=%s reference=%s",
        "top-up" if is_topup else "order",
        row_id,
        normalized_reference or "-",
    )


async def _set_monobank_provider_status(
    *,
    service: StarsOrderService,
    row_id: int,
    provider_status: str,
    is_topup: bool,
) -> None:
    if is_topup:
        await service._update_topup(topup_id=row_id, provider_status=provider_status)
        return
    await service._update_order(order_id=row_id, provider_status=provider_status)


async def apply_referral_rewards(
    *,
    service: StarsOrderService,
    order_id: int,
) -> None:
    if all(percent <= 0 for percent in service.referral_level_percents):
        return

    rewarded_user_ids: set[int] = set()
    async with SQLSessionContext(session_pool=service.session_pool) as (repository, _uow):
        session = repository.session
        order = await _load_locked_order(session=session, order_id=order_id)
        if order is None or order.referral_processed_at is not None:
            return

        if await _finalize_if_non_rewardable(session=session, order=order):
            return

        buyer = await _load_locked_user(session=session, user_id=order.user_id)
        if buyer is None:
            await _mark_referral_processed_empty(session=session, order=order)
            return

        reward_level_cents = await _apply_referral_chain(
            service=service,
            session=session,
            buyer=buyer,
            order=order,
            rewarded_user_ids=rewarded_user_ids,
        )
        _set_order_referral_totals(order=order, reward_level_cents=reward_level_cents)
        await session.commit()

    for user_id in rewarded_user_ids:
        await service._clear_user_cache(user_id=user_id)


async def mark_failed_and_refund(
    *,
    service: StarsOrderService,
    order: StarsOrderDto,
    error_text: str,
    order_error_cls: type[Exception],
    logger: logging.Logger,
) -> StarsOrderDto:
    failed = await service._fail_and_refund_order(order_id=order.id, error_text=error_text)
    if failed is not None:
        return failed

    # The compare-and-swap lost: another worker already completed or failed this
    # order. Returning the current state means an already delivered order is not
    # refunded a second time.
    latest = await service.get(order_id=order.id)
    if latest is None:
        raise order_error_cls("Failed to mark order as failed.")
    return latest


async def _load_locked_order(*, session: AsyncSession, order_id: int) -> StarsOrder | None:
    return cast(
        StarsOrder | None,
        await session.scalar(
            select(StarsOrder).where(StarsOrder.id == order_id).with_for_update()
        ),
    )


async def _load_locked_user(*, session: AsyncSession, user_id: int) -> User | None:
    return cast(
        User | None,
        await session.scalar(select(User).where(User.id == user_id).with_for_update()),
    )


async def _finalize_if_non_rewardable(*, session: AsyncSession, order: StarsOrder) -> bool:
    if (
        order.product_type != StarsOrderProductType.TOPUP.value
        and order.payment_provider != StarsPaymentProvider.BALANCE.value
    ):
        return False
    await _mark_referral_processed_empty(session=session, order=order)
    return True


async def _mark_referral_processed_empty(*, session: AsyncSession, order: StarsOrder) -> None:
    order.referral_processed_at = datetime_now()
    order.referral_reward_total_cents = 0
    order.referral_reward_level1_cents = 0
    order.referral_reward_level2_cents = 0
    order.referral_reward_level3_cents = 0
    await session.commit()


async def _apply_referral_chain(
    *,
    service: StarsOrderService,
    session: AsyncSession,
    buyer: User,
    order: StarsOrder,
    rewarded_user_ids: set[int],
) -> list[int]:
    reward_level_cents = [0, 0, 0]
    visited_user_ids: set[int] = {buyer.id}
    next_referrer_id = buyer.referrer_id

    for level in range(REFERRAL_LEVELS_COUNT):
        if next_referrer_id is None or next_referrer_id in visited_user_ids:
            break
        referrer = await _load_locked_user(session=session, user_id=next_referrer_id)
        if referrer is None:
            break

        visited_user_ids.add(referrer.id)
        reward_cents = service._calculate_referral_reward_cents(
            amount_cents=order.amount_cents,
            percent=service.referral_level_percents[level],
        )
        if reward_cents > 0:
            referrer.referral_balance_cents = int(referrer.referral_balance_cents) + reward_cents
            referrer.referral_earned_cents = int(referrer.referral_earned_cents) + reward_cents
            rewarded_user_ids.add(referrer.id)
        reward_level_cents[level] = reward_cents
        next_referrer_id = referrer.referrer_id
    return reward_level_cents


def _set_order_referral_totals(*, order: StarsOrder, reward_level_cents: list[int]) -> None:
    order.referral_reward_level1_cents = reward_level_cents[0]
    order.referral_reward_level2_cents = reward_level_cents[1]
    order.referral_reward_level3_cents = reward_level_cents[2]
    order.referral_reward_total_cents = sum(reward_level_cents)
    order.referral_processed_at = datetime_now()
