from __future__ import annotations

import asyncio
import signal
from functools import partial
from typing import TYPE_CHECKING, Any

import uvicorn
from aiogram import Bot, Dispatcher
from fastapi import FastAPI
from uvicorn import server

from app.endpoints.telegram import TelegramRequestHandler
from app.factory.telegram import setup_fastapi
from app.runners.lifespan import emit_aiogram_shutdown
from app.runners.polling import polling_lifespan, polling_startup
from app.runners.webhook import webhook_shutdown, webhook_startup

if TYPE_CHECKING:
    from app.models.config import AppConfig


# noinspection PyProtectedMember
def handle_sigterm(*_: Any, app: FastAPI) -> None:
    if app.state.is_polling:
        app.state.dispatcher._signal_stop_polling(sig=signal.SIGTERM)
        app.state.shutdown_completed = True
    else:
        asyncio.create_task(emit_aiogram_shutdown(app=app))


def run_app(app: FastAPI, config: AppConfig) -> None:
    server.HANDLED_SIGNALS = (signal.SIGINT,)  # type: ignore
    signal.signal(signal.SIGTERM, partial(handle_sigterm, app=app))
    return uvicorn.run(
        app=app,
        host=config.server.host,
        port=config.server.port,
        access_log=False,
    )


def run_polling(dispatcher: Dispatcher, bot: Bot, config: AppConfig) -> None:
    dispatcher.workflow_data.update(is_polling=True)
    app: FastAPI = FastAPI(lifespan=polling_lifespan, **fastapi_kwargs(config))
    setup_fastapi(app=app, bot=bot, dispatcher=dispatcher)
    dispatcher.startup.register(polling_startup)
    return run_app(app=app, config=config)


def require_webhook_secret(secret_token: str | None) -> str:
    """Return the configured webhook secret or fail fast.

    Webhook mode is unauthenticated without a secret, so an empty value must stop
    the process instead of silently accepting every update.
    """

    value = (secret_token or "").strip()
    if not value:
        raise RuntimeError(
            "TELEGRAM_WEBHOOK_SECRET must be set when the Telegram webhook mode is enabled."
        )
    return value


def fastapi_kwargs(config: AppConfig) -> dict[str, Any]:
    """Hide interactive docs and the OpenAPI schema unless explicitly enabled."""

    if config.server.docs_enabled:
        return {}
    return {"docs_url": None, "redoc_url": None, "openapi_url": None}


def run_webhook(dispatcher: Dispatcher, bot: Bot, config: AppConfig) -> None:
    dispatcher.workflow_data.update(is_polling=False)
    app: FastAPI = FastAPI(**fastapi_kwargs(config))
    setup_fastapi(app=app, bot=bot, dispatcher=dispatcher)
    handler: TelegramRequestHandler = TelegramRequestHandler(
        dispatcher=dispatcher,
        bot=bot,
        path=config.telegram.webhook_path,
        secret_token=require_webhook_secret(config.telegram.webhook_secret.get_secret_value()),
    )
    app.state.tg_webhook_handler = handler
    app.include_router(handler.router)
    dispatcher.startup.register(webhook_startup)
    dispatcher.shutdown.register(webhook_shutdown)
    dispatcher.workflow_data.update(app=app)
    return run_app(app=app, config=config)
