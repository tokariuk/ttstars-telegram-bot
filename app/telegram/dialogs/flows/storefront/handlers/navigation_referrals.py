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
    referrals_page,
    set_referrals_page,
    set_referrals_selected_user_id,
)


async def show_referrals(_: CallbackQuery, __: Button, dialog_manager: DialogManager) -> None:
    clear_notice(dialog_manager)
    set_referrals_selected_user_id(dialog_manager, None)
    await dialog_manager.switch_to(StorefrontSG.referrals, show_mode=ShowMode.EDIT)


async def show_referrals_list(
    _: CallbackQuery,
    __: Button,
    dialog_manager: DialogManager,
) -> None:
    clear_notice(dialog_manager)
    set_referrals_page(dialog_manager, 0)
    set_referrals_selected_user_id(dialog_manager, None)
    await dialog_manager.switch_to(StorefrontSG.referrals_list, show_mode=ShowMode.EDIT)


async def show_referrals_list_current(
    _: CallbackQuery,
    __: Button,
    dialog_manager: DialogManager,
) -> None:
    clear_notice(dialog_manager)
    set_referrals_selected_user_id(dialog_manager, None)
    await dialog_manager.switch_to(StorefrontSG.referrals_list, show_mode=ShowMode.EDIT)


async def withdraw_referral_balance(
    _: CallbackQuery,
    __: Button,
    dialog_manager: DialogManager,
) -> None:
    clear_notice(dialog_manager)
    await dialog_manager.switch_to(StorefrontSG.referrals_withdraw, show_mode=ShowMode.EDIT)


async def referrals_prev_page(
    _: CallbackQuery,
    __: Button,
    dialog_manager: DialogManager,
) -> None:
    set_referrals_selected_user_id(dialog_manager, None)
    set_referrals_page(dialog_manager, referrals_page(dialog_manager) - 1)
    await dialog_manager.switch_to(StorefrontSG.referrals_list, show_mode=ShowMode.EDIT)


async def referrals_next_page(
    _: CallbackQuery,
    __: Button,
    dialog_manager: DialogManager,
) -> None:
    set_referrals_selected_user_id(dialog_manager, None)
    set_referrals_page(dialog_manager, referrals_page(dialog_manager) + 1)
    await dialog_manager.switch_to(StorefrontSG.referrals_list, show_mode=ShowMode.EDIT)


async def show_referrals_page_info(
    callback: CallbackQuery,
    _: Button,
    __: DialogManager,
) -> None:
    await callback.answer()


async def open_referral_member(
    callback: CallbackQuery,
    _: Button,
    dialog_manager: DialogManager,
) -> None:
    clear_notice(dialog_manager)
    item_id = _dialog_item_id(dialog_manager, callback)
    if item_id.isdigit():
        set_referrals_selected_user_id(dialog_manager, int(item_id))
        await dialog_manager.switch_to(StorefrontSG.referrals_details, show_mode=ShowMode.EDIT)
    await callback.answer()
