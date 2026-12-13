from __future__ import annotations

from typing import Any

from aiogram_dialog import DialogManager

from app.enums.stars_order import StarsPaymentProvider
from app.services.display_money import display_money_for_user
from app.stars import get_premium_pack
from app.telegram.html import username

from .common import (
    PREMIUM_RECIPIENT_USERNAME_KEY,
    banner_url,
    consume_notice,
    current_user,
    get_i18n,
    heleket_pay_configured,
    lzt_pay_configured,
    monobank_pay_configured,
    payment_button_text,
    platega_pay_configured,
    provider_meets_min_payment_amount,
    selected_premium_months,
    ton_pay_configured,
    xrocket_pay_configured,
)


async def premium_plans_getter(dialog_manager: DialogManager, **_: Any) -> dict[str, Any]:
    i18n = get_i18n(dialog_manager=dialog_manager)
    user = await current_user(dialog_manager=dialog_manager)
    service = dialog_manager.middleware_data["stars_order_service"]
    money = await display_money_for_user(stars_order_service=service, user=user)
    selected_months = selected_premium_months(dialog_manager)
    selected_pack = get_premium_pack(months=selected_months)
    pack_3 = get_premium_pack(months=3)
    pack_6 = get_premium_pack(months=6)
    pack_12 = get_premium_pack(months=12)
    recipient_raw = dialog_manager.dialog_data.get(PREMIUM_RECIPIENT_USERNAME_KEY)
    recipient = recipient_raw if isinstance(recipient_raw, str) else ""
    text = str(
        i18n.messages.premium_plans_screen(
            selected_months=selected_pack.months,
            selected_amount=money.format(selected_pack.price_cents),
            amount_3=money.format(pack_3.price_cents),
            amount_6=money.format(pack_6.price_cents),
            amount_12=money.format(pack_12.price_cents),
            recipient=username(recipient),
            currency=money.currency,
        )
    )
    notice = consume_notice(dialog_manager)
    if notice:
        text = f"{text}\n\n{notice}"
    return {
        "text": text,
        "banner_url": banner_url(dialog_manager, "premium"),
        "plan_3_text": i18n.buttons.premium_plan_3(
            amount=money.format(pack_3.price_cents),
            currency=money.currency,
        ),
        "plan_6_text": i18n.buttons.premium_plan_6(
            amount=money.format(pack_6.price_cents),
            currency=money.currency,
        ),
        "plan_12_text": i18n.buttons.premium_plan_12(
            amount=money.format(pack_12.price_cents),
            currency=money.currency,
        ),
        "change_recipient_text": i18n.buttons.change_recipient(),
        "back_button_text": i18n.buttons.back_to_menu(),
    }


async def premium_recipient_getter(dialog_manager: DialogManager, **_: Any) -> dict[str, Any]:
    i18n = get_i18n(dialog_manager=dialog_manager)
    user = await current_user(dialog_manager=dialog_manager)
    service = dialog_manager.middleware_data["stars_order_service"]
    money = await display_money_for_user(stars_order_service=service, user=user)
    months = selected_premium_months(dialog_manager)
    pack = get_premium_pack(months=months)
    recipient_raw = dialog_manager.dialog_data.get(PREMIUM_RECIPIENT_USERNAME_KEY)
    recipient = recipient_raw if isinstance(recipient_raw, str) else ""
    text = str(
        i18n.messages.premium_recipient_screen(
            months=pack.months,
            amount=money.format(pack.price_cents),
            recipient=username(recipient),
            currency=money.currency,
        )
    )
    notice = consume_notice(dialog_manager)
    if notice:
        text = f"{text}\n\n{notice}"
    return {
        "text": text,
        "banner_url": banner_url(dialog_manager, "premium"),
        "buy_for_self_text": i18n.buttons.buy_for_self(),
        "back_plans_text": i18n.buttons.back_to_premium_plans(),
        "back_button_text": i18n.buttons.back_to_menu(),
    }


