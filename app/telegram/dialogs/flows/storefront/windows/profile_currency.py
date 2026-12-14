from aiogram.enums.button_style import ButtonStyle
from aiogram_dialog import Window
from aiogram_dialog.widgets.kbd import Button
from aiogram_dialog.widgets.style import Style
from aiogram_dialog.widgets.text import Format

from app.telegram.dialogs.common.premium_emoji import (
    COINS_EMOJI_ID,
    LEFT_SQUARE_EMOJI_ID,
)

from ..getters import currency_getter
from ..handlers import set_currency, show_profile
from ..ids import (
    STOREFRONT_BACK_TO_PROFILE_BUTTON_ID,
    STOREFRONT_SET_CURRENCY_RUB_BUTTON_ID,
    STOREFRONT_SET_CURRENCY_UAH_BUTTON_ID,
    STOREFRONT_SET_CURRENCY_USD_BUTTON_ID,
)
from ..states import StorefrontSG
from .common import banner_preview

profile_currency_window: Window = Window(
    banner_preview(),
    Format("{text}"),
    Button(
        Format("{currency_usd_text}"),
        id=STOREFRONT_SET_CURRENCY_USD_BUTTON_ID,
        on_click=set_currency,
        style=Style(style=ButtonStyle.PRIMARY, emoji_id=COINS_EMOJI_ID),
    ),
    Button(
        Format("{currency_uah_text}"),
        id=STOREFRONT_SET_CURRENCY_UAH_BUTTON_ID,
        on_click=set_currency,
        style=Style(style=ButtonStyle.PRIMARY, emoji_id=COINS_EMOJI_ID),
    ),
    Button(
        Format("{currency_rub_text}"),
        id=STOREFRONT_SET_CURRENCY_RUB_BUTTON_ID,
        on_click=set_currency,
        style=Style(style=ButtonStyle.PRIMARY, emoji_id=COINS_EMOJI_ID),
    ),
    Button(
        Format("{back_button_text}"),
        id=STOREFRONT_BACK_TO_PROFILE_BUTTON_ID,
        on_click=show_profile,
        style=Style(emoji_id=LEFT_SQUARE_EMOJI_ID),
    ),
    state=StorefrontSG.profile_currency,
    getter=currency_getter,
)
