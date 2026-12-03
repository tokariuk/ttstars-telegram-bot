from __future__ import annotations

from aiogram.types import CallbackQuery
from aiogram_dialog import DialogManager, ShowMode
from aiogram_dialog.widgets.kbd import Button

from app.services.crud.check import CheckCloseOutcome
from app.telegram.dialogs.common import get_i18n, get_user

from ..states import StorefrontSG
from .navigation_common import (
    _dialog_item_id,
)
from .shared import (
    check_service,
    checks_history_page,
    checks_page,
    clear_checks_create_draft,
    clear_notice,
    selected_check_id,
    set_checks_history_page,
    set_checks_history_selected_check_id,
    set_checks_page,
    set_notice,
    set_selected_check_id,
)


async def show_checks(_: CallbackQuery, __: Button, dialog_manager: DialogManager) -> None:
    clear_notice(dialog_manager)
    clear_checks_create_draft(dialog_manager)
    set_checks_page(dialog_manager, 0)
    set_selected_check_id(dialog_manager, None)
    set_checks_history_selected_check_id(dialog_manager, None)
    await dialog_manager.switch_to(StorefrontSG.checks_list, show_mode=ShowMode.EDIT)


async def show_checks_current(
    _: CallbackQuery,
    __: Button,
    dialog_manager: DialogManager,
) -> None:
    clear_notice(dialog_manager)
    clear_checks_create_draft(dialog_manager)
    set_selected_check_id(dialog_manager, None)
    await dialog_manager.switch_to(StorefrontSG.checks_list, show_mode=ShowMode.EDIT)


async def show_checks_history(
    _: CallbackQuery,
    __: Button,
    dialog_manager: DialogManager,
) -> None:
    clear_notice(dialog_manager)
    set_checks_history_page(dialog_manager, 0)
    set_checks_history_selected_check_id(dialog_manager, None)
    await dialog_manager.switch_to(StorefrontSG.checks_history, show_mode=ShowMode.EDIT)


async def show_checks_history_list(
    _: CallbackQuery,
    __: Button,
    dialog_manager: DialogManager,
) -> None:
    clear_notice(dialog_manager)
    set_checks_history_selected_check_id(dialog_manager, None)
    await dialog_manager.switch_to(StorefrontSG.checks_history, show_mode=ShowMode.EDIT)


async def show_checks_details_current(
    _: CallbackQuery,
    __: Button,
    dialog_manager: DialogManager,
) -> None:
    clear_notice(dialog_manager)
    await dialog_manager.switch_to(StorefrontSG.checks_details, show_mode=ShowMode.EDIT)


async def show_checks_create_stars(
    _: CallbackQuery,
    __: Button,
    dialog_manager: DialogManager,
) -> None:
    clear_notice(dialog_manager)
    clear_checks_create_draft(dialog_manager)
    await dialog_manager.switch_to(StorefrontSG.checks_create_stars, show_mode=ShowMode.EDIT)


async def show_checks_create_recipient(
    _: CallbackQuery,
    __: Button,
    dialog_manager: DialogManager,
) -> None:
    clear_notice(dialog_manager)
    await dialog_manager.switch_to(StorefrontSG.checks_create_recipient, show_mode=ShowMode.EDIT)


async def show_checks_create_password(
    _: CallbackQuery,
    __: Button,
    dialog_manager: DialogManager,
) -> None:
    clear_notice(dialog_manager)
    await dialog_manager.switch_to(StorefrontSG.checks_create_password, show_mode=ShowMode.EDIT)


async def show_checks_create_confirm(
    _: CallbackQuery,
    __: Button,
    dialog_manager: DialogManager,
) -> None:
    clear_notice(dialog_manager)
    await dialog_manager.switch_to(StorefrontSG.checks_create_confirm, show_mode=ShowMode.EDIT)


async def checks_prev_page(
    _: CallbackQuery,
    __: Button,
    dialog_manager: DialogManager,
) -> None:
    set_selected_check_id(dialog_manager, None)
    set_checks_page(dialog_manager, checks_page(dialog_manager) - 1)
    await dialog_manager.switch_to(StorefrontSG.checks_list, show_mode=ShowMode.EDIT)


async def checks_next_page(
    _: CallbackQuery,
    __: Button,
    dialog_manager: DialogManager,
) -> None:
    set_selected_check_id(dialog_manager, None)
    set_checks_page(dialog_manager, checks_page(dialog_manager) + 1)
    await dialog_manager.switch_to(StorefrontSG.checks_list, show_mode=ShowMode.EDIT)


async def show_checks_page_info(
    callback: CallbackQuery,
    _: Button,
    __: DialogManager,
) -> None:
    await callback.answer()


async def open_check(
    callback: CallbackQuery,
    _: Button,
    dialog_manager: DialogManager,
) -> None:
    clear_notice(dialog_manager)
    item_id = _dialog_item_id(dialog_manager, callback)
    if item_id.isdigit():
        set_selected_check_id(dialog_manager, int(item_id))
        await dialog_manager.switch_to(StorefrontSG.checks_details, show_mode=ShowMode.EDIT)
    await callback.answer()


async def checks_history_prev_page(
    _: CallbackQuery,
    __: Button,
    dialog_manager: DialogManager,
) -> None:
    set_checks_history_selected_check_id(dialog_manager, None)
    set_checks_history_page(dialog_manager, checks_history_page(dialog_manager) - 1)
    await dialog_manager.switch_to(StorefrontSG.checks_history, show_mode=ShowMode.EDIT)


