from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import TYPE_CHECKING

from app.enums.stars_order import StarsOrderProductType, StarsOrderStatus
from app.services.postgres import SQLSessionContext
from app.utils.time import datetime_now

if TYPE_CHECKING:
    from app.services.crud.stars_order import StarsOrderService

ACTIVITY_DAYS: int = 30


@dataclass(frozen=True, slots=True)
class UserProfileStats:
    total_stars_purchased: int
    total_premiums_purchased: int
    total_stars_amount_cents: int
    total_premiums_amount_cents: int


@dataclass(frozen=True, slots=True)
class AdminProductStats:
    count: int = 0
    amount_cents: int = 0
    stars_count: int = 0


@dataclass(frozen=True, slots=True)
class AdminOrderActivityPoint:
    date: date
    created: int = 0
    paid: int = 0
    completed: int = 0
    canceled: int = 0
    failed: int = 0
    revenue_cents: int = 0


@dataclass(frozen=True, slots=True)
class AdminOrdersStats:
    total_orders: int
    created_last_24h: int
    created_last_7d: int
    paid_last_24h: int
    paid_last_7d: int
    paid_amount_last_24h_cents: int
    paid_amount_last_7d_cents: int
    completed_amount_cents: int
    completed_stars_count: int
    status_counts: dict[StarsOrderStatus, int]
    completed_products: dict[StarsOrderProductType, AdminProductStats]
    activity_daily: list[AdminOrderActivityPoint]


def build_admin_activity_series(
    *,
    end_date: date,
    days: int,
    sources: tuple[dict[date, dict[str, int]], ...],
) -> list[AdminOrderActivityPoint]:
    """Merge per-day activity counters from several repositories into one series."""

    safe_days = max(1, days)
    start_date = end_date - timedelta(days=safe_days - 1)
    result: list[AdminOrderActivityPoint] = []
    for offset in range(safe_days):
        current = start_date + timedelta(days=offset)
        merged = {
            "created": 0,
            "paid": 0,
            "completed": 0,
            "canceled": 0,
            "failed": 0,
            "revenue_cents": 0,
        }
        for source in sources:
            values = source.get(current, {})
            for key in merged:
                merged[key] += int(values.get(key, 0))
        result.append(AdminOrderActivityPoint(date=current, **merged))
    return result


async def profile_stats(*, service: StarsOrderService, user_id: int) -> UserProfileStats:
    async with SQLSessionContext(session_pool=service.session_pool) as (repository, _uow):
        total_stars = await repository.stars_orders.sum_completed_stars_by_user(user_id=user_id)
        total_premiums = await repository.stars_orders.count_completed_premiums_by_user(
            user_id=user_id
        )
        total_stars_amount = await repository.stars_orders.sum_completed_stars_amount_by_user(
            user_id=user_id
        )
        total_premiums_amount = (
            await repository.stars_orders.sum_completed_premiums_amount_by_user(user_id=user_id)
        )
    return UserProfileStats(
        total_stars_purchased=total_stars,
        total_premiums_purchased=total_premiums,
        total_stars_amount_cents=total_stars_amount,
        total_premiums_amount_cents=total_premiums_amount,
    )


async def admin_stats(*, service: StarsOrderService) -> AdminOrdersStats:
    now = datetime_now()
    since_24h = now - timedelta(hours=24)
    since_7d = now - timedelta(days=7)
    activity_start = datetime.combine(
        now.date() - timedelta(days=ACTIVITY_DAYS - 1),
        time.min,
        tzinfo=now.tzinfo,
    )
    async with SQLSessionContext(session_pool=service.session_pool) as (repository, _uow):
        orders_total = await repository.stars_orders.count()
        topups_total = await repository.balance_topups.count_for_admin(include_linked=False)
        created_last_24h = await repository.stars_orders.count_created_since(
            since=since_24h
        ) + await repository.balance_topups.count_created_since(
            since=since_24h,
            include_linked=False,
        )
        created_last_7d = await repository.stars_orders.count_created_since(
            since=since_7d
        ) + await repository.balance_topups.count_created_since(
            since=since_7d,
            include_linked=False,
        )
        paid_last_24h = await repository.stars_orders.count_completed_since(
            since=since_24h
        ) + await repository.balance_topups.count_completed_since(
            since=since_24h,
            include_linked=False,
        )
        paid_last_7d = await repository.stars_orders.count_completed_since(
            since=since_7d
        ) + await repository.balance_topups.count_completed_since(
            since=since_7d,
            include_linked=False,
        )
        paid_amount_last_24h_cents = await repository.stars_orders.sum_completed_amount_since(
            since=since_24h
        ) + await repository.balance_topups.sum_completed_amount_since(
            since=since_24h,
            include_linked=False,
        )
        paid_amount_last_7d_cents = await repository.stars_orders.sum_completed_amount_since(
            since=since_7d
        ) + await repository.balance_topups.sum_completed_amount_since(
            since=since_7d,
            include_linked=False,
        )
        completed_amount_cents = await repository.stars_orders.sum_completed_amount()
        completed_stars_count = await repository.stars_orders.sum_completed_stars()
        status_counts_raw = await repository.stars_orders.count_by_status()
        topup_status_counts_raw = await repository.balance_topups.count_by_status(
            include_linked=False
        )
        completed_products_raw = await repository.stars_orders.completed_breakdown_by_product()
        topups_completed_count = await repository.balance_topups.count_completed(
            include_linked=False
        )
        topups_completed_amount = await repository.balance_topups.sum_completed_amount(
            include_linked=False
        )
        order_activity = await repository.stars_orders.activity_by_day_since(since=activity_start)
        topup_activity = await repository.balance_topups.activity_by_day_since(
            since=activity_start,
            include_linked=False,
        )

    legacy_topup = completed_products_raw.get(StarsOrderProductType.TOPUP.value, {})
    merged_topup_count = int(legacy_topup.get("count", 0)) + int(topups_completed_count)
    merged_topup_amount = int(legacy_topup.get("amount_cents", 0)) + int(topups_completed_amount)
    completed_products_raw[StarsOrderProductType.TOPUP.value] = {
        "count": merged_topup_count,
        "amount_cents": merged_topup_amount,
        "stars_count": int(legacy_topup.get("stars_count", 0)),
    }

    status_counts = {
        status: (
            int(status_counts_raw.get(status.value, 0))
            + int(topup_status_counts_raw.get(status.value, 0))
        )
        for status in StarsOrderStatus
    }
    completed_products = {
        product: AdminProductStats(
            count=int(completed_products_raw.get(product.value, {}).get("count", 0)),
            amount_cents=int(completed_products_raw.get(product.value, {}).get("amount_cents", 0)),
            stars_count=int(completed_products_raw.get(product.value, {}).get("stars_count", 0)),
        )
        for product in StarsOrderProductType
    }
    return AdminOrdersStats(
        total_orders=orders_total + topups_total,
        created_last_24h=created_last_24h,
        created_last_7d=created_last_7d,
        paid_last_24h=paid_last_24h,
        paid_last_7d=paid_last_7d,
        paid_amount_last_24h_cents=paid_amount_last_24h_cents,
        paid_amount_last_7d_cents=paid_amount_last_7d_cents,
        completed_amount_cents=completed_amount_cents,
        completed_stars_count=completed_stars_count,
        status_counts=status_counts,
        completed_products=completed_products,
        activity_daily=build_admin_activity_series(
            end_date=now.date(),
            days=ACTIVITY_DAYS,
            sources=(order_activity, topup_activity),
        ),
    )
