from __future__ import annotations

import json
import logging
from typing import Any

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import JSONResponse

from app.endpoints.webhook_ip import parse_trusted_sources, validate_source_or_raise
from app.enums.stars_order import StarsOrderStatus
from app.models.dto.stars_order import StarsOrderDto
from app.services.crud import StarsOrderService
from app.telegram.notifications import notify_order_terminal
from app.utils.routes import normalize_route_path

logger = logging.getLogger(__name__)


def create_router(
    invoice_webhook_path: str,
    *,
    trusted_ips: str | None = None,
    trust_forwarded_ip: bool = False,
) -> APIRouter:
    router = APIRouter(tags=["ton-pay"])
    trusted_sources = parse_trusted_sources(trusted_ips)
    normalized_invoice_webhook_path = _normalize_route_path(
        invoice_webhook_path,
        default="/ton-pay/webhook",
    )

    @router.post(normalized_invoice_webhook_path)
    async def ton_invoice_webhook(request: Request) -> JSONResponse:
        validate_source_or_raise(
            request=request,
            trusted_sources=trusted_sources,
            trust_forwarded_ip=trust_forwarded_ip,
        )
        try:
            raw_body = await request.body()
            payload = json.loads(raw_body.decode("utf-8") if raw_body else "{}")
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            logger.warning("Invalid TONConsole invoice webhook payload: %s", error)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid JSON payload.",
            ) from error

        invoice_payload = _extract_invoice_webhook_payload(payload)
        invoice_id = _string_or_none(invoice_payload.get("id"))
        invoice_status = _string_or_none(invoice_payload.get("status"))
        if invoice_id is None:
            logger.warning("TONConsole invoice webhook without id: %s", payload)
            return JSONResponse({"ok": True, "ignored": True})

        logger.info(
            "TONConsole invoice webhook received: invoice_id=%s status=%s",
            invoice_id,
            invoice_status or "-",
        )
        stars_order_service: StarsOrderService = request.app.state.stars_order_service
        order = await stars_order_service.process_ton_invoice_webhook_payment(
            invoice_id=invoice_id,
            webhook_status=invoice_status,
        )
        if order is None:
            logger.warning(
                "TONConsole invoice webhook did not match local payment: invoice_id=%s status=%s",
                invoice_id,
                invoice_status or "-",
            )
            return JSONResponse({"ok": True})

        logger.info(
            "TONConsole invoice webhook processed: "
            "invoice_id=%s order_id=%s status=%s provider_status=%s",
            invoice_id,
            order.id,
            order.status.value,
            order.provider_status or "-",
        )
        if order.status in {StarsOrderStatus.COMPLETED, StarsOrderStatus.FAILED}:
            await _notify_user_order_terminal(request=request, order=order)
        return JSONResponse({"ok": True})

    return router


def _normalize_route_path(path: str, *, default: str) -> str:
    raw = path.strip()
    if not raw:
        return default
    return normalize_route_path(raw).rstrip("/")


def _extract_invoice_webhook_payload(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {}
    for key in ("invoice", "data", "payload"):
        nested = payload.get(key)
        if isinstance(nested, dict) and "id" in nested:
            return nested
    return payload


def _string_or_none(value: Any) -> str | None:
    if value is None:
        return None
    normalized = str(value).strip()
    return normalized or None


async def _notify_user_order_terminal(*, request: Request, order: StarsOrderDto) -> None:
    """Report a terminal TON payment exactly once, through the shared notifier."""

    stars_order_service: StarsOrderService = request.app.state.stars_order_service
    await notify_order_terminal(
        bot=request.app.state.bot,
        i18n_middleware=request.app.state.i18n_middleware,
        user_service=request.app.state.user_service,
        order=order,
        redis=stars_order_service.redis,
    )
