from __future__ import annotations

from aiogram.types import CallbackQuery
from aiogram_dialog import DialogManager, ShowMode
from aiogram_dialog.widgets.kbd import Button

from ..states import StorefrontSG
from .navigation_common import (
    _dialog_item_id,
)
from .shared import (
    clear_notice,
    clear_stars_sell_draft,
    set_stars_sell_history_page,
    set_stars_sell_history_selected_order_id,
    stars_sell_history_page,
)


async def show_stars_sell(_: CallbackQuery, __: Button, dialog_manager: DialogManager) -> None:
    clear_notice(dialog_manager)
    clear_stars_sell_draft(dialog_manager)
    set_stars_sell_history_page(dialog_manager, 0)
    set_stars_sell_history_selected_order_id(dialog_manager, None)
    await dialog_manager.switch_to(StorefrontSG.stars_sell_menu, show_mode=ShowMode.EDIT)


async def show_stars_sell_menu(
    _: CallbackQuery,
    __: Button,
    dialog_manager: DialogManager,
) -> None:
    clear_notice(dialog_manager)
    await dialog_manager.switch_to(StorefrontSG.stars_sell_menu, show_mode=ShowMode.EDIT)


async def show_stars_sell_stars(
    _: CallbackQuery,
    __: Button,
    dialog_manager: DialogManager,
) -> None:
    clear_notice(dialog_manager)
    await dialog_manager.switch_to(StorefrontSG.stars_sell_stars, show_mode=ShowMode.EDIT)


async def show_stars_sell_wallet(
    _: CallbackQuery,
    __: Button,
    dialog_manager: DialogManager,
) -> None:
    clear_notice(dialog_manager)
    await dialog_manager.switch_to(StorefrontSG.stars_sell_wallet, show_mode=ShowMode.EDIT)


async def show_stars_sell_payment(
    _: CallbackQuery,
    __: Button,
    dialog_manager: DialogManager,
) -> None:
    clear_notice(dialog_manager)
    await dialog_manager.switch_to(StorefrontSG.stars_sell_payment, show_mode=ShowMode.EDIT)


async def show_stars_sell_history(
    _: CallbackQuery,
    __: Button,
    dialog_manager: DialogManager,
) -> None:
    clear_notice(dialog_manager)
    set_stars_sell_history_selected_order_id(dialog_manager, None)
    await dialog_manager.switch_to(StorefrontSG.stars_sell_history, show_mode=ShowMode.EDIT)


async def stars_sell_history_prev_page(
    _: CallbackQuery,
    __: Button,
    dialog_manager: DialogManager,
) -> None:
    set_stars_sell_history_selected_order_id(dialog_manager, None)
    set_stars_sell_history_page(dialog_manager, stars_sell_history_page(dialog_manager) - 1)
    await dialog_manager.switch_to(StorefrontSG.stars_sell_history, show_mode=ShowMode.EDIT)


async def stars_sell_history_next_page(
    _: CallbackQuery,
    __: Button,
    dialog_manager: DialogManager,
) -> None:
    set_stars_sell_history_selected_order_id(dialog_manager, None)
    set_stars_sell_history_page(dialog_manager, stars_sell_history_page(dialog_manager) + 1)
    await dialog_manager.switch_to(StorefrontSG.stars_sell_history, show_mode=ShowMode.EDIT)


async def show_stars_sell_history_page_info(
    callback: CallbackQuery,
    _: Button,
    __: DialogManager,
) -> None:
    await callback.answer()


async def open_stars_sell_history_order(
    callback: CallbackQuery,
    _: Button,
    dialog_manager: DialogManager,
) -> None:
    clear_notice(dialog_manager)
    item_id = _dialog_item_id(dialog_manager, callback)
    if item_id.isdigit():
        set_stars_sell_history_selected_order_id(dialog_manager, int(item_id))
        await dialog_manager.switch_to(
            StorefrontSG.stars_sell_history_details,
            show_mode=ShowMode.EDIT,
        )
    await callback.answer()
