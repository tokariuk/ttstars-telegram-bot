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
    history_page,
    set_history_page,
    set_history_selected_order_id,
)


async def show_history(_: CallbackQuery, __: Button, dialog_manager: DialogManager) -> None:
    clear_notice(dialog_manager)
    set_history_page(dialog_manager, 0)
    set_history_selected_order_id(dialog_manager, None)
    await dialog_manager.switch_to(StorefrontSG.history, show_mode=ShowMode.EDIT)


async def show_history_list(
    _: CallbackQuery,
    __: Button,
    dialog_manager: DialogManager,
) -> None:
    clear_notice(dialog_manager)
    set_history_selected_order_id(dialog_manager, None)
    await dialog_manager.switch_to(StorefrontSG.history, show_mode=ShowMode.EDIT)


async def history_prev_page(
    _: CallbackQuery,
    __: Button,
    dialog_manager: DialogManager,
) -> None:
    set_history_selected_order_id(dialog_manager, None)
    set_history_page(dialog_manager, history_page(dialog_manager) - 1)
    await dialog_manager.switch_to(StorefrontSG.history, show_mode=ShowMode.EDIT)


async def history_next_page(
    _: CallbackQuery,
    __: Button,
    dialog_manager: DialogManager,
) -> None:
    set_history_selected_order_id(dialog_manager, None)
    set_history_page(dialog_manager, history_page(dialog_manager) + 1)
    await dialog_manager.switch_to(StorefrontSG.history, show_mode=ShowMode.EDIT)


async def show_history_page_info(
    callback: CallbackQuery,
    _: Button,
    __: DialogManager,
) -> None:
    await callback.answer()


async def open_history_order(
    callback: CallbackQuery,
    _: Button,
    dialog_manager: DialogManager,
) -> None:
    clear_notice(dialog_manager)
    item_id = _dialog_item_id(dialog_manager, callback)
    if item_id.isdigit():
        set_history_selected_order_id(dialog_manager, int(item_id))
        await dialog_manager.switch_to(StorefrontSG.history_details, show_mode=ShowMode.EDIT)
    await callback.answer()
