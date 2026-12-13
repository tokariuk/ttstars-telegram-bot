from __future__ import annotations

from aiogram.types import CallbackQuery
from aiogram_dialog import DialogManager, ShowMode
from aiogram_dialog.widgets.kbd import Button

from app.telegram.dialogs.common import get_i18n, get_user

from ..ids import (
    STOREFRONT_SET_CURRENCY_RUB_BUTTON_ID,
    STOREFRONT_SET_CURRENCY_UAH_BUTTON_ID,
    STOREFRONT_SET_CURRENCY_USD_BUTTON_ID,
)
from ..states import StorefrontSG
from .navigation_common import (
    _set_topup_origin,
)
from .shared import (
    clear_notice,
    set_notice,
    user_service,
)

_CURRENCY_BY_BUTTON_ID: dict[str, str] = {
    STOREFRONT_SET_CURRENCY_USD_BUTTON_ID: "USD",
    STOREFRONT_SET_CURRENCY_UAH_BUTTON_ID: "UAH",
    STOREFRONT_SET_CURRENCY_RUB_BUTTON_ID: "RUB",
}


async def show_menu(_: CallbackQuery, __: Button, dialog_manager: DialogManager) -> None:
    clear_notice(dialog_manager)
    _set_topup_origin(dialog_manager, from_profile=False)
    await dialog_manager.switch_to(StorefrontSG.menu, show_mode=ShowMode.EDIT)


async def show_calculator(_: CallbackQuery, __: Button, dialog_manager: DialogManager) -> None:
    clear_notice(dialog_manager)
    await dialog_manager.switch_to(StorefrontSG.calculator, show_mode=ShowMode.EDIT)


async def show_profile(_: CallbackQuery, __: Button, dialog_manager: DialogManager) -> None:
    clear_notice(dialog_manager)
    _set_topup_origin(dialog_manager, from_profile=False)
    await dialog_manager.switch_to(StorefrontSG.profile, show_mode=ShowMode.EDIT)


async def show_promo(_: CallbackQuery, __: Button, dialog_manager: DialogManager) -> None:
    clear_notice(dialog_manager)
    await dialog_manager.switch_to(StorefrontSG.promo, show_mode=ShowMode.EDIT)


async def show_faq(_: CallbackQuery, __: Button, dialog_manager: DialogManager) -> None:
    clear_notice(dialog_manager)
    await dialog_manager.switch_to(StorefrontSG.faq, show_mode=ShowMode.EDIT)


async def show_topup_amount(_: CallbackQuery, __: Button, dialog_manager: DialogManager) -> None:
    clear_notice(dialog_manager)
    _set_topup_origin(dialog_manager, from_profile=False)
    await dialog_manager.switch_to(StorefrontSG.topup_amount, show_mode=ShowMode.EDIT)


async def show_topup_amount_from_profile(
    _: CallbackQuery,
    __: Button,
    dialog_manager: DialogManager,
) -> None:
    clear_notice(dialog_manager)
    _set_topup_origin(dialog_manager, from_profile=True)
    await dialog_manager.switch_to(StorefrontSG.topup_amount, show_mode=ShowMode.EDIT)


async def show_currency(_: CallbackQuery, __: Button, dialog_manager: DialogManager) -> None:
    clear_notice(dialog_manager)
    await dialog_manager.switch_to(StorefrontSG.profile_currency, show_mode=ShowMode.EDIT)


async def set_currency(
    callback: CallbackQuery,
    button: Button,
    dialog_manager: DialogManager,
) -> None:
    currency = _CURRENCY_BY_BUTTON_ID.get(button.widget_id or "")
    if currency is None:
        return
    user = get_user(dialog_manager=dialog_manager)
    updated = await user_service(dialog_manager).set_currency(
        user_id=user.id,
        currency=currency,
    )
    if updated is not None:
        i18n = get_i18n(dialog_manager=dialog_manager)
        set_notice(
            dialog_manager,
            str(i18n.messages.currency_updated(currency=currency)),
        )
    await dialog_manager.switch_to(StorefrontSG.profile, show_mode=ShowMode.EDIT)
