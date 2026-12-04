from __future__ import annotations

import contextlib
import html
import logging
import re
from typing import Any

from aiogram import Bot
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, InputRichMessage
from aiogram_i18n import I18nContext, I18nMiddleware

from app.enums.stars_order import StarsOrderProductType, StarsOrderStatus
from app.models.dto.stars_order import StarsOrderDto
from app.services.crud import UserService
from app.stars import price_usd_for_cents
from app.utils.localization import normalize_i18n_locale

logger = logging.getLogger(__name__)

CLOSE_RESULT_NOTICE_CALLBACK = "storefront_close_result_notice"
TERMINAL_NOTIFY_LOCK_PREFIX = "order:terminal_notify"
TERMINAL_NOTIFY_LOCK_TTL_SECONDS = 86_400
_HTML_TAG_RE = re.compile(r"<[^>]+>")


def i18n_context_for_language(*, i18n_middleware: I18nMiddleware, language: str) -> I18nContext:
    return i18n_middleware.new_context(
        locale=normalize_i18n_locale(language),
        data={},
    )


def close_notice_button_text(*, i18n: I18nContext, language: str) -> str:
    with i18n.use_locale(normalize_i18n_locale(language)):
        return str(i18n.messages.check_notice_close_button())


def tx_line(tx_hash: str | None) -> str:
    if not tx_hash:
        return ""
    return f"\nTX: <code>{html.escape(tx_hash)}</code>"


def completed_text(
    *,
    i18n: I18nContext,
    product_type: StarsOrderProductType,
    stars_count: int,
    recipient: str,
    recipient_user_id: int | None,
    premium_months: int | None,
    amount_usd: str,
    tx_hash: str | None,
) -> str:
    if product_type == StarsOrderProductType.TOPUP:
        return i18n.get("messages-order_result_completed_topup", amount=amount_usd)
    if product_type == StarsOrderProductType.GIFT:
        return i18n.get(
            "messages-order_result_completed_gift",
            recipient_user_id=recipient_user_id or 0,
            amount_usd=amount_usd,
        )
    if product_type == StarsOrderProductType.PREMIUM:
        return i18n.get(
            "messages-order_result_completed_premium",
            recipient=html.escape(recipient),
            premium_months=premium_months or 0,
            tx_line=tx_line(tx_hash),
        )
    return i18n.get(
        "messages-order_result_completed_stars",
        recipient=html.escape(recipient),
        stars_count=stars_count,
        tx_line=tx_line(tx_hash),
    )


def failed_text(
    *,
    i18n: I18nContext,
    product_type: StarsOrderProductType,
    amount_usd: str,
) -> str:
    if product_type == StarsOrderProductType.TOPUP:
        return i18n.get("messages-order_result_failed_topup")
    if product_type == StarsOrderProductType.GIFT:
        return i18n.get("messages-order_result_failed_gift", amount_usd=amount_usd)
    if product_type == StarsOrderProductType.PREMIUM:
        return i18n.get("messages-order_result_failed_premium", amount_usd=amount_usd)
    return i18n.get("messages-order_result_failed_stars", amount_usd=amount_usd)


def plain_text(value: str) -> str:
    """Strip Telegram HTML so a failed rich/HTML send can degrade to plain text."""

    return html.unescape(_HTML_TAG_RE.sub("", value)).strip()


async def notify_order_terminal(
    *,
    bot: Bot,
    i18n_middleware: I18nMiddleware,
    user_service: UserService,
    order: StarsOrderDto,
    redis: Any | None = None,
) -> bool:
    """Send the single terminal payment message and drop the invoice message.

    Both the polling loop and the payment webhooks call this; a Redis lock keeps
    exactly one notification per order. The invoice message is deleted only after
    the result message was delivered, and a failed rich send falls back to plain
    text so a payment is never acknowledged only by a deletion.
    """

    if order.status not in {StarsOrderStatus.COMPLETED, StarsOrderStatus.FAILED}:
        return False

    if redis is not None:
        lock_key = f"{TERMINAL_NOTIFY_LOCK_PREFIX}:{order.id}"
        try:
            acquired = await redis.set(
                lock_key,
                "1",
                ex=TERMINAL_NOTIFY_LOCK_TTL_SECONDS,
                nx=True,
            )
        except Exception:
            logger.exception("Terminal notification lock failed: order_id=%s", order.id)
        else:
            if not acquired:
                return False

    user = await user_service.get(user_id=order.user_id)
    language = user.language if user is not None else "en"
    i18n = i18n_context_for_language(i18n_middleware=i18n_middleware, language=language)
    amount_usd = price_usd_for_cents(order.amount_cents)
    text = (
        completed_text(
            i18n=i18n,
            product_type=order.product_type,
            stars_count=order.stars_count,
            recipient=order.recipient_username,
            recipient_user_id=order.recipient_user_id,
            premium_months=order.premium_months,
            amount_usd=amount_usd,
            tx_hash=order.fragment_tx_hash,
        )
        if order.status == StarsOrderStatus.COMPLETED
        else failed_text(
            i18n=i18n,
            product_type=order.product_type,
            amount_usd=amount_usd,
        )
    )
    markup = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=close_notice_button_text(i18n=i18n, language=language),
                    callback_data=CLOSE_RESULT_NOTICE_CALLBACK,
                ),
            ],
        ]
    )

    if not await _send_result_message(
        bot=bot,
        chat_id=order.user_id,
        order_id=order.id,
        text=text,
        markup=markup,
    ):
        return False

    if order.checkout_message_id is not None:
        with contextlib.suppress(Exception):
            await bot.delete_message(
                chat_id=order.user_id,
                message_id=order.checkout_message_id,
            )
    return True


async def _send_result_message(
    *,
    bot: Bot,
    chat_id: int,
    order_id: int,
    text: str,
    markup: InlineKeyboardMarkup,
) -> bool:
    try:
        await bot.send_rich_message(
            chat_id=chat_id,
            rich_message=InputRichMessage(html=text),
            reply_markup=markup,
        )
        return True
    except Exception:
        logger.exception("Rich order notification failed: order_id=%s", order_id)

    fallback = plain_text(text)
    if not fallback:
        logger.error("Order notification text is empty: order_id=%s", order_id)
        return False
    try:
        await bot.send_message(
            chat_id=chat_id,
            text=fallback,
            reply_markup=markup,
            parse_mode=None,
        )
        return True
    except Exception:
        logger.exception("Plain order notification failed: order_id=%s", order_id)
        return False
