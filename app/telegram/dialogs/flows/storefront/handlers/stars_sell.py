from __future__ import annotations

import contextlib

from aiogram.enums.button_style import ButtonStyle
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LabeledPrice,
    Message,
)
from aiogram_dialog import DialogManager, ShowMode
from aiogram_dialog.widgets.input import MessageInput
from aiogram_dialog.widgets.kbd import Button

from app.enums.stars_sell_order import StarsSellPayoutMethod
from app.services.crud.stars_sell_order import (
    ValidationError as SellValidationError,
)
from app.services.crud.stars_sell_order import (
    detect_payout_method,
    normalize_payout_destination,
)
from app.services.display_money import display_money_for_user
from app.telegram.dialogs.common import get_i18n, get_user
from app.telegram.dialogs.common.premium_emoji import CLOSE_EMOJI_ID
from app.telegram.keyboards.callback_data.order import CDStarsSellInvoiceCancel

from ..states import StorefrontSG
from .shared import (
    set_notice,
    set_stars_sell_count,
    set_stars_sell_payout_method,
    set_stars_sell_wallet,
    stars_order_service,
    stars_sell_count,
    stars_sell_order_service,
    stars_sell_payout_method,
    stars_sell_wallet,
)


async def handle_stars_sell_stars_input(
    message: Message,
    _: MessageInput,
    dialog_manager: DialogManager,
) -> None:
    i18n = get_i18n(dialog_manager=dialog_manager)
    raw = (message.text or "").strip()
    if not raw.isdigit():
        set_notice(dialog_manager, str(i18n.messages.stars_sell_stars_invalid()))
        await dialog_manager.switch_to(StorefrontSG.stars_sell_stars, show_mode=ShowMode.EDIT)
        with contextlib.suppress(Exception):
            await message.delete()
        return

    stars_value = int(raw)
    service = stars_sell_order_service(dialog_manager)
    try:
        quote = service.build_quote(stars_count=stars_value)
    except Exception:
        set_notice(
            dialog_manager,
            str(
                i18n.messages.stars_sell_stars_out_of_range(
                    min_stars=service.min_stars,
                    max_stars=service.max_stars,
                )
            ),
        )
        await dialog_manager.switch_to(StorefrontSG.stars_sell_stars, show_mode=ShowMode.EDIT)
        with contextlib.suppress(Exception):
            await message.delete()
        return

    set_stars_sell_count(dialog_manager, quote.stars_count)
    await dialog_manager.switch_to(StorefrontSG.stars_sell_wallet, show_mode=ShowMode.EDIT)
    with contextlib.suppress(Exception):
        await message.delete()


async def handle_stars_sell_wallet_input(
    message: Message,
    _: MessageInput,
    dialog_manager: DialogManager,
) -> None:
    i18n = get_i18n(dialog_manager=dialog_manager)
    raw = (message.text or "").strip()
    payout_method = detect_payout_method(raw)
    normalized_wallet: str | None = None
    if payout_method is not None:
        try:
            normalized_wallet = normalize_payout_destination(
                payout_method=payout_method,
                value=raw,
            )
        except SellValidationError:
            normalized_wallet = None
    if normalized_wallet is None:
        set_notice(dialog_manager, str(i18n.messages.stars_sell_wallet_invalid()))
        await dialog_manager.switch_to(StorefrontSG.stars_sell_wallet, show_mode=ShowMode.EDIT)
        with contextlib.suppress(Exception):
            await message.delete()
        return

    set_stars_sell_wallet(dialog_manager, normalized_wallet)
    set_stars_sell_payout_method(dialog_manager, payout_method)
    await dialog_manager.switch_to(StorefrontSG.stars_sell_payment, show_mode=ShowMode.EDIT)
    with contextlib.suppress(Exception):
        await message.delete()