async def checks_history_next_page(
    _: CallbackQuery,
    __: Button,
    dialog_manager: DialogManager,
) -> None:
    set_checks_history_selected_check_id(dialog_manager, None)
    set_checks_history_page(dialog_manager, checks_history_page(dialog_manager) + 1)
    await dialog_manager.switch_to(StorefrontSG.checks_history, show_mode=ShowMode.EDIT)


async def show_checks_history_page_info(
    callback: CallbackQuery,
    _: Button,
    __: DialogManager,
) -> None:
    await callback.answer()


async def open_check_history(
    callback: CallbackQuery,
    _: Button,
    dialog_manager: DialogManager,
) -> None:
    clear_notice(dialog_manager)
    item_id = _dialog_item_id(dialog_manager, callback)
    if item_id.isdigit():
        set_checks_history_selected_check_id(dialog_manager, int(item_id))
        await dialog_manager.switch_to(
            StorefrontSG.checks_history_details,
            show_mode=ShowMode.EDIT,
        )
    await callback.answer()


async def show_checks_settings(
    _: CallbackQuery,
    __: Button,
    dialog_manager: DialogManager,
) -> None:
    clear_notice(dialog_manager)
    await dialog_manager.switch_to(StorefrontSG.checks_settings, show_mode=ShowMode.EDIT)


async def show_checks_edit_recipient(
    _: CallbackQuery,
    __: Button,
    dialog_manager: DialogManager,
) -> None:
    clear_notice(dialog_manager)
    await dialog_manager.switch_to(StorefrontSG.checks_edit_recipient, show_mode=ShowMode.EDIT)


async def show_checks_edit_password(
    _: CallbackQuery,
    __: Button,
    dialog_manager: DialogManager,
) -> None:
    clear_notice(dialog_manager)
    await dialog_manager.switch_to(StorefrontSG.checks_edit_password, show_mode=ShowMode.EDIT)


async def clear_selected_check_recipient(
    callback: CallbackQuery,
    _: Button,
    dialog_manager: DialogManager,
) -> None:
    clear_notice(dialog_manager)
    i18n = get_i18n(dialog_manager=dialog_manager)
    user = get_user(dialog_manager=dialog_manager)
    check_id = selected_check_id(dialog_manager)
    if check_id is None:
        set_notice(dialog_manager, str(i18n.messages.check_detail_not_found()))
        await dialog_manager.switch_to(StorefrontSG.checks_list, show_mode=ShowMode.EDIT)
        await callback.answer()
        return

    updated = await check_service(dialog_manager=dialog_manager).update_claim_username(
        creator_id=user.id,
        check_id=check_id,
        claim_username=None,
    )
    if updated is None:
        set_notice(dialog_manager, str(i18n.messages.check_detail_not_found()))
        await dialog_manager.switch_to(StorefrontSG.checks_list, show_mode=ShowMode.EDIT)
    else:
        set_notice(dialog_manager, str(i18n.messages.check_settings_recipient_cleared()))
        await dialog_manager.switch_to(StorefrontSG.checks_settings, show_mode=ShowMode.EDIT)
    await callback.answer()


async def clear_selected_check_password(
    callback: CallbackQuery,
    _: Button,
    dialog_manager: DialogManager,
) -> None:
    clear_notice(dialog_manager)
    i18n = get_i18n(dialog_manager=dialog_manager)
    user = get_user(dialog_manager=dialog_manager)
    check_id = selected_check_id(dialog_manager)
    if check_id is None:
        set_notice(dialog_manager, str(i18n.messages.check_detail_not_found()))
        await dialog_manager.switch_to(StorefrontSG.checks_list, show_mode=ShowMode.EDIT)
        await callback.answer()
        return

    updated = await check_service(dialog_manager=dialog_manager).update_claim_password(
        creator_id=user.id,
        check_id=check_id,
        claim_password=None,
    )
    if updated is None:
        set_notice(dialog_manager, str(i18n.messages.check_detail_not_found()))
        await dialog_manager.switch_to(StorefrontSG.checks_list, show_mode=ShowMode.EDIT)
    else:
        set_notice(dialog_manager, str(i18n.messages.check_settings_password_cleared()))
        await dialog_manager.switch_to(StorefrontSG.checks_settings, show_mode=ShowMode.EDIT)
    await callback.answer()


async def close_selected_check(
    callback: CallbackQuery,
    _: Button,
    dialog_manager: DialogManager,
) -> None:
    clear_notice(dialog_manager)
    i18n = get_i18n(dialog_manager=dialog_manager)
    user = get_user(dialog_manager=dialog_manager)
    check_id = selected_check_id(dialog_manager)
    if check_id is None:
        set_notice(dialog_manager, str(i18n.messages.check_close_not_found()))
        await dialog_manager.switch_to(StorefrontSG.checks_list, show_mode=ShowMode.EDIT)
        await callback.answer()
        return

    result = await check_service(dialog_manager=dialog_manager).close_check(
        creator_id=user.id,
        check_id=check_id,
    )
    if result.outcome == CheckCloseOutcome.CLOSED:
        set_notice(dialog_manager, str(i18n.messages.check_close_done()))
    elif result.outcome == CheckCloseOutcome.ALREADY_REDEEMED:
        set_notice(dialog_manager, str(i18n.messages.check_close_already_redeemed()))
    elif result.outcome == CheckCloseOutcome.ALREADY_CLOSED:
        set_notice(dialog_manager, str(i18n.messages.check_close_already_closed()))
    elif result.outcome == CheckCloseOutcome.PROCESSING:
        set_notice(dialog_manager, str(i18n.messages.check_close_processing()))
    else:
        set_notice(dialog_manager, str(i18n.messages.check_close_not_found()))

    set_selected_check_id(dialog_manager, None)
    await dialog_manager.switch_to(StorefrontSG.checks_list, show_mode=ShowMode.EDIT)
    await callback.answer()
