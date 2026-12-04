from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException, Request, status

from app.services.crud.stars_order import StarsOrderService
from app.services.monobank_pay import MonobankPayService
from app.utils import mjson
from app.utils.routes import normalize_route_path

logger = logging.getLogger(__name__)


def create_router(path: str) -> APIRouter:
    normalized_path = normalize_route_path(path)
    router = APIRouter(include_in_schema=False)

    async def monobank_pay_webhook(request: Request) -> dict[str, bool]:
        monobank_pay_service: MonobankPayService = request.app.state.monobank_pay_service
        stars_order_service: StarsOrderService = request.app.state.stars_order_service
        if not monobank_pay_service.configured:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Monobank Pay is not configured.",
            )

        payload = await _decode_payload_or_raise(request=request)
        event = monobank_pay_service.parse_webhook_event(payload)
        if event is None:
            return {"ok": True}
        if not monobank_pay_service.is_relevant_event(event):
            return {"ok": True}

        try:
            order = await stars_order_service.process_monobank_webhook_event(
                comment=event.comment,
                amount_minor=event.amount_minor,
                item_id=event.item_id,
            )
            logger.info(
                "Monobank webhook processed: item_id=%s amount_minor=%s local_order_id=%s",
                event.item_id,
                event.amount_minor,
                order.id if order is not None else None,
            )
        except Exception:
            logger.exception(
                "Failed to process Monobank webhook: item_id=%s",
                event.item_id,
            )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to process payment.",
            ) from None

        return {"ok": True}

    router.add_api_route(normalized_path, monobank_pay_webhook, methods=["POST"])
    if normalized_path != "/" and not normalized_path.endswith("/"):
        router.add_api_route(f"{normalized_path}/", monobank_pay_webhook, methods=["POST"])

    return router


async def _decode_payload_or_raise(*, request: Request) -> Any:
    try:
        return mjson.decode(await request.body())
    except Exception:
        logger.warning("Monobank webhook rejected: invalid JSON payload")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid payload.",
        ) from None
