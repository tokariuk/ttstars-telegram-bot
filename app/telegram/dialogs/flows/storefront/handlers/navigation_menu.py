from __future__ import annotations

from aiogram.types import CallbackQuery
from aiogram_dialog import DialogManager, ShowMode
from aiogram_dialog.widgets.kbd import Button

from ..states import StorefrontSG
from .navigation_common import (
    _set_topup_origin,
)
from .shared import (
    clear_notice,
)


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
