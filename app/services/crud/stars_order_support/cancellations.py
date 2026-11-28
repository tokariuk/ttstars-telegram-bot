from __future__ import annotations

from typing import TYPE_CHECKING

from app.enums.stars_order import StarsOrderStatus
from app.models.dto.stars_order import StarsOrderDto
from app.utils.time import datetime_now

if TYPE_CHECKING:
    from app.services.crud.stars_order import StarsOrderService

CANCELLABLE_STATUSES: tuple[StarsOrderStatus, ...] = (
    StarsOrderStatus.CREATING_PAYMENT,
    StarsOrderStatus.PENDING_PAYMENT,
)


async def cancel_open_order(
    *,
    service: StarsOrderService,
    user_id: int,
) -> StarsOrderDto | None:
    open_order = await service.get_open_order(user_id=user_id)
    if open_order is None:
        return None
    if open_order.status not in CANCELLABLE_STATUSES:
        return open_order
    topup_id = service._decode_topup_order_id(order_id=open_order.id)
    if topup_id is not None:
        return await _cancel_topup(
            service=service,
            topup_id=topup_id,
            expected_user_id=user_id,
        )
    return await service._update_order(
        order_id=open_order.id,
        status=StarsOrderStatus.CANCELED,
        canceled_at=datetime_now(),
    )


async def cancel_order(
    *,
    service: StarsOrderService,
    user_id: int,
    order_id: int,
) -> StarsOrderDto | None:
    topup_id = service._decode_topup_order_id(order_id=order_id)
    if topup_id is not None:
        return await _cancel_topup(
            service=service,
            topup_id=topup_id,
            expected_user_id=user_id,
        )
    return await _cancel_stars_order(
        service=service,
        user_id=user_id,
        order_id=order_id,
    )


async def _cancel_topup(
    *,
    service: StarsOrderService,
    topup_id: int,
    expected_user_id: int,
) -> StarsOrderDto | None:
    topup = await service._get_topup(topup_id=topup_id)
    if topup is None or topup.user_id != expected_user_id:
        return None
    if topup.status not in CANCELLABLE_STATUSES:
        return service._topup_to_order_dto(topup=topup)
    canceled = await service._transition_topup_status(
        topup_id=topup.id,
        from_statuses=list(CANCELLABLE_STATUSES),
        to_status=StarsOrderStatus.CANCELED,
        canceled_at=datetime_now(),
    )
    if canceled is not None:
        return service._topup_to_order_dto(topup=canceled)
    latest = await service._get_topup(topup_id=topup.id)
    if latest is None or latest.user_id != expected_user_id:
        return None
    return service._topup_to_order_dto(topup=latest)


async def _cancel_stars_order(
    *,
    service: StarsOrderService,
    user_id: int,
    order_id: int,
) -> StarsOrderDto | None:
    order = await service.get(order_id=order_id)
    if order is None or order.user_id != user_id:
        return None
    if order.status not in CANCELLABLE_STATUSES:
        return order

    canceled_order = await service._transition_order_status(
        order_id=order.id,
        from_statuses=list(CANCELLABLE_STATUSES),
        to_status=StarsOrderStatus.CANCELED,
        canceled_at=datetime_now(),
    )
    if canceled_order is not None:
        return canceled_order

    latest_order = await service.get(order_id=order.id)
    if latest_order is None or latest_order.user_id != user_id:
        return None
    return latest_order
