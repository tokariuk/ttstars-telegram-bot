from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime
from typing import Any, Optional, cast

from sqlalchemy import Select, and_, desc, func, literal, or_, select, union_all, update

from app.enums.stars_order import StarsOrderProductType, StarsOrderStatus, StarsPaymentProvider
from app.models.sql import StarsOrder, User
from app.services.postgres.repositories.base import BaseRepository


class StarsOrdersRepository(BaseRepository):
    async def activity_by_day_since(
        self,
        *,
        since: datetime,
    ) -> dict[date, dict[str, int]]:
        def event_query(
            timestamp: Any,
            event: str,
            *,
            status: StarsOrderStatus | None = None,
            include_amount: bool = False,
        ) -> Any:
            day = func.date(timestamp).label("day")
            query = select(
                day,
                literal(event).label("event"),
                func.count(StarsOrder.id).label("count"),
                (
                    func.coalesce(func.sum(StarsOrder.amount_cents), 0)
                    if include_amount
                    else literal(0)
                ).label("amount_cents"),
            ).where(timestamp.is_not(None), timestamp >= since)
            if status is not None:
                query = query.where(StarsOrder.status == status.value)
            return query.group_by(day)

        rows = (
            await self.session.execute(
                union_all(
                    event_query(StarsOrder.created_at, "created"),
                    event_query(StarsOrder.paid_at, "paid"),
                    event_query(
                        StarsOrder.fulfilled_at,
                        "completed",
                        status=StarsOrderStatus.COMPLETED,
                        include_amount=True,
                    ),
                    event_query(
                        StarsOrder.canceled_at,
                        "canceled",
                        status=StarsOrderStatus.CANCELED,
                    ),
                    event_query(
                        StarsOrder.failed_at,
                        "failed",
                        status=StarsOrderStatus.FAILED,
                    ),
                )
            )
        ).all()
        result: dict[date, dict[str, int]] = {}
        for raw_day, event, count, amount_cents in rows:
            day = raw_day.date() if isinstance(raw_day, datetime) else raw_day
            values = result.setdefault(
                day,
                {
                    "created": 0,
                    "paid": 0,
                    "completed": 0,
                    "canceled": 0,
                    "failed": 0,
                    "revenue_cents": 0,
                },
            )
            values[str(event)] += int(count or 0)
            if event == "completed":
                values["revenue_cents"] += int(amount_cents or 0)
        return result

    @staticmethod
    def _apply_admin_filters(
        query: Any,
        *,
        user_id: int | None,
        status: StarsOrderStatus | None,
        provider: StarsPaymentProvider | None,
        allowed_providers: Sequence[StarsPaymentProvider] | None,
        product_type: StarsOrderProductType | None,
        search: str | None,
    ) -> Any:
        if user_id is not None and user_id > 0:
            query = query.where(StarsOrder.user_id == user_id)
        if status is not None:
            query = query.where(StarsOrder.status == status.value)
        if provider is not None:
            query = query.where(StarsOrder.payment_provider == provider.value)
        elif allowed_providers:
            query = query.where(
                StarsOrder.payment_provider.in_([item.value for item in allowed_providers])
            )
        if product_type is not None:
            query = query.where(StarsOrder.product_type == product_type.value)

        normalized_search = (search or "").strip()
        if normalized_search:
            conditions: list[Any] = [
                StarsOrder.recipient_username.ilike(f"%{normalized_search}%"),
                StarsOrder.provider_reference.ilike(f"%{normalized_search}%"),
                StarsOrder.payment_payload.ilike(f"%{normalized_search}%"),
                StarsOrder.gift_id.ilike(f"%{normalized_search}%"),
            ]
            if normalized_search.isdigit():
                numeric_value = int(normalized_search)
                conditions.extend(
                    [
                        StarsOrder.id == numeric_value,
                        StarsOrder.user_id == numeric_value,
                        StarsOrder.provider_invoice_id == numeric_value,
                    ]
                )
            query = query.where(or_(*conditions))
        return query

    async def count(self) -> int:
        result = await self.session.scalar(select(func.count(StarsOrder.id)))
        return int(result or 0)

    async def count_for_admin(
        self,
        *,
        user_id: int | None = None,
        status: StarsOrderStatus | None = None,
        provider: StarsPaymentProvider | None = None,
        allowed_providers: Sequence[StarsPaymentProvider] | None = None,
        product_type: StarsOrderProductType | None = None,
        search: str | None = None,
    ) -> int:
        query = select(func.count(StarsOrder.id))
        query = self._apply_admin_filters(
            query,
            user_id=user_id,
            status=status,
            provider=provider,
            allowed_providers=allowed_providers,
            product_type=product_type,
            search=search,
        )
        result = await self.session.scalar(query)
        return int(result or 0)

    async def count_by_user(self, *, user_id: int) -> int:
        result = await self.session.scalar(
            select(func.count(StarsOrder.id)).where(StarsOrder.user_id == user_id)
        )
        return int(result or 0)

    async def count_created_since(self, *, since: datetime) -> int:
        query = select(func.count(StarsOrder.id)).where(StarsOrder.created_at >= since)
        result = await self.session.scalar(query)
        return int(result or 0)

    async def count_paid_since(self, *, since: datetime) -> int:
        query = select(func.count(StarsOrder.id)).where(
            and_(
                StarsOrder.paid_at.is_not(None),
                StarsOrder.paid_at >= since,
            )
        )
        result = await self.session.scalar(query)
        return int(result or 0)

    async def count_completed_since(self, *, since: datetime) -> int:
        query = select(func.count(StarsOrder.id)).where(
            and_(
                StarsOrder.status == StarsOrderStatus.COMPLETED.value,
                StarsOrder.fulfilled_at.is_not(None),
                StarsOrder.fulfilled_at >= since,
            )
        )
        result = await self.session.scalar(query)
        return int(result or 0)

    async def sum_paid_amount_since(self, *, since: datetime) -> int:
        query = select(func.coalesce(func.sum(StarsOrder.amount_cents), 0)).where(
            and_(
                StarsOrder.paid_at.is_not(None),
                StarsOrder.paid_at >= since,
            )
        )
        result = await self.session.scalar(query)
        return int(result or 0)

    async def sum_completed_amount_since(self, *, since: datetime) -> int:
        query = select(func.coalesce(func.sum(StarsOrder.amount_cents), 0)).where(
            and_(
                StarsOrder.status == StarsOrderStatus.COMPLETED.value,
                StarsOrder.fulfilled_at.is_not(None),
                StarsOrder.fulfilled_at >= since,
            )
        )
        result = await self.session.scalar(query)
        return int(result or 0)

    async def sum_completed_amount(self) -> int:
        query = select(func.coalesce(func.sum(StarsOrder.amount_cents), 0)).where(
            StarsOrder.status == StarsOrderStatus.COMPLETED.value
        )
        result = await self.session.scalar(query)
        return int(result or 0)

    async def sum_completed_stars(self) -> int:
        query = select(func.coalesce(func.sum(StarsOrder.stars_count), 0)).where(
            and_(
                StarsOrder.status == StarsOrderStatus.COMPLETED.value,
                StarsOrder.product_type == StarsOrderProductType.STARS.value,
            )
        )
        result = await self.session.scalar(query)
        return int(result or 0)

    async def count_by_status(self) -> dict[str, int]:
        query = select(StarsOrder.status, func.count(StarsOrder.id)).group_by(StarsOrder.status)
        rows = (await self.session.execute(query)).all()
        return {str(status): int(total) for status, total in rows}

    async def completed_breakdown_by_product(self) -> dict[str, dict[str, int]]:
        query = (
            select(
                StarsOrder.product_type,
                func.count(StarsOrder.id),
                func.coalesce(func.sum(StarsOrder.amount_cents), 0),
                func.coalesce(func.sum(StarsOrder.stars_count), 0),
            )
            .where(StarsOrder.status == StarsOrderStatus.COMPLETED.value)
            .group_by(StarsOrder.product_type)
        )
        rows = (await self.session.execute(query)).all()
        return {
            str(product_type): {
                "count": int(count_value),
                "amount_cents": int(amount_cents),
                "stars_count": int(stars_count),
            }
            for product_type, count_value, amount_cents, stars_count in rows
        }

    async def get(self, order_id: int) -> Optional[StarsOrder]:
        return await self._get(StarsOrder, StarsOrder.id == order_id)

    async def get_open_for_user(self, user_id: int) -> Optional[StarsOrder]:
        open_statuses = (
            StarsOrderStatus.CREATING_PAYMENT.value,
            StarsOrderStatus.PENDING_PAYMENT.value,
            StarsOrderStatus.PAYMENT_CONFIRMED.value,
            StarsOrderStatus.FULFILLING.value,
        )
        query: Select[tuple[StarsOrder]] = (
            select(StarsOrder)
            .where(
                and_(
                    StarsOrder.user_id == user_id,
                    StarsOrder.status.in_(open_statuses),
                )
            )
            .order_by(desc(StarsOrder.created_at))
            .limit(1)
        )
        return cast(Optional[StarsOrder], await self.session.scalar(query))

    async def get_by_provider_invoice(
        self,
        *,
        provider: StarsPaymentProvider,
        provider_invoice_id: int,
    ) -> Optional[StarsOrder]:
        return await self._get(
            StarsOrder,
            StarsOrder.payment_provider == provider.value,
            StarsOrder.provider_invoice_id == provider_invoice_id,
        )

    async def get_by_provider_payload(
        self,
        *,
        provider: StarsPaymentProvider,
        payment_payload: str,
    ) -> Optional[StarsOrder]:
        return await self._get(
            StarsOrder,
            StarsOrder.payment_provider == provider.value,
            StarsOrder.payment_payload == payment_payload,
        )

    async def get_by_provider_reference(
        self,
        *,
        provider: StarsPaymentProvider,
        provider_reference: str,
    ) -> Optional[StarsOrder]:
        return await self._get(
            StarsOrder,
            StarsOrder.payment_provider == provider.value,
            StarsOrder.provider_reference == provider_reference,
        )

    async def list_by_provider_status(
        self,
        *,
        provider: StarsPaymentProvider,
        provider_status: str,
        created_after: datetime,
        limit: int,
    ) -> list[StarsOrder]:
        if limit <= 0:
            return []
        query: Select[tuple[StarsOrder]] = (
            select(StarsOrder)
            .where(
                StarsOrder.payment_provider == provider.value,
                StarsOrder.provider_status == provider_status,
                StarsOrder.created_at >= created_after,
            )
            .order_by(StarsOrder.created_at.asc())
            .limit(limit)
        )
        return list(await self.session.scalars(query))

    async def list_pending_for_polling(
        self,
        *,
        limit: int,
        provider: StarsPaymentProvider | None = None,
        pending_created_after: datetime | None = None,
    ) -> list[StarsOrder]:
        if limit <= 0:
            return []
        statuses = (
            StarsOrderStatus.CREATING_PAYMENT.value,
            StarsOrderStatus.PENDING_PAYMENT.value,
            StarsOrderStatus.PAYMENT_CONFIRMED.value,
            StarsOrderStatus.FULFILLING.value,
        )
        query: Select[tuple[StarsOrder]] = select(StarsOrder).where(
            StarsOrder.status.in_(statuses),
            # Top-ups live in balance_topups; legacy copies in store_orders must
            # never be polled (they would credit a payment twice, see migration 019).
            StarsOrder.product_type != StarsOrderProductType.TOPUP.value,
        )
        if pending_created_after is not None:
            query = query.where(
                or_(
                    StarsOrder.status.in_(
                        (
                            StarsOrderStatus.PAYMENT_CONFIRMED.value,
                            StarsOrderStatus.FULFILLING.value,
                        )
                    ),
                    StarsOrder.created_at >= pending_created_after,
                )
            )
        if provider is not None:
            query = query.where(StarsOrder.payment_provider == provider.value)
        query = query.order_by(StarsOrder.created_at.asc()).limit(limit)
        return list(await self.session.scalars(query))

    async def list_for_admin(
        self,
        *,
        limit: int,
        offset: int = 0,
        user_id: int | None = None,
        status: StarsOrderStatus | None = None,
        provider: StarsPaymentProvider | None = None,
        allowed_providers: Sequence[StarsPaymentProvider] | None = None,
        product_type: StarsOrderProductType | None = None,
        search: str | None = None,
    ) -> list[StarsOrder]:
        if limit <= 0:
            return []
        query: Select[tuple[StarsOrder]] = (
            select(StarsOrder)
            .order_by(desc(StarsOrder.created_at), desc(StarsOrder.id))
            .offset(max(offset, 0))
            .limit(limit)
        )
        query = self._apply_admin_filters(
            query,
            user_id=user_id,
            status=status,
            provider=provider,
            allowed_providers=allowed_providers,
            product_type=product_type,
            search=search,
        )
        return list(await self.session.scalars(query))

    async def list_recent_by_user(self, *, user_id: int, limit: int) -> list[StarsOrder]:
        if limit <= 0:
            return []
        query: Select[tuple[StarsOrder]] = (
            select(StarsOrder)
            .where(StarsOrder.user_id == user_id)
            .order_by(desc(StarsOrder.created_at))
            .limit(limit)
        )
        return list(await self.session.scalars(query))

    async def list_recent_by_user_page(
        self,
        *,
        user_id: int,
        limit: int,
        offset: int,
    ) -> list[StarsOrder]:
        if limit <= 0:
            return []
        query: Select[tuple[StarsOrder]] = (
            select(StarsOrder)
            .where(StarsOrder.user_id == user_id)
            .order_by(desc(StarsOrder.created_at))
            .offset(max(offset, 0))
            .limit(limit)
        )
        return list(await self.session.scalars(query))

    async def get_by_user(self, *, user_id: int, order_id: int) -> Optional[StarsOrder]:
        return await self._get(
            StarsOrder,
            StarsOrder.id == order_id,
            StarsOrder.user_id == user_id,
        )

    async def sum_completed_stars_by_user(self, *, user_id: int) -> int:
        query = select(
            func.coalesce(func.sum(StarsOrder.stars_count), 0),
        ).where(
            and_(
                StarsOrder.user_id == user_id,
                StarsOrder.status == StarsOrderStatus.COMPLETED.value,
                StarsOrder.product_type == StarsOrderProductType.STARS.value,
            )
        )
        result = await self.session.scalar(query)
        return int(result or 0)

    async def count_completed_premiums_by_user(self, *, user_id: int) -> int:
        query = select(
            func.coalesce(func.count(StarsOrder.id), 0),
        ).where(
            and_(
                StarsOrder.user_id == user_id,
                StarsOrder.status == StarsOrderStatus.COMPLETED.value,
                StarsOrder.product_type == StarsOrderProductType.PREMIUM.value,
            )
        )
        result = await self.session.scalar(query)
        return int(result or 0)

    async def sum_completed_stars_amount_by_user(self, *, user_id: int) -> int:
        query = select(
            func.coalesce(func.sum(StarsOrder.amount_cents), 0),
        ).where(
            and_(
                StarsOrder.user_id == user_id,
                StarsOrder.status == StarsOrderStatus.COMPLETED.value,
                StarsOrder.product_type == StarsOrderProductType.STARS.value,
            )
        )
        result = await self.session.scalar(query)
        return int(result or 0)

    async def sum_completed_premiums_amount_by_user(self, *, user_id: int) -> int:
        query = select(
            func.coalesce(func.sum(StarsOrder.amount_cents), 0),
        ).where(
            and_(
                StarsOrder.user_id == user_id,
                StarsOrder.status == StarsOrderStatus.COMPLETED.value,
                StarsOrder.product_type == StarsOrderProductType.PREMIUM.value,
            )
        )
        result = await self.session.scalar(query)
        return int(result or 0)

    async def update(self, order_id: int, **data: Any) -> Optional[StarsOrder]:
        return await self._update(
            model=StarsOrder,
            conditions=[StarsOrder.id == order_id],
            load_result=True,
            **data,
        )

    async def update_if_status(
        self,
        *,
        order_id: int,
        current_statuses: list[StarsOrderStatus],
        **data: Any,
    ) -> Optional[StarsOrder]:
        return await self._update(
            model=StarsOrder,
            conditions=[
                StarsOrder.id == order_id,
                StarsOrder.status.in_([status.value for status in current_statuses]),
            ],
            load_result=True,
            **data,
        )

    async def reopen_failed_and_debit(
        self,
        *,
        order_id: int,
        user_id: int,
        amount_cents: int,
        paid_at: datetime,
    ) -> tuple[Optional[StarsOrder], bool]:
        """Reopen a failed order and debit the refunded amount atomically.

        Returns ``(order, debit_failed)``. ``order`` is ``None`` when the status
        compare-and-swap failed; ``debit_failed`` is ``True`` when the user could
        not cover the amount, in which case everything is rolled back.
        """

        reopened = await self.session.execute(
            update(StarsOrder)
            .where(
                StarsOrder.id == order_id,
                StarsOrder.status == StarsOrderStatus.FAILED.value,
            )
            .values(
                status=StarsOrderStatus.PAYMENT_CONFIRMED.value,
                paid_at=paid_at,
                failed_at=None,
                fragment_error=None,
                provider_status="force_retry_after_failed",
            )
            .returning(StarsOrder.id)
        )
        if reopened.one_or_none() is None:
            return None, False

        if amount_cents > 0:
            debited = await self.session.execute(
                update(User)
                .where(
                    User.id == user_id,
                    User.balance_cents >= amount_cents,
                )
                .values(balance_cents=User.balance_cents - amount_cents)
                .returning(User.id)
            )
            if debited.one_or_none() is None:
                await self.session.rollback()
                return None, True

        await self.session.commit()
        return await self._get(StarsOrder, StarsOrder.id == order_id), False

    async def fail_and_refund(
        self,
        *,
        order_id: int,
        current_statuses: list[StarsOrderStatus],
        error_text: str,
        failed_at: datetime,
    ) -> Optional[StarsOrder]:
        """Fail an order and credit its price back, atomically.

        The status change is a compare-and-swap, so an order that was completed
        concurrently is never failed or refunded. The balance credit and the
        refund marker are written in the same transaction as the status change,
        so a crash cannot leave a refunded order without its marker (or the
        reverse).
        """

        updated = await self.session.execute(
            update(StarsOrder)
            .where(
                StarsOrder.id == order_id,
                StarsOrder.status.in_([status.value for status in current_statuses]),
            )
            .values(
                status=StarsOrderStatus.FAILED.value,
                failed_at=failed_at,
                fragment_error=error_text,
                provider_status="delivery_failed",
            )
            .returning(StarsOrder.user_id, StarsOrder.amount_cents)
        )
        row = updated.one_or_none()
        if row is None:
            return None

        user_id = int(row.user_id)
        amount_cents = int(row.amount_cents)
        if amount_cents > 0:
            credited = await self.session.execute(
                update(User)
                .where(User.id == user_id)
                .values(balance_cents=User.balance_cents + amount_cents)
            )
            if credited.rowcount != 1:  # type: ignore[attr-defined]
                raise RuntimeError(
                    f"Failed to refund order {order_id}: user {user_id} was not updated."
                )
            await self.session.execute(
                update(StarsOrder)
                .where(StarsOrder.id == order_id)
                .values(provider_status="delivery_failed_refunded_to_balance")
            )
        await self.session.commit()
        return await self._get(StarsOrder, StarsOrder.id == order_id)