async def premium_payment_getter(dialog_manager: DialogManager, **_: Any) -> dict[str, Any]:
    i18n = get_i18n(dialog_manager=dialog_manager)
    user = await current_user(dialog_manager=dialog_manager)
    service = dialog_manager.middleware_data["stars_order_service"]
    money = await display_money_for_user(stars_order_service=service, user=user)

    months = selected_premium_months(dialog_manager)
    pack = get_premium_pack(months=months)
    recipient_raw = dialog_manager.dialog_data.get(PREMIUM_RECIPIENT_USERNAME_KEY)
    recipient = recipient_raw if isinstance(recipient_raw, str) else ""

    text = str(
        i18n.messages.premium_payment_screen(
            months=pack.months,
            amount=money.format(pack.price_cents),
            recipient=username(recipient),
            balance=money.format(user.balance_cents),
            currency=money.currency,
        )
    )
    notice = consume_notice(dialog_manager)
    if notice:
        text = f"{text}\n\n{notice}"

    can_pay_base = bool(recipient)
    can_pay_crypto = can_pay_base
    can_pay_ton = bool(can_pay_base and ton_pay_configured(dialog_manager))
    can_pay_platega = bool(can_pay_base and platega_pay_configured(dialog_manager))
    can_pay_monobank = bool(can_pay_base and monobank_pay_configured(dialog_manager))
    can_pay_lzt = bool(can_pay_base and lzt_pay_configured(dialog_manager))
    can_pay_heleket = bool(can_pay_base and heleket_pay_configured(dialog_manager))
    can_pay_xrocket = bool(can_pay_base and xrocket_pay_configured(dialog_manager))

    can_pay_crypto_min_ok = bool(
        can_pay_crypto
        and provider_meets_min_payment_amount(
            dialog_manager,
            provider=StarsPaymentProvider.CRYPTO_BOT,
            amount_cents=pack.price_cents,
        )
    )
    can_pay_platega_min_ok = bool(
        can_pay_platega
        and provider_meets_min_payment_amount(
            dialog_manager,
            provider=StarsPaymentProvider.PLATEGA_PAY,
            amount_cents=pack.price_cents,
        )
    )
    can_pay_monobank_min_ok = bool(
        can_pay_monobank
        and provider_meets_min_payment_amount(
            dialog_manager,
            provider=StarsPaymentProvider.MONOBANK_PAY,
            amount_cents=pack.price_cents,
        )
    )
    can_pay_ton_min_ok = bool(
        can_pay_ton
        and provider_meets_min_payment_amount(
            dialog_manager,
            provider=StarsPaymentProvider.TON_PAY,
            amount_cents=pack.price_cents,
        )
    )
    can_pay_lzt_min_ok = bool(
        can_pay_lzt
        and provider_meets_min_payment_amount(
            dialog_manager,
            provider=StarsPaymentProvider.LZT_PAY,
            amount_cents=pack.price_cents,
        )
    )
    can_pay_heleket_min_ok = bool(
        can_pay_heleket
        and provider_meets_min_payment_amount(
            dialog_manager,
            provider=StarsPaymentProvider.HELEKET_PAY,
            amount_cents=pack.price_cents,
        )
    )
    can_pay_xrocket_min_ok = bool(
        can_pay_xrocket
        and provider_meets_min_payment_amount(
            dialog_manager,
            provider=StarsPaymentProvider.XROCKET_PAY,
            amount_cents=pack.price_cents,
        )
    )

    return {
        "text": text,
        "banner_url": banner_url(dialog_manager, "premium"),
        "pay_balance_text": i18n.buttons.pay_balance(),
        "pay_crypto_text": payment_button_text(
            dialog_manager,
            provider=StarsPaymentProvider.CRYPTO_BOT,
            base_text=str(i18n.buttons.pay_crypto()),
            net_amount_cents=pack.price_cents,
            money=money,
        ),
        "pay_platega_text": payment_button_text(
            dialog_manager,
            provider=StarsPaymentProvider.PLATEGA_PAY,
            base_text=str(i18n.buttons.pay_platega()),
            net_amount_cents=pack.price_cents,
            money=money,
        ),
        "pay_monobank_text": payment_button_text(
            dialog_manager,
            provider=StarsPaymentProvider.MONOBANK_PAY,
            base_text=str(i18n.buttons.pay_monobank()),
            net_amount_cents=pack.price_cents,
            money=money,
        ),
        "pay_ton_text": payment_button_text(
            dialog_manager,
            provider=StarsPaymentProvider.TON_PAY,
            base_text=str(i18n.buttons.pay_ton()),
            net_amount_cents=pack.price_cents,
            money=money,
        ),
        "pay_lzt_text": payment_button_text(
            dialog_manager,
            provider=StarsPaymentProvider.LZT_PAY,
            base_text=str(i18n.buttons.pay_lzt()),
            net_amount_cents=pack.price_cents,
            money=money,
        ),
        "pay_heleket_text": payment_button_text(
            dialog_manager,
            provider=StarsPaymentProvider.HELEKET_PAY,
            base_text=str(i18n.buttons.pay_heleket()),
            net_amount_cents=pack.price_cents,
            money=money,
        ),
        "pay_xrocket_text": payment_button_text(
            dialog_manager,
            provider=StarsPaymentProvider.XROCKET_PAY,
            base_text=str(i18n.buttons.pay_xrocket()),
            net_amount_cents=pack.price_cents,
            money=money,
        ),
        "change_recipient_text": i18n.buttons.change_recipient(),
        "back_plans_text": i18n.buttons.back_to_premium_plans(),
        "back_button_text": i18n.buttons.back_to_menu(),
        "can_pay_balance": bool(recipient) and user.balance_cents >= pack.price_cents,
        "can_pay_crypto": can_pay_crypto,
        "can_pay_ton": can_pay_ton,
        "can_pay_platega": can_pay_platega,
        "can_pay_monobank": can_pay_monobank,
        "can_pay_lzt": can_pay_lzt,
        "can_pay_heleket": can_pay_heleket,
        "can_pay_xrocket": can_pay_xrocket,
        "can_pay_crypto_primary": can_pay_crypto_min_ok,
        "can_pay_ton_primary": can_pay_ton_min_ok,
        "can_pay_platega_primary": can_pay_platega_min_ok,
        "can_pay_monobank_primary": can_pay_monobank_min_ok,
        "can_pay_lzt_primary": can_pay_lzt_min_ok,
        "can_pay_heleket_primary": can_pay_heleket_min_ok,
        "can_pay_xrocket_primary": can_pay_xrocket_min_ok,
        "can_pay_crypto_danger": bool(can_pay_crypto and not can_pay_crypto_min_ok),
        "can_pay_ton_danger": bool(can_pay_ton and not can_pay_ton_min_ok),
        "can_pay_platega_danger": bool(can_pay_platega and not can_pay_platega_min_ok),
        "can_pay_monobank_danger": bool(can_pay_monobank and not can_pay_monobank_min_ok),
        "can_pay_lzt_danger": bool(can_pay_lzt and not can_pay_lzt_min_ok),
        "can_pay_heleket_danger": bool(can_pay_heleket and not can_pay_heleket_min_ok),
        "can_pay_xrocket_danger": bool(can_pay_xrocket and not can_pay_xrocket_min_ok),
    }


__all__ = ["premium_payment_getter", "premium_plans_getter", "premium_recipient_getter"]
