from aiogram import Dispatcher
from aiogram_dialog import setup_dialogs as setup_dialog_manager

from app.telegram.dialogs.flows.admin.dialog import dialog as admin_dialog
from app.telegram.dialogs.flows.admin.router import router as admin_router
from app.telegram.dialogs.flows.storefront.dialog import dialog as storefront_dialog
from app.telegram.dialogs.flows.storefront.router import router as storefront_router
from app.telegram.filters import ADMIN_FILTER


def register_dialogs(dispatcher: Dispatcher) -> None:
    # Defense in depth: admin dialog windows must not run for non-admins even if
    # a dialog context is ever created outside the admin router.
    admin_dialog.message.filter(ADMIN_FILTER)
    admin_dialog.callback_query.filter(ADMIN_FILTER)
    dispatcher.include_routers(
        admin_router,
        storefront_router,
        admin_dialog,
        storefront_dialog,
    )
    setup_dialog_manager(dispatcher)
