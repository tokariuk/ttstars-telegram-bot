from __future__ import annotations

import re

from aiogram.types import CallbackQuery
from aiogram_dialog import DialogManager

TOPUP_FROM_PROFILE_KEY = "topup_from_profile"
_DIALOG_ITEM_ID_RE = re.compile(r"(\d+)$")


def _set_topup_origin(dialog_manager: DialogManager, *, from_profile: bool) -> None:
    dialog_manager.dialog_data[TOPUP_FROM_PROFILE_KEY] = from_profile


def _dialog_item_id(dialog_manager: DialogManager, callback: CallbackQuery) -> str:
    raw = getattr(dialog_manager, "item_id", None)
    if raw is None:
        data = (callback.data or "").strip()
        if data:
            raw = data.rsplit(":", maxsplit=1)[-1]
    if raw is None:
        return ""
    value = str(raw).strip()
    if value.isdigit():
        return value
    for part in reversed(value.split(":")):
        normalized = part.strip()
        if normalized.isdigit():
            return normalized
    match = _DIALOG_ITEM_ID_RE.search(value)
    if match is not None:
        return match.group(1)
    return ""