async def send_stars_sell_invoice(
    callback: CallbackQuery,
    _: Button,
    dialog_manager: DialogManager,
) -> None:
    i18n = get_i18n(dialog_manager=dialog_manager)
    service = stars_sell_order_service(dialog_manager)
    user = get_user(dialog_manager=dialog_manager)
    money = await display_money_for_user(
        stars_order_service=stars_order_service(dialog_manager),
        user=user,
    )

    selected_count = stars_sell_count(dialog_manager)
    if selected_count is None:
        set_notice(dialog_manager, str(i18n.messages.stars_sell_stars_missing()))
        await dialog_manager.switch_to(StorefrontSG.stars_sell_stars, show_mode=ShowMode.EDIT)
        with contextlib.suppress(Exception):
            await callback.answer()
        return

    wallet = stars_sell_wallet(dialog_manager)
    if wallet is None:
        set_notice(dialog_manager, str(i18n.messages.stars_sell_wallet_missing()))
        await dialog_manager.switch_to(StorefrontSG.stars_sell_wallet, show_mode=ShowMode.EDIT)
        with contextlib.suppress(Exception):
            await callback.answer()
        return

    payout_method = stars_sell_payout_method(dialog_manager) or detect_payout_method(wallet)
    if payout_method is None:
        payout_method = StarsSellPayoutMethod.TON_USDT

    try:
        create_result = await service.create_or_refresh_pending_order(
            user_id=user.id,
            stars_count=selected_count,
            payout_wallet=wallet,
            payout_method=payout_method,
        )
        order = create_result.order
    except Exception:
        set_notice(dialog_manager, str(i18n.messages.stars_sell_order_create_failed()))
        await dialog_manager.switch_to(StorefrontSG.stars_sell_payment, show_mode=ShowMode.EDIT)
        with contextlib.suppress(Exception):
            await callback.answer()
        return

    bot = callback.bot
    if bot is None:
        set_notice(dialog_manager, str(i18n.messages.stars_sell_invoice_send_failed()))
        await dialog_manager.switch_to(StorefrontSG.stars_sell_payment, show_mode=ShowMode.EDIT)
        with contextlib.suppress(Exception):
            await callback.answer()
        return

    try:
        invoice_message = await bot.send_invoice(
            chat_id=user.id,
            title=str(i18n.messages.stars_sell_invoice_title()),
            description=str(
                i18n.messages.stars_sell_invoice_description(
                    stars_count=order.stars_count,
                    payout_amount=money.format(order.payout_amount_cents),
                    currency=money.currency,
                    hold_days_text=str(i18n.messages.stars_sell_days(count=service.hold_days)),
                )
            ),
            payload=order.invoice_payload,
            currency="XTR",
            prices=[
                LabeledPrice(
                    label=str(
                        i18n.messages.stars_sell_invoice_label(stars_count=order.stars_count)
                    ),
                    amount=order.invoice_total_amount,
                ),
            ],
            start_parameter=f"ttstars-sell-{order.id}",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text=str(i18n.buttons.stars_sell_invoice_pay()),
                            pay=True,
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            text=str(i18n.buttons.stars_sell_invoice_cancel()),
                            callback_data=CDStarsSellInvoiceCancel(order_id=order.id).pack(),
                            icon_custom_emoji_id=CLOSE_EMOJI_ID,
                            style=ButtonStyle.DANGER,
                        ),
                    ],
                ],
            ),
        )
        await service.attach_invoice_message(
            order_id=order.id,
            message_id=invoice_message.message_id,
        )
    except Exception as error:
        if not create_result.reused_existing:
            await service.mark_invoice_send_failed(order_id=order.id, reason=str(error))
        set_notice(dialog_manager, str(i18n.messages.stars_sell_invoice_send_failed()))
        await dialog_manager.switch_to(StorefrontSG.stars_sell_payment, show_mode=ShowMode.EDIT)
        with contextlib.suppress(Exception):
            await callback.answer()
        return

    if create_result.replaced_existing:
        message_text = i18n.messages.stars_sell_invoice_replaced(order_id=order.id)
    elif create_result.reused_existing:
        message_text = i18n.messages.stars_sell_invoice_resent(order_id=order.id)
    else:
        message_text = i18n.messages.stars_sell_invoice_sent(order_id=order.id)

    set_notice(dialog_manager, str(message_text))
    await dialog_manager.switch_to(StorefrontSG.stars_sell_payment, show_mode=ShowMode.EDIT)
    with contextlib.suppress(Exception):
        await callback.answer()


__all__ = [
    "handle_stars_sell_stars_input",
    "handle_stars_sell_wallet_input",
    "send_stars_sell_invoice",
]
