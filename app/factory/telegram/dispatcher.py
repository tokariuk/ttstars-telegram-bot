from __future__ import annotations

import asyncio
import logging
from typing import Any

from aiogram import Dispatcher
from aiogram.fsm.storage.base import DefaultKeyBuilder
from aiogram.fsm.storage.redis import RedisStorage
from aiogram.utils.callback_answer import CallbackAnswerMiddleware
from aiogram_i18n import I18nMiddleware
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.factory.redis import create_redis
from app.factory.services import create_services
from app.factory.session_pool import create_session_pool
from app.factory.telegram.i18n import create_i18n_middleware
from app.models.config import AppConfig, Assets
from app.services.monobank_pay import MonobankPayService
from app.telegram.dialogs import register_dialogs
from app.telegram.handlers import extra, main
from app.telegram.middlewares import MessageHelperMiddleware, UserMiddleware
from app.utils import mjson
from app.utils.routes import normalize_route_path

logger = logging.getLogger(__name__)


async def register_monobank_webhook(
    config: AppConfig,
    monobank_pay_service: MonobankPayService,
    **_: Any,
) -> None:
    """Point the Monobank personal webhook at this deployment on every startup."""

    if not monobank_pay_service.configured:
        return
    base_url = config.server.url.strip().rstrip("/")
    if not base_url:
        logger.warning("Monobank webhook is not registered: SERVER_URL is empty")
        return
    webhook_url = f"{base_url}{normalize_route_path(config.monobank_pay.webhook_path)}"
    try:
        registered = await asyncio.wait_for(
            monobank_pay_service.register_webhook(webhook_url=webhook_url),
            timeout=15,
        )
    except TimeoutError:
        logger.warning("Monobank webhook registration timed out: %s", webhook_url)
        return
    if registered:
        logger.info("Monobank webhook registered: %s", webhook_url)


def create_dispatcher(config: AppConfig) -> Dispatcher:
    """
    :return: Configured ``Dispatcher`` with installed middlewares and included routers
    """
    session_pool: async_sessionmaker[AsyncSession] = create_session_pool(config=config)
    redis: Redis = create_redis(config=config)
    i18n_middleware: I18nMiddleware = create_i18n_middleware(config)

    # noinspection PyArgumentList
    dispatcher: Dispatcher = Dispatcher(
        name="main_dispatcher",
        storage=RedisStorage(
            redis=redis,
            key_builder=DefaultKeyBuilder(with_destiny=True),
            json_loads=mjson.decode,
            json_dumps=mjson.encode,
        ),
        config=config,
        assets=Assets(),  # pyright: ignore[reportCallIssue]
        session_pool=session_pool,
        redis=redis,
        **create_services(
            session_pool=session_pool,
            redis=redis,
            config=config,
        ),
    )

    dispatcher.include_routers(main.router, extra.router)
    dispatcher.startup.register(
        dispatcher.workflow_data["promo_code_service"].migrate_legacy_redis_data
    )
    dispatcher.startup.register(register_monobank_webhook)
    register_dialogs(dispatcher=dispatcher)
    dispatcher.update.outer_middleware(UserMiddleware())
    i18n_middleware.setup(dispatcher=dispatcher)
    dispatcher.update.outer_middleware(MessageHelperMiddleware())
    dispatcher.callback_query.middleware(CallbackAnswerMiddleware())

    return dispatcher
