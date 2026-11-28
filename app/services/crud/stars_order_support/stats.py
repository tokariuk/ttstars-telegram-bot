from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import TYPE_CHECKING

from app.enums.stars_order import StarsOrderProductType, StarsOrderStatus
from app.services.postgres import Repository, SQLSessionContext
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


@dataclass(frozen=True, slots=True)
class _AdminCounters:
    orders_total: int
    topups_total: int
    created_last_24h: int
    created_last_7d: int
    paid_last_24h: int
    paid_last_7d: int
    paid_amount_last_24h_cents: int
    paid_amount_last_7d_cents: int
    completed_amount_cents: int
    completed_stars_count: int
    status_counts: dict[str, int]
    topup_status_counts: dict[str, int]
    completed_products: dict[str, dict[str, int]]
    topups_completed_count: int
    topups_completed_amount: int
    order_activity: dict[date, dict[str, int]]
    topup_activity: dict[date, dict[str, int]]


async def _load_admin_counters(
    *,
    repository: Repository,
    since_24h: datetime,
    since_7d: datetime,
    activity_start: datetime,
) -> _AdminCounters:
    orders = repository.stars_orders
    topups = repository.balance_topups
    return _AdminCounters(
        orders_total=await orders.count(),
        topups_total=await topups.count_for_admin(include_linked=False),
        created_last_24h=await orders.count_created_since(since=since_24h)
        + await topups.count_created_since(since=since_24h, include_linked=False),
        created_last_7d=await orders.count_created_since(since=since_7d)
        + await topups.count_created_since(since=since_7d, include_linked=False),
        paid_last_24h=await orders.count_completed_since(since=since_24h)
        + await topups.count_completed_since(since=since_24h, include_linked=False),
        paid_last_7d=await orders.count_completed_since(since=since_7d)
        + await topups.count_completed_since(since=since_7d, include_linked=False),
        paid_amount_last_24h_cents=await orders.sum_completed_amount_since(since=since_24h)
        + await topups.sum_completed_amount_since(since=since_24h, include_linked=False),
        paid_amount_last_7d_cents=await orders.sum_completed_amount_since(since=since_7d)
        + await topups.sum_completed_amount_since(since=since_7d, include_linked=False),
        completed_amount_cents=await orders.sum_completed_amount(),
        completed_stars_count=await orders.sum_completed_stars(),
        status_counts=await orders.count_by_status(),
        topup_status_counts=await topups.count_by_status(include_linked=False),
        completed_products=await orders.completed_breakdown_by_product(),
        topups_completed_count=await topups.count_completed(include_linked=False),
        topups_completed_amount=await topups.sum_completed_amount(include_linked=False),
        order_activity=await orders.activity_by_day_since(since=activity_start),
        topup_activity=await topups.activity_by_day_since(
            since=activity_start,
            include_linked=False,
        ),
    )


def _merge_completed_products(
    counters: _AdminCounters,
) -> dict[str, dict[str, int]]:
    """Fold top-up rows into the legacy TOPUP product bucket."""

    merged = {product: dict(values) for product, values in counters.completed_products.items()}
    legacy_topup = merged.get(StarsOrderProductType.TOPUP.value, {})
    merged[StarsOrderProductType.TOPUP.value] = {
        "count": int(legacy_topup.get("count", 0)) + counters.topups_completed_count,
        "amount_cents": int(legacy_topup.get("amount_cents", 0))
        + counters.topups_completed_amount,
        "stars_count": int(legacy_topup.get("stars_count", 0)),
    }
    return merged


def _combine_status_counts(counters: _AdminCounters) -> dict[StarsOrderStatus, int]:
    return {
        status: int(counters.status_counts.get(status.value, 0))
        + int(counters.topup_status_counts.get(status.value, 0))
        for status in StarsOrderStatus
    }


def _build_product_stats(
    products_raw: dict[str, dict[str, int]],
) -> dict[StarsOrderProductType, AdminProductStats]:
    return {
        product: AdminProductStats(
            count=int(products_raw.get(product.value, {}).get("count", 0)),
            amount_cents=int(products_raw.get(product.value, {}).get("amount_cents", 0)),
            stars_count=int(products_raw.get(product.value, {}).get("stars_count", 0)),
        )
        for product in StarsOrderProductType
    }


async def admin_stats(*, service: StarsOrderService) -> AdminOrdersStats:
    now = datetime_now()
    async with SQLSessionContext(session_pool=service.session_pool) as (repository, _uow):
        counters = await _load_admin_counters(
            repository=repository,
            since_24h=now - timedelta(hours=24),
            since_7d=now - timedelta(days=7),
            activity_start=datetime.combine(
                now.date() - timedelta(days=ACTIVITY_DAYS - 1),
                time.min,
                tzinfo=now.tzinfo,
            ),
        )
    return AdminOrdersStats(
        total_orders=counters.orders_total + counters.topups_total,
        created_last_24h=counters.created_last_24h,
        created_last_7d=counters.created_last_7d,
        paid_last_24h=counters.paid_last_24h,
        paid_last_7d=counters.paid_last_7d,
        paid_amount_last_24h_cents=counters.paid_amount_last_24h_cents,
        paid_amount_last_7d_cents=counters.paid_amount_last_7d_cents,
        completed_amount_cents=counters.completed_amount_cents,
        completed_stars_count=counters.completed_stars_count,
        status_counts=_combine_status_counts(counters),
        completed_products=_build_product_stats(_merge_completed_products(counters)),
        activity_daily=build_admin_activity_series(
            end_date=now.date(),
            days=ACTIVITY_DAYS,
            sources=(counters.order_activity, counters.topup_activity),
        ),
    )
