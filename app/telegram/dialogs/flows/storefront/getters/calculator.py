from __future__ import annotations

from typing import Any

from aiogram_dialog import DialogManager

from app.services.display_money import display_money_for_user
from app.stars import MAX_STARS_COUNT, MIN_STARS_COUNT, STAR_SELL_PRICE_USD

from .common import banner_url, consume_notice, current_user, get_i18n


async def calculator_getter(dialog_manager: DialogManager, **_: Any) -> dict[str, Any]:
    i18n = get_i18n(dialog_manager=dialog_manager)
    user = await current_user(dialog_manager=dialog_manager)
    service = dialog_manager.middleware_data["stars_order_service"]
    money = await display_money_for_user(stars_order_service=service, user=user)
    text = str(
        i18n.messages.calculator_screen(
            min_stars=MIN_STARS_COUNT,
            max_stars=MAX_STARS_COUNT,
            star_price=money.format_unit_rate(STAR_SELL_PRICE_USD),
            currency=money.currency,
        )
    )
    notice = consume_notice(dialog_manager)
    if notice:
        text = f"{text}\n\n{notice}"
    return {
        "text": text,
        "banner_url": banner_url(dialog_manager, "calculator"),
        "back_button_text": i18n.buttons.back_to_menu(),
    }


__all__ = ["calculator_getter"]
