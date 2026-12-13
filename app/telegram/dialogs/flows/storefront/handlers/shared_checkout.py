from __future__ import annotations

from typing import Any

from aiogram.enums.button_style import ButtonStyle
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InputRichMessage,
)
from aiogram_dialog import DialogManager

from app.enums.stars_order import StarsOrderProductType, StarsPaymentProvider
from app.models.dto.stars_order import StarsOrderDto
from app.money import fiat_minor_exponent, format_minor_units
from app.services.crud.stars_order import CheckoutPricing
from app.services.crud.stars_order_support.pricing import payer_total_minor
from app.services.display_money import DisplayMoney, display_money_for_user
from app.stars import price_usd_for_cents
from app.telegram.dialogs.common import get_i18n, get_user
from app.telegram.dialogs.common.premium_emoji import CLOSE_EMOJI_ID, WALLET_EMOJI_ID
from app.telegram.html import escape_text
from app.telegram.keyboards.callback_data.order import CDOrderCheckoutCancel

from .shared_services import stars_order_service


def _checkout_payment_amount(
    *,
    order: StarsOrderDto,
    pricing: CheckoutPricing,
) -> tuple[str, str]:
    currency = (order.payment_currency or "").strip().upper()
    if fiat_minor_exponent(currency) is not None:
        minor = payer_total_minor(
            provider=order.payment_provider,
            customer_total_cents=pricing.customer_total_cents,
            currency=currency,
            fx_rate=order.fx_rate,
            provider_amount_minor=order.provider_amount_minor,
        )
        # Legacy Monobank orders predate the stored FX snapshot; their provider
        # amount is still exact, so keep showing it.
        if (
            minor is None
            and order.payment_provider == StarsPaymentProvider.MONOBANK_PAY
            and order.provider_amount_minor
        ):
            minor = int(order.provider_amount_minor)
        if minor is not None:
            text = format_minor_units(minor=minor, currency=currency)
            if text is not None:
                return text, currency
    return price_usd_for_cents(pricing.customer_total_cents), "USD"


def order_checkout_message_text(
    *,
    i18n: Any,
    order: StarsOrderDto,
    pricing: CheckoutPricing,
    fee_text: str,
    money: DisplayMoney,
) -> str:
    amount = money.format(order.amount_cents)
    pay_amount, pay_currency = _checkout_payment_amount(order=order, pricing=pricing)
    if order.product_type == StarsOrderProductType.TOPUP:
        text = str(
            i18n.messages.order_checkout_message_topup(
                amount=amount,
                fee_text=fee_text,
                pay_amount=pay_amount,
                currency=money.currency,
                pay_currency=pay_currency,
            )
        )
    elif order.product_type == StarsOrderProductType.PREMIUM:
        text = str(
            i18n.messages.order_checkout_message_premium(
                months=order.premium_months or 0,
                recipient=escape_text(order.recipient_username),
                amount=amount,
                fee_text=fee_text,
                pay_amount=pay_amount,
                currency=money.currency,
                pay_currency=pay_currency,
            )
        )
    else:
        text = str(
            i18n.messages.order_checkout_message_stars(
                stars=order.stars_count,
                recipient=escape_text(order.recipient_username),
                amount=amount,
                fee_text=fee_text,
                pay_amount=pay_amount,
                currency=money.currency,
                pay_currency=pay_currency,
            )
        )
    return text


async def send_checkout_message(
    *,
    callback: CallbackQuery,
    dialog_manager: DialogManager,
    order: StarsOrderDto,
) -> None:
    if not order.checkout_url:
        return
    i18n = get_i18n(dialog_manager=dialog_manager)
    user = get_user(dialog_manager=dialog_manager)
    bot = callback.bot
    if bot is None:
        raise RuntimeError("Bot is unavailable for sending checkout message.")
    service = stars_order_service(dialog_manager=dialog_manager)
    pricing = service.checkout_pricing_for_order(order=order)
    money = await display_money_for_user(
        stars_order_service=service,
        user=get_user(dialog_manager=dialog_manager),
    )
    fee_text = service.provider_checkout_fee_display_text(
        provider=order.payment_provider,
        net_amount_cents=order.amount_cents,
    )

    sent = await bot.send_rich_message(
        chat_id=user.id,
        rich_message=InputRichMessage(
            html=order_checkout_message_text(
                i18n=i18n,
                order=order,
                pricing=pricing,
                fee_text=fee_text,
                money=money,
            ),
        ),
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=str(i18n.buttons.open_checkout()),
                        url=order.checkout_url,
                        icon_custom_emoji_id=WALLET_EMOJI_ID,
                        style=ButtonStyle.PRIMARY,
                    )
                ],
                [
                    InlineKeyboardButton(
                        text=str(i18n.buttons.cancel_order()),
                        callback_data=CDOrderCheckoutCancel(order_id=order.id).pack(),
                        icon_custom_emoji_id=CLOSE_EMOJI_ID,
                        style=ButtonStyle.DANGER,
                    ),
                ],
            ]
        ),
    )
    await service.set_checkout_message_id(order_id=order.id, message_id=sent.message_id)
