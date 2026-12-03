from __future__ import annotations

from aiogram.types import CallbackQuery
from aiogram_dialog import DialogManager, ShowMode
from aiogram_dialog.widgets.kbd import Button

from ..states import StorefrontSG
from .shared import (
    clear_notice,
)


async def show_stars_amount(_: CallbackQuery, __: Button, dialog_manager: DialogManager) -> None:
    clear_notice(dialog_manager)
    await dialog_manager.switch_to(StorefrontSG.stars_amount, show_mode=ShowMode.EDIT)


async def show_stars_recipient(
    _: CallbackQuery,
    __: Button,
    dialog_manager: DialogManager,
) -> None:
    clear_notice(dialog_manager)
    await dialog_manager.switch_to(StorefrontSG.stars_recipient, show_mode=ShowMode.EDIT)


async def show_premium_plans(
    _: CallbackQuery,
    __: Button,
    dialog_manager: DialogManager,
) -> None:
    clear_notice(dialog_manager)
    await dialog_manager.switch_to(StorefrontSG.premium_plans, show_mode=ShowMode.EDIT)


async def show_premium_recipient(
    _: CallbackQuery,
    __: Button,
    dialog_manager: DialogManager,
) -> None:
    clear_notice(dialog_manager)
    await dialog_manager.switch_to(StorefrontSG.premium_recipient, show_mode=ShowMode.EDIT)
