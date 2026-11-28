from __future__ import annotations

import asyncio
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta
from decimal import ROUND_DOWN, Decimal
from enum import StrEnum
from typing import Any, Awaitable, Optional, cast
from uuid import uuid4

from aiohttp import ClientError
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.enums.stars_order import (
    StarsOrderProductType,
    StarsOrderStatus,
    StarsPaymentProvider,
)
from app.models.config import AppConfig
from app.models.dto.balance_topup import BalanceTopupDto
from app.models.dto.stars_order import StarsOrderDto
from app.models.sql.balance_topup import BalanceTopup
from app.models.sql.stars_order import StarsOrder
from app.services.crud.base import CrudService
from app.services.crud.stars_order_support import (
    apply_referral_rewards as apply_referral_rewards_support,
)
from app.services.crud.stars_order_support import (
    build_heleket_order_id as build_heleket_order_id_support,
)
from app.services.crud.stars_order_support import (
    build_min_payment_amount_cents as build_min_payment_amount_cents_support,
)
from app.services.crud.stars_order_support import (
    build_payment_fee_percents as build_payment_fee_percents_support,
)
from app.services.crud.stars_order_support import (
    build_payout_fee_percents as build_payout_fee_percents_support,
)
from app.services.crud.stars_order_support import (
    build_payout_fixed_cents as build_payout_fixed_cents_support,
)
from app.services.crud.stars_order_support import (
    build_platega_payload as build_platega_payload_support,
)
from app.services.crud.stars_order_support import (
    create_and_attach_invoice as create_and_attach_invoice_support,
)
from app.services.crud.stars_order_support import (
    create_and_attach_topup_invoice as create_and_attach_topup_invoice_support,
)
from app.services.crud.stars_order_support import (
    create_balance_product_order as create_balance_product_order_support,
)
from app.services.crud.stars_order_support import (
    create_premium_order as create_premium_order_support,
)
from app.services.crud.stars_order_support import (
    create_stars_order as create_stars_order_support,
)
from app.services.crud.stars_order_support import (
    decode_topup_order_id as decode_topup_order_id_support,
)
from app.services.crud.stars_order_support import (
    encode_topup_order_id as encode_topup_order_id_support,
)
from app.services.crud.stars_order_support import (
    find_topup_for_webhook as find_topup_for_webhook_support,
)
from app.services.crud.stars_order_support import (
    force_fulfill_order as force_fulfill_order_support,
)
from app.services.crud.stars_order_support import (
    fulfill_paid_order as fulfill_paid_order_support,
)
from app.services.crud.stars_order_support import (
    fulfill_paid_topup as fulfill_paid_topup_support,
)
from app.services.crud.stars_order_support import (
    heleket_callback_url as heleket_callback_url_support,
)
from app.services.crud.stars_order_support import (
    is_order_paid as is_order_paid_support,
)
from app.services.crud.stars_order_support import (
    is_provider_configured as is_provider_configured_support,
)
from app.services.crud.stars_order_support import (
    is_topup_virtual_order_id as is_topup_virtual_order_id_support,
)
from app.services.crud.stars_order_support import (
    is_unpaid_terminal_provider_status as is_unpaid_terminal_provider_status_support,
)
from app.services.crud.stars_order_support import (
    lzt_callback_url as lzt_callback_url_support,
)
from app.services.crud.stars_order_support import (
    mark_failed_and_refund as mark_failed_and_refund_support,
)
from app.services.crud.stars_order_support import (
    poll_pending_orders as poll_pending_orders_support,
)
from app.services.crud.stars_order_support import (
    prepare_balance_order_payload as prepare_balance_order_payload_support,
)
from app.services.crud.stars_order_support import (
    prepare_external_order_payload as prepare_external_order_payload_support,
)
from app.services.crud.stars_order_support import (
    process_crypto_webhook_invoice as process_crypto_webhook_invoice_support,
)
from app.services.crud.stars_order_support import (
    process_heleket_webhook_invoice as process_heleket_webhook_invoice_support,
)
from app.services.crud.stars_order_support import (
    process_lzt_webhook_invoice as process_lzt_webhook_invoice_support,
)
from app.services.crud.stars_order_support import (
    process_platega_webhook_payment as process_platega_webhook_payment_support,
)
from app.services.crud.stars_order_support import (
    process_topup_webhook as process_topup_webhook_support,
)
from app.services.crud.stars_order_support import (
    process_xrocket_webhook_invoice as process_xrocket_webhook_invoice_support,
)
from app.services.crud.stars_order_support import (
    provider_currency as provider_currency_support,
)
from app.services.crud.stars_order_support import (
    verify_order as verify_order_support,
)
from app.services.crud.stars_order_support import (
    verify_topup as verify_topup_support,
)
from app.services.crud.stars_order_support import (
    xrocket_callback_url as xrocket_callback_url_support,
)
from app.services.crud.stars_order_support.constants import (
    EXTERNAL_PAYMENT_PROVIDERS,
    FULFILL_LOCK_KEY_PREFIX,
    FULFILL_LOCK_TTL_SECONDS,
    RETRYABLE_DELIVERY_ERROR_MARKERS,
)
from app.services.crud.stars_order_support.pricing import (
    CheckoutPricing as _CheckoutPricing,
)
from app.services.crud.stars_order_support.pricing import (
    build_checkout_pricing,
    calculate_net_after_fees,
    checkout_fixed_component_cents,
    display_fee_percent,
    format_amount,
    format_percent,
    parse_money_cents,
    parse_percent,
)
from app.services.crud.stars_order_support.queries import (
    get_open_order as get_open_order_support,
)
from app.services.crud.stars_order_support.queries import (
    get_order as get_order_support,
)
from app.services.crud.stars_order_support.queries import (
    get_order_by_provider_payload as get_order_by_provider_payload_support,
)
from app.services.crud.stars_order_support.queries import (
    get_user_order as get_user_order_support,
)
from app.services.crud.stars_order_support.queries import (
    list_admin_orders_page as list_admin_orders_page_support,
)
from app.services.crud.stars_order_support.queries import (
    list_recent_orders as list_recent_orders_support,
)
from app.services.crud.stars_order_support.queries import (
    list_recent_orders_page as list_recent_orders_page_support,
)
from app.services.crud.stars_order_support.queries import (
    set_checkout_message_id as set_checkout_message_id_support,
)
from app.services.crud.stars_order_support.queries import (
    topup_to_order_dto as topup_to_order_dto_support,
)
from app.services.crud.stars_order_support.stats import AdminOrdersStats, UserProfileStats
from app.services.crud.stars_order_support.stats import (
    admin_stats as admin_stats_support,
)
from app.services.crud.stars_order_support.stats import (
    profile_stats as profile_stats_support,
)
from app.services.crypto_pay import CryptoPayService
from app.services.fragment_stars import FragmentStarsService
from app.services.heleket_pay import HeleketPayService
from app.services.lzt_pay import LZTPayService
from app.services.platega_pay import PlategaPayService
from app.services.postgres import SQLSessionContext
from app.services.ton_pay import TonPayService
from app.services.xrocket_pay import XRocketPayService
from app.stars import get_premium_pack, price_usd_for_cents
from app.utils.key_builder import build_key
from app.utils.time import datetime_now

CheckoutPricing = _CheckoutPricing


class StarsOrderError(RuntimeError):
    pass


class ProviderUnavailableError(StarsOrderError):
    pass


class ValidationError(StarsOrderError):
    pass


class PaymentMinAmountError(ValidationError):
    def __init__(
        self,
        *,
        provider: StarsPaymentProvider,
        currency: str,
        min_amount_text: str,
    ) -> None:
        self.provider = provider
        self.currency = currency
        self.min_amount_text = min_amount_text
        super().__init__(
            f"Minimum payment amount for {provider.value}: {min_amount_text} {currency}."
        )


class InsufficientBalanceError(StarsOrderError):
    pass


class BalanceOrderInProgressError(StarsOrderError):
    pass


class PaymentCheckOutcome(StrEnum):
    NO_PENDING = "no_pending"
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELED = "canceled"


@dataclass(frozen=True, slots=True)
class PaymentCheckResult:
    outcome: PaymentCheckOutcome
    order: Optional[StarsOrderDto] = None
    provider_status: Optional[str] = None


logger: logging.Logger = logging.getLogger(name=__name__)


class StarsOrderService(CrudService):
    def __init__(
        self,
        *,
        session_pool: async_sessionmaker[AsyncSession],
        redis: Redis,
        config: AppConfig,
        crypto_pay_service: CryptoPayService,
        heleket_pay_service: HeleketPayService,
        lzt_pay_service: LZTPayService,
        platega_pay_service: PlategaPayService,
        ton_pay_service: TonPayService,
        xrocket_pay_service: XRocketPayService,
        fragment_stars_service: FragmentStarsService,
    ) -> None:
        super().__init__(session_pool=session_pool, redis=redis, config=config)
        self.crypto_pay_service = crypto_pay_service
        self.heleket_pay_service = heleket_pay_service
        self.lzt_pay_service = lzt_pay_service
        self.platega_pay_service = platega_pay_service
        self.ton_pay_service = ton_pay_service
        self.xrocket_pay_service = xrocket_pay_service
        self.fragment_stars_service = fragment_stars_service
        self.payment_fee_percents = build_payment_fee_percents_support(
            config=config,
            parse_percent=self._parse_percent,
        )
        self.payout_fee_percents = build_payout_fee_percents_support(
            config=config,
            parse_percent=self._parse_percent,
        )
        self.payout_fixed_cents = build_payout_fixed_cents_support(
            config=config,
            parse_money_cents=self._parse_money_cents,
        )
        self.min_payment_amount_cents = build_min_payment_amount_cents_support(
            config=config,
            parse_money_cents=self._parse_money_cents,
        )
        self.poll_concurrency = max(1, int(config.payments.poll_concurrency))
        self.poll_unpaid_max_age = timedelta(
            hours=max(1, int(config.payments.poll_unpaid_max_age_hours))
        )
        self.referral_level_percents: tuple[Decimal, Decimal, Decimal] = (
            self._parse_percent(config.payments.referral_level1_percent, default="2"),
            self._parse_percent(config.payments.referral_level2_percent, default="1"),
            self._parse_percent(config.payments.referral_level3_percent, default="0.5"),
        )

    @staticmethod
    def _encode_topup_order_id(*, topup_id: int) -> int:
        return encode_topup_order_id_support(topup_id=topup_id)

    @staticmethod
    def _decode_topup_order_id(*, order_id: int) -> int | None:
        return decode_topup_order_id_support(order_id=order_id)

    @staticmethod
    def _is_topup_virtual_order_id(*, order_id: int) -> bool:
        return is_topup_virtual_order_id_support(order_id=order_id)

    @staticmethod
    def _is_unpaid_terminal_provider_status(provider_status: str) -> bool:
        return is_unpaid_terminal_provider_status_support(provider_status)

    def _topup_to_order_dto(self, *, topup: BalanceTopupDto) -> StarsOrderDto:
        return topup_to_order_dto_support(service=self, topup=topup)

    async def get(self, order_id: int) -> Optional[StarsOrderDto]:
        return await get_order_support(service=self, order_id=order_id)

    async def get_by_provider_payload(
        self,
        *,
        provider: StarsPaymentProvider,
        payment_payload: str,
    ) -> Optional[StarsOrderDto]:
        return await get_order_by_provider_payload_support(
            service=self,
            provider=provider,
            payment_payload=payment_payload,
        )

    async def list_recent(self, *, user_id: int, limit: int = 5) -> list[StarsOrderDto]:
        return await list_recent_orders_support(service=self, user_id=user_id, limit=limit)

    async def list_recent_page(
        self,
        *,
        user_id: int,
        page: int,
        page_size: int,
    ) -> tuple[list[StarsOrderDto], bool, int]:
        return await list_recent_orders_page_support(
            service=self,
            user_id=user_id,
            page=page,
            page_size=page_size,
        )

    async def list_admin_page(
        self,
        *,
        page: int,
        page_size: int,
        user_id: int | None = None,
        status: StarsOrderStatus | None = None,
        provider: StarsPaymentProvider | None = None,
        allowed_providers: Sequence[StarsPaymentProvider] | None = None,
        product_type: StarsOrderProductType | None = None,
        search: str | None = None,
    ) -> tuple[list[StarsOrderDto], bool, int]:
        return await list_admin_orders_page_support(
            service=self,
            page=page,
            page_size=page_size,
            user_id=user_id,
            status=status,
            provider=provider,
            allowed_providers=allowed_providers,
            product_type=product_type,
            search=search,
        )

    async def get_user_order(self, *, user_id: int, order_id: int) -> Optional[StarsOrderDto]:
        return await get_user_order_support(
            service=self,
            user_id=user_id,
            order_id=order_id,
        )

    async def profile_stats(self, *, user_id: int) -> UserProfileStats:
        return await profile_stats_support(service=self, user_id=user_id)

    async def admin_stats(self) -> AdminOrdersStats:
        return await admin_stats_support(service=self)

    async def get_open_order(self, *, user_id: int) -> Optional[StarsOrderDto]:
        return await get_open_order_support(service=self, user_id=user_id)

    async def set_checkout_message_id(self, *, order_id: int, message_id: int) -> None:
        await set_checkout_message_id_support(
            service=self,
            order_id=order_id,
            message_id=message_id,
        )

    def _is_provider_configured(self, *, provider: StarsPaymentProvider) -> bool:
        return is_provider_configured_support(service=self, provider=provider)

    def _ensure_provider_configured(self, *, provider: StarsPaymentProvider) -> None:
        if not self._is_provider_configured(provider=provider):
            raise ProviderUnavailableError(f"{provider.value} payment is not configured.")

    async def create_stars_order(
        self,
        *,
        provider: StarsPaymentProvider,
        user_id: int,
        recipient_username: str,
        stars_count: int,
    ) -> StarsOrderDto:
        if provider == StarsPaymentProvider.BALANCE:
            return await create_stars_order_support(
                service=self,
                provider=provider,
                user_id=user_id,
                recipient_username=recipient_username,
                stars_count=stars_count,
                provider_unavailable_error_cls=ProviderUnavailableError,
                validation_error_cls=ValidationError,
                insufficient_balance_error_cls=InsufficientBalanceError,
                balance_in_progress_error_cls=BalanceOrderInProgressError,
                stars_order_error_cls=StarsOrderError,
            )
        if provider not in EXTERNAL_PAYMENT_PROVIDERS:
            raise ProviderUnavailableError(f"{provider.value} payment is not supported.")
        self._ensure_provider_configured(provider=provider)
        prepared = await self._prepare_external_order_payload(
            user_id=user_id,
            recipient_username=recipient_username,
            stars_count=stars_count,
            product_type=StarsOrderProductType.STARS,
            premium_months=None,
            forced_amount_cents=None,
            recipient_user_id=None,
            validation_error_cls=ValidationError,
        )
        return await self._create_external_topup(
            user_id=user_id,
            provider=provider,
            amount_cents=prepared.amount_cents,
            description=prepared.description,
            auto_product_type=StarsOrderProductType.STARS,
            auto_recipient_username=prepared.recipient_username,
            auto_stars_count=prepared.stars_count,
        )

    async def create_premium_order(
        self,
        *,
        provider: StarsPaymentProvider,
        user_id: int,
        recipient_username: str,
        months: int,
    ) -> StarsOrderDto:
        if provider == StarsPaymentProvider.BALANCE:
            return await create_premium_order_support(
                service=self,
                provider=provider,
                user_id=user_id,
                recipient_username=recipient_username,
                months=months,
                provider_unavailable_error_cls=ProviderUnavailableError,
                validation_error_cls=ValidationError,
                insufficient_balance_error_cls=InsufficientBalanceError,
                balance_in_progress_error_cls=BalanceOrderInProgressError,
                stars_order_error_cls=StarsOrderError,
            )
        if provider not in EXTERNAL_PAYMENT_PROVIDERS:
            raise ProviderUnavailableError(f"{provider.value} payment is not supported.")
        self._ensure_provider_configured(provider=provider)
        premium_pack = get_premium_pack(months=months)
        prepared = await self._prepare_external_order_payload(
            user_id=user_id,
            recipient_username=recipient_username,
            stars_count=0,
            product_type=StarsOrderProductType.PREMIUM,
            premium_months=premium_pack.months,
            forced_amount_cents=premium_pack.price_cents,
            recipient_user_id=None,
            validation_error_cls=ValidationError,
        )
        return await self._create_external_topup(
            user_id=user_id,
            provider=provider,
            amount_cents=prepared.amount_cents,
            description=prepared.description,
            auto_product_type=StarsOrderProductType.PREMIUM,
            auto_recipient_username=prepared.recipient_username,
            auto_stars_count=prepared.stars_count,
            auto_premium_months=prepared.premium_months,
        )

    async def create_topup_order(
        self,
        *,
        provider: StarsPaymentProvider,
        user_id: int,
        amount_cents: int,
    ) -> StarsOrderDto:
        if provider == StarsPaymentProvider.BALANCE:
            raise ProviderUnavailableError("Balance provider is not supported for top-up orders.")
        if provider not in EXTERNAL_PAYMENT_PROVIDERS:
            raise ProviderUnavailableError(f"{provider.value} payment is not supported.")
        self._ensure_provider_configured(provider=provider)
        prepared = await self._prepare_external_order_payload(
            user_id=user_id,
            recipient_username="balance",
            stars_count=0,
            product_type=StarsOrderProductType.TOPUP,
            premium_months=None,
            forced_amount_cents=amount_cents,
            recipient_user_id=None,
            validation_error_cls=ValidationError,
        )
        return await self._create_external_topup(
            user_id=user_id,
            provider=provider,
            amount_cents=prepared.amount_cents,
            description=prepared.description,
        )

    async def _create_balance_product_order(
        self,
        *,
        user_id: int,
        recipient_username: str,
        stars_count: int,
        amount_cents: int,
        product_type: StarsOrderProductType,
        premium_months: int | None = None,
        recipient_user_id: int | None = None,
    ) -> StarsOrderDto:
        return await create_balance_product_order_support(
            service=self,
            user_id=user_id,
            recipient_username=recipient_username,
            stars_count=stars_count,
            amount_cents=amount_cents,
            product_type=product_type,
            premium_months=premium_months,
            recipient_user_id=recipient_user_id,
            validation_error_cls=ValidationError,
            insufficient_balance_error_cls=InsufficientBalanceError,
            balance_in_progress_error_cls=BalanceOrderInProgressError,
        )

    async def _create_topup_record(
        self,
        *,
        user_id: int,
        amount_cents: int,
        payment_provider: StarsPaymentProvider,
        payment_currency: str,
        status: StarsOrderStatus,
        auto_product_type: StarsOrderProductType | None = None,
        auto_recipient_username: str | None = None,
        auto_stars_count: int = 0,
        auto_premium_months: int | None = None,
        auto_recipient_user_id: int | None = None,
    ) -> BalanceTopupDto:
        if auto_product_type == StarsOrderProductType.GIFT:
            raise ValidationError("Unsupported order product type.")
        topup = BalanceTopup(
            user_id=user_id,
            amount_cents=amount_cents,
            payment_provider=payment_provider.value,
            payment_currency=payment_currency,
            status=status.value,
            auto_product_type=auto_product_type.value if auto_product_type is not None else None,
            auto_recipient_username=auto_recipient_username,
            auto_stars_count=auto_stars_count,
            auto_premium_months=auto_premium_months,
            auto_recipient_user_id=auto_recipient_user_id,
        )
        async with SQLSessionContext(session_pool=self.session_pool) as (_repository, uow):
            await uow.commit(topup)
        return topup.dto()

    async def _update_topup(self, *, topup_id: int, **data: Any) -> BalanceTopupDto | None:
        serialized = {
            key: value.value if isinstance(value, StrEnum) else value
            for key, value in data.items()
        }
        async with SQLSessionContext(session_pool=self.session_pool) as (repository, _uow):
            updated = await repository.balance_topups.update(topup_id=topup_id, **serialized)
            if updated is None:
                return None
            return updated.dto()

    async def _transition_topup_status(
        self,
        *,
        topup_id: int,
        from_statuses: list[StarsOrderStatus],
        to_status: StarsOrderStatus,
        **data: Any,
    ) -> BalanceTopupDto | None:
        serialized = {
            key: value.value if isinstance(value, StrEnum) else value
            for key, value in data.items()
        }
        async with SQLSessionContext(session_pool=self.session_pool) as (repository, _uow):
            updated = await repository.balance_topups.update_if_status(
                topup_id=topup_id,
                current_statuses=from_statuses,
                status=to_status.value,
                **serialized,
            )
            if updated is None:
                return None
            return updated.dto()

    async def _create_and_attach_topup_invoice(
        self,
        *,
        topup: BalanceTopupDto,
        provider: StarsPaymentProvider,
        user_id: int,
        checkout_pricing: CheckoutPricing,
        checkout_amount_usd: str,
        description: str,
    ) -> BalanceTopupDto | None:
        return await create_and_attach_topup_invoice_support(
            service=self,
            topup=topup,
            provider=provider,
            user_id=user_id,
            checkout_pricing=checkout_pricing,
            checkout_amount_usd=checkout_amount_usd,
            description=description,
            validation_error_cls=ValidationError,
        )

    async def _create_external_topup(
        self,
        *,
        user_id: int,
        provider: StarsPaymentProvider,
        amount_cents: int,
        description: str,
        auto_product_type: StarsOrderProductType | None = None,
        auto_recipient_username: str | None = None,
        auto_stars_count: int = 0,
        auto_premium_months: int | None = None,
        auto_recipient_user_id: int | None = None,
    ) -> StarsOrderDto:
        self._validate_provider_min_payment_amount(
            provider=provider,
            amount_cents=amount_cents,
        )
        checkout_pricing = self._build_checkout_pricing(
            provider=provider,
            net_amount_cents=amount_cents,
        )
        checkout_amount_usd = price_usd_for_cents(checkout_pricing.invoice_amount_cents)

        created = await self._create_topup_record(
            user_id=user_id,
            amount_cents=amount_cents,
            payment_provider=provider,
            payment_currency=self._provider_currency(provider=provider),
            status=StarsOrderStatus.CREATING_PAYMENT,
            auto_product_type=auto_product_type,
            auto_recipient_username=auto_recipient_username,
            auto_stars_count=auto_stars_count,
            auto_premium_months=auto_premium_months,
            auto_recipient_user_id=auto_recipient_user_id,
        )

        try:
            updated = await self._create_and_attach_topup_invoice(
                topup=created,
                provider=provider,
                user_id=user_id,
                checkout_pricing=checkout_pricing,
                checkout_amount_usd=checkout_amount_usd,
                description=description,
            )
        except Exception as error:
            error_text = str(error).strip() or error.__class__.__name__
            await self._update_topup(
                topup_id=created.id,
                status=StarsOrderStatus.FAILED,
                failed_at=datetime_now(),
                error_message=error_text,
            )
            if isinstance(error, ValidationError):
                raise
            if isinstance(error, (asyncio.TimeoutError, TimeoutError, ClientError)):
                raise ProviderUnavailableError("Payment provider is unavailable.") from error
            raise StarsOrderError("Failed to create payment invoice.") from error

        if updated is None:
            raise StarsOrderError("Failed to persist top-up invoice.")
        return self._topup_to_order_dto(topup=updated)

    async def _prepare_balance_order_payload(
        self,
        *,
        recipient_username: str,
        product_type: StarsOrderProductType,
        recipient_user_id: int | None,
        validation_error_cls: type[Exception],
    ) -> Any:
        return await prepare_balance_order_payload_support(
            service=self,
            recipient_username=recipient_username,
            product_type=product_type,
            recipient_user_id=recipient_user_id,
            validation_error_cls=validation_error_cls,
        )

    async def _prepare_external_order_payload(
        self,
        *,
        user_id: int,
        recipient_username: str,
        stars_count: int,
        product_type: StarsOrderProductType,
        premium_months: int | None,
        forced_amount_cents: int | None,
        recipient_user_id: int | None,
        validation_error_cls: type[Exception],
    ) -> Any:
        return await prepare_external_order_payload_support(
            service=self,
            user_id=user_id,
            recipient_username=recipient_username,
            stars_count=stars_count,
            product_type=product_type,
            premium_months=premium_months,
            forced_amount_cents=forced_amount_cents,
            recipient_user_id=recipient_user_id,
            validation_error_cls=validation_error_cls,
        )

    async def _create_and_attach_invoice(
        self,
        *,
        order: StarsOrderDto,
        provider: StarsPaymentProvider,
        user_id: int,
        checkout_pricing: CheckoutPricing,
        checkout_amount_usd: str,
        description: str,
    ) -> StarsOrderDto | None:
        return await create_and_attach_invoice_support(
            service=self,
            order=order,
            provider=provider,
            user_id=user_id,
            checkout_pricing=checkout_pricing,
            checkout_amount_usd=checkout_amount_usd,
            description=description,
            validation_error_cls=ValidationError,
        )

    async def _get_topup(self, *, topup_id: int) -> BalanceTopupDto | None:
        async with SQLSessionContext(session_pool=self.session_pool) as (repository, _uow):
            topup = await repository.balance_topups.get(topup_id=topup_id)
            if topup is None:
                return None
            return topup.dto()

    async def _is_topup_paid(self, *, topup: BalanceTopupDto) -> tuple[bool, str]:
        topup_order = self._topup_to_order_dto(topup=topup)
        return await self._is_order_paid(order=topup_order)

    async def _fulfill_paid_topup(self, *, topup_id: int) -> StarsOrderDto:
        return await fulfill_paid_topup_support(
            service=self,
            topup_id=topup_id,
            error_cls=StarsOrderError,
        )

    async def _verify_topup(self, *, order_id: int) -> PaymentCheckResult:
        return await verify_topup_support(
            service=self,
            order_id=order_id,
            outcome_enum=PaymentCheckOutcome,
            result_cls=PaymentCheckResult,
        )

    async def cancel_open_order(self, *, user_id: int) -> Optional[StarsOrderDto]:
        open_order = await self.get_open_order(user_id=user_id)
        if open_order is None:
            return None
        if open_order.status not in {
            StarsOrderStatus.CREATING_PAYMENT,
            StarsOrderStatus.PENDING_PAYMENT,
        }:
            return open_order
        topup_id = self._decode_topup_order_id(order_id=open_order.id)
        if topup_id is not None:
            canceled_topup = await self._transition_topup_status(
                topup_id=topup_id,
                from_statuses=[
                    StarsOrderStatus.CREATING_PAYMENT,
                    StarsOrderStatus.PENDING_PAYMENT,
                ],
                to_status=StarsOrderStatus.CANCELED,
                canceled_at=datetime_now(),
            )
            if canceled_topup is not None:
                return self._topup_to_order_dto(topup=canceled_topup)
            latest_topup = await self._get_topup(topup_id=topup_id)
            if latest_topup is None:
                return None
            return self._topup_to_order_dto(topup=latest_topup)
        return await self._update_order(
            order_id=open_order.id,
            status=StarsOrderStatus.CANCELED,
            canceled_at=datetime_now(),
        )

    async def cancel_order(self, *, user_id: int, order_id: int) -> Optional[StarsOrderDto]:
        topup_id = self._decode_topup_order_id(order_id=order_id)
        if topup_id is not None:
            topup = await self._get_topup(topup_id=topup_id)
            if topup is None or topup.user_id != user_id:
                return None
            if topup.status not in {
                StarsOrderStatus.CREATING_PAYMENT,
                StarsOrderStatus.PENDING_PAYMENT,
            }:
                return self._topup_to_order_dto(topup=topup)
            canceled = await self._transition_topup_status(
                topup_id=topup.id,
                from_statuses=[
                    StarsOrderStatus.CREATING_PAYMENT,
                    StarsOrderStatus.PENDING_PAYMENT,
                ],
                to_status=StarsOrderStatus.CANCELED,
                canceled_at=datetime_now(),
            )
            if canceled is not None:
                return self._topup_to_order_dto(topup=canceled)
            latest = await self._get_topup(topup_id=topup.id)
            if latest is None or latest.user_id != user_id:
                return None
            return self._topup_to_order_dto(topup=latest)

        order = await self.get(order_id=order_id)
        if order is None or order.user_id != user_id:
            return None
        if order.status not in {
            StarsOrderStatus.CREATING_PAYMENT,
            StarsOrderStatus.PENDING_PAYMENT,
        }:
            return order

        canceled_order = await self._transition_order_status(
            order_id=order.id,
            from_statuses=[
                StarsOrderStatus.CREATING_PAYMENT,
                StarsOrderStatus.PENDING_PAYMENT,
            ],
            to_status=StarsOrderStatus.CANCELED,
            canceled_at=datetime_now(),
        )
        if canceled_order is not None:
            return canceled_order

        latest_order = await self.get(order_id=order.id)
        if latest_order is None or latest_order.user_id != user_id:
            return None
        return latest_order

    async def verify_open_order(self, *, user_id: int) -> PaymentCheckResult:
        open_order = await self.get_open_order(user_id=user_id)
        if open_order is None:
            return PaymentCheckResult(outcome=PaymentCheckOutcome.NO_PENDING)
        return await self.verify_order(order_id=open_order.id)

    async def retry_fulfill_order(self, *, order_id: int) -> PaymentCheckResult:
        return await self.verify_order(order_id=order_id)

    async def force_fulfill_order(self, *, order_id: int) -> PaymentCheckResult:
        if self._is_topup_virtual_order_id(order_id=order_id):
            return await self._verify_topup(order_id=order_id)
        return await force_fulfill_order_support(
            service=self,
            order_id=order_id,
            outcome_enum=PaymentCheckOutcome,
            result_cls=PaymentCheckResult,
        )

    async def verify_order(self, *, order_id: int) -> PaymentCheckResult:
        if self._is_topup_virtual_order_id(order_id=order_id):
            return await self._verify_topup(order_id=order_id)
        return await verify_order_support(
            service=self,
            order_id=order_id,
            outcome_enum=PaymentCheckOutcome,
            result_cls=PaymentCheckResult,
        )

    async def _find_topup_for_webhook(
        self,
        *,
        providers: Sequence[StarsPaymentProvider],
        provider_invoice_id: int | None = None,
        payment_payload: str | None = None,
        provider_reference: str | None = None,
    ) -> BalanceTopupDto | None:
        return await find_topup_for_webhook_support(
            service=self,
            providers=providers,
            provider_invoice_id=provider_invoice_id,
            payment_payload=payment_payload,
            provider_reference=provider_reference,
        )

    async def _process_topup_webhook(
        self,
        *,
        topup: BalanceTopupDto,
        provider_status: str | None = None,
        provider_invoice_id: int | None = None,
        payment_payload: str | None = None,
        provider_reference: str | None = None,
    ) -> StarsOrderDto:
        return await process_topup_webhook_support(
            service=self,
            topup=topup,
            provider_status=provider_status,
            provider_invoice_id=provider_invoice_id,
            payment_payload=payment_payload,
            provider_reference=provider_reference,
            error_cls=StarsOrderError,
        )

    async def process_ton_invoice_webhook_payment(
        self,
        *,
        invoice_id: str | None = None,
        webhook_status: str | None = None,
    ) -> Optional[StarsOrderDto]:
        normalized_invoice_id = (invoice_id or "").strip()
        if not normalized_invoice_id:
            return None

        normalized_status = (webhook_status or "").strip().lower() or None
        self.ton_pay_service.clear_invoice_status_cache(invoice_id=normalized_invoice_id)

        async with SQLSessionContext(session_pool=self.session_pool) as (repository, _uow):
            order_raw = await repository.stars_orders.get_by_provider_reference(
                provider=StarsPaymentProvider.TON_PAY,
                provider_reference=normalized_invoice_id,
            )
        if order_raw is not None:
            order = order_raw.dto()
            if normalized_status is not None and order.provider_status != normalized_status:
                order = (
                    await self._update_order(
                        order_id=order.id,
                        provider_status=normalized_status,
                    )
                    or order
                )
            if normalized_status != "paid" or order.status in {
                StarsOrderStatus.COMPLETED,
                StarsOrderStatus.FAILED,
                StarsOrderStatus.CANCELED,
            }:
                return order
            result = await self.verify_order(order_id=order.id)
            if result.order is not None:
                return result.order
            return await self.get(order_id=order.id)

        topup = await self._find_topup_for_webhook(
            providers=[StarsPaymentProvider.TON_PAY],
            provider_reference=normalized_invoice_id,
        )
        if topup is None:
            return None
        if normalized_status != "paid" and normalized_status is not None:
            updated = await self._update_topup(
                topup_id=topup.id,
                provider_status=normalized_status,
            )
            return self._topup_to_order_dto(topup=updated or topup)
        return await self._process_topup_webhook(
            topup=topup,
            provider_status=normalized_status,
            provider_reference=normalized_invoice_id,
        )

    async def process_crypto_webhook_invoice(self, *, invoice_id: int) -> Optional[StarsOrderDto]:
        order = await process_crypto_webhook_invoice_support(
            service=self,
            invoice_id=invoice_id,
        )
        if order is not None:
            return order
        topup = await self._find_topup_for_webhook(
            providers=[StarsPaymentProvider.CRYPTO_BOT],
            provider_invoice_id=invoice_id,
        )
        if topup is None:
            return None
        return await self._process_topup_webhook(
            topup=topup,
            provider_status="paid",
            provider_invoice_id=invoice_id,
        )

    async def process_lzt_webhook_invoice(
        self,
        *,
        invoice_id: int | None = None,
        payment_id: str | None = None,
    ) -> Optional[StarsOrderDto]:
        order = await process_lzt_webhook_invoice_support(
            service=self,
            invoice_id=invoice_id,
            payment_id=payment_id,
        )
        if order is not None:
            return order
        topup = await self._find_topup_for_webhook(
            providers=[StarsPaymentProvider.LZT_PAY],
            provider_invoice_id=invoice_id,
            payment_payload=payment_id,
        )
        if topup is None:
            return None
        return await self._process_topup_webhook(
            topup=topup,
            provider_invoice_id=invoice_id,
            payment_payload=payment_id,
        )

    async def process_platega_webhook_payment(
        self,
        *,
        transaction_id: str | None = None,
        payment_payload: str | None = None,
        webhook_status: str | None = None,
    ) -> Optional[StarsOrderDto]:
        order = await process_platega_webhook_payment_support(
            service=self,
            transaction_id=transaction_id,
            payment_payload=payment_payload,
            webhook_status=webhook_status,
        )
        if order is not None:
            return order
        topup = await self._find_topup_for_webhook(
            providers=[StarsPaymentProvider.PLATEGA_PAY],
            payment_payload=payment_payload,
            provider_reference=transaction_id,
        )
        if topup is None:
            return None
        return await self._process_topup_webhook(
            topup=topup,
            provider_status=webhook_status,
            payment_payload=payment_payload,
            provider_reference=transaction_id,
        )

    async def process_heleket_webhook_invoice(
        self,
        *,
        invoice_uuid: str | None = None,
        order_id: str | None = None,
        webhook_status: str | None = None,
    ) -> Optional[StarsOrderDto]:
        order = await process_heleket_webhook_invoice_support(
            service=self,
            invoice_uuid=invoice_uuid,
            order_id=order_id,
            webhook_status=webhook_status,
        )
        if order is not None:
            return order
        topup = await self._find_topup_for_webhook(
            providers=[StarsPaymentProvider.HELEKET_PAY],
            payment_payload=invoice_uuid,
            provider_reference=order_id,
        )
        if topup is None:
            return None
        return await self._process_topup_webhook(
            topup=topup,
            provider_status=webhook_status,
            payment_payload=invoice_uuid,
            provider_reference=order_id,
        )

    async def process_xrocket_webhook_invoice(
        self,
        *,
        payment_payload: str | None = None,
        invoice_id: str | None = None,
        webhook_status: str | None = None,
    ) -> Optional[StarsOrderDto]:
        order = await process_xrocket_webhook_invoice_support(
            service=self,
            payment_payload=payment_payload,
            invoice_id=invoice_id,
            webhook_status=webhook_status,
        )
        if order is not None:
            return order
        topup = await self._find_topup_for_webhook(
            providers=[StarsPaymentProvider.XROCKET_PAY],
            payment_payload=payment_payload,
            provider_reference=invoice_id,
        )
        if topup is None:
            return None
        return await self._process_topup_webhook(
            topup=topup,
            provider_status=webhook_status,
            payment_payload=payment_payload,
            provider_reference=invoice_id,
        )

    async def poll_pending_orders(self, *, limit: int) -> list[PaymentCheckResult]:
        pending_created_after = datetime_now() - self.poll_unpaid_max_age
        order_results = await poll_pending_orders_support(
            service=self,
            limit=limit,
            logger=logger,
            pending_created_after=pending_created_after,
        )
        if limit <= 0:
            return order_results

        async with SQLSessionContext(session_pool=self.session_pool) as (repository, _uow):
            pending_topups = await repository.balance_topups.list_pending_for_polling(
                limit=limit,
                pending_created_after=pending_created_after,
            )
        if not pending_topups:
            return order_results

        semaphore = asyncio.Semaphore(self.poll_concurrency)

        async def verify_topup_one(topup_id: int) -> PaymentCheckResult | None:
            async with semaphore:
                try:
                    return await self.verify_order(
                        order_id=self._encode_topup_order_id(topup_id=topup_id)
                    )
                except Exception:
                    logger.exception(
                        "Failed to verify pending top-up %s in polling loop.",
                        topup_id,
                    )
                    return None

        topup_results = await asyncio.gather(
            *(verify_topup_one(int(topup.id)) for topup in pending_topups),
        )
        merged = list(order_results)
        merged.extend(item for item in topup_results if item is not None)
        return merged

    async def poll_pending_provider_orders(
        self,
        *,
        provider: StarsPaymentProvider,
        limit: int,
    ) -> list[PaymentCheckResult]:
        if limit <= 0:
            return []
        pending_created_after = datetime_now() - self.poll_unpaid_max_age
        order_results = await poll_pending_orders_support(
            service=self,
            limit=limit,
            logger=logger,
            provider=provider,
            pending_created_after=pending_created_after,
        )

        async with SQLSessionContext(session_pool=self.session_pool) as (repository, _uow):
            pending_topups = await repository.balance_topups.list_pending_for_polling(
                limit=limit,
                provider=provider,
                pending_created_after=pending_created_after,
            )
        if not pending_topups:
            return order_results

        semaphore = asyncio.Semaphore(self.poll_concurrency)

        async def verify_topup_one(topup_id: int) -> PaymentCheckResult | None:
            async with semaphore:
                try:
                    return await self.verify_order(
                        order_id=self._encode_topup_order_id(topup_id=topup_id)
                    )
                except Exception:
                    logger.exception(
                        "Failed to verify pending %s top-up %s in polling loop.",
                        provider.value,
                        topup_id,
                    )
                    return None

        topup_results = await asyncio.gather(
            *(verify_topup_one(int(topup.id)) for topup in pending_topups),
        )
        merged = list(order_results)
        merged.extend(item for item in topup_results if item is not None)
        return merged

    async def _is_order_paid(self, *, order: StarsOrderDto) -> tuple[bool, str]:
        return await is_order_paid_support(service=self, order=order)

    async def _fulfill_paid_order(self, *, order_id: int) -> StarsOrderDto:
        return await fulfill_paid_order_support(
            service=self,
            order_id=order_id,
            order_error_cls=StarsOrderError,
            logger=logger,
        )

    async def _apply_referral_rewards(self, *, order_id: int) -> None:
        await apply_referral_rewards_support(
            service=self,
            order_id=order_id,
        )

    async def _mark_failed_and_refund(
        self,
        *,
        order: StarsOrderDto,
        error_text: str,
    ) -> StarsOrderDto:
        return await mark_failed_and_refund_support(
            service=self,
            order=order,
            error_text=error_text,
            order_error_cls=StarsOrderError,
            logger=logger,
        )

    async def _debit_user_balance_if_enough(self, *, user_id: int, amount_cents: int) -> bool:
        async with SQLSessionContext(session_pool=self.session_pool) as (repository, _uow):
            debited = await repository.users.debit_balance_if_enough(
                user_id=user_id,
                amount_cents=amount_cents,
            )
        await self._clear_user_cache(user_id=user_id)
        return debited is not None

    async def _credit_user_balance(self, *, user_id: int, amount_cents: int) -> bool:
        async with SQLSessionContext(session_pool=self.session_pool) as (repository, _uow):
            credited = await repository.users.add_balance(
                user_id=user_id,
                amount_cents=amount_cents,
            )
        await self._clear_user_cache(user_id=user_id)
        return credited is not None

    async def _clear_user_cache(self, *, user_id: int) -> None:
        cache_key: str = build_key("cache", "get_user", user_id=user_id)
        await self.redis.delete(cache_key)

    async def _create_order_record(
        self,
        *,
        user_id: int,
        recipient_username: str,
        stars_count: int,
        product_type: StarsOrderProductType,
        premium_months: int | None = None,
        recipient_user_id: int | None = None,
        amount_cents: int,
        payment_provider: StarsPaymentProvider,
        payment_currency: str,
        status: StarsOrderStatus,
    ) -> StarsOrderDto:
        order = StarsOrder(
            user_id=user_id,
            recipient_username=recipient_username,
            stars_count=stars_count,
            product_type=product_type.value,
            premium_months=premium_months,
            recipient_user_id=recipient_user_id,
            amount_cents=amount_cents,
            payment_provider=payment_provider.value,
            payment_currency=payment_currency,
            status=status.value,
        )
        async with SQLSessionContext(session_pool=self.session_pool) as (_repository, uow):
            await uow.commit(order)
        return order.dto()

    async def _transition_order_status(
        self,
        *,
        order_id: int,
        from_statuses: list[StarsOrderStatus],
        to_status: StarsOrderStatus,
        **data: Any,
    ) -> Optional[StarsOrderDto]:
        async with SQLSessionContext(session_pool=self.session_pool) as (repository, _uow):
            updated = await repository.stars_orders.update_if_status(
                order_id=order_id,
                current_statuses=from_statuses,
                status=to_status.value,
                **data,
            )
            if updated is None:
                return None
            return updated.dto()

    async def _update_order(self, *, order_id: int, **data: Any) -> Optional[StarsOrderDto]:
        serialized_data = {
            key: value.value if isinstance(value, StrEnum) else value
            for key, value in data.items()
        }
        async with SQLSessionContext(session_pool=self.session_pool) as (repository, _uow):
            updated = await repository.stars_orders.update(order_id=order_id, **serialized_data)
            if updated is None:
                return None
            return updated.dto()

    @staticmethod
    def _is_retryable_delivery_error(error_text: str) -> bool:
        lowered = error_text.lower()
        if "payload is not a valid boc comment" in lowered:
            return False
        if "balance is too low" in lowered:
            return False
        if "transaction was not confirmed on-chain in time" in lowered:
            return False
        return any(marker in lowered for marker in RETRYABLE_DELIVERY_ERROR_MARKERS)

    @staticmethod
    def _fulfill_lock_key(*, order_id: int) -> str:
        return f"{FULFILL_LOCK_KEY_PREFIX}:{order_id}"

    async def _acquire_fulfill_lock(self, *, order_id: int) -> str | None:
        lock_key = self._fulfill_lock_key(order_id=order_id)
        lock_token = uuid4().hex
        acquired = await self.redis.set(
            lock_key,
            lock_token,
            ex=FULFILL_LOCK_TTL_SECONDS,
            nx=True,
        )
        return lock_token if acquired else None

    async def _release_fulfill_lock(self, *, order_id: int, lock_token: str) -> None:
        lock_key = self._fulfill_lock_key(order_id=order_id)
        release_script = """
if redis.call('get', KEYS[1]) == ARGV[1] then
    return redis.call('del', KEYS[1])
else
    return 0
end
"""
        try:
            await cast(
                Awaitable[Any],
                self.redis.eval(release_script, 1, lock_key, lock_token),
            )
        except Exception:
            # Lock cleanup is best-effort; TTL guarantees eventual release.
            return

    def provider_payment_fee_percent_text(self, *, provider: StarsPaymentProvider) -> str:
        value = self.payment_fee_percents.get(provider, Decimal("0"))
        return self._format_percent(value)

    def provider_payout_fee_percent_text(self, *, provider: StarsPaymentProvider) -> str:
        value = self.payout_fee_percents.get(provider, Decimal("0"))
        return self._format_percent(value)

    def provider_payout_fixed_usd(self, *, provider: StarsPaymentProvider) -> str:
        payout_fixed_cents = self.payout_fixed_cents.get(provider, 0)
        return price_usd_for_cents(payout_fixed_cents)

    def provider_configured(self, *, provider: StarsPaymentProvider) -> bool:
        return self._is_provider_configured(provider=provider)

    def referral_level_percent_texts(self) -> tuple[str, str, str]:
        return (
            self._format_percent(self.referral_level_percents[0]),
            self._format_percent(self.referral_level_percents[1]),
            self._format_percent(self.referral_level_percents[2]),
        )

    def provider_checkout_fee_percent_text(
        self,
        *,
        provider: StarsPaymentProvider,
        net_amount_cents: int,
    ) -> str:
        if net_amount_cents <= 0:
            return self.provider_payment_fee_percent_text(provider=provider)
        try:
            pricing = self._build_checkout_pricing(
                provider=provider,
                net_amount_cents=net_amount_cents,
            )
        except ValidationError:
            return self.provider_payment_fee_percent_text(provider=provider)
        return pricing.fee_percent_text

    def provider_checkout_fee_display_text(
        self,
        *,
        provider: StarsPaymentProvider,
        net_amount_cents: int,
        compact: bool = False,
    ) -> str:
        if net_amount_cents <= 0:
            return f"{self.provider_payment_fee_percent_text(provider=provider)}%"
        try:
            percent_value = self._display_fee_percent(
                provider=provider,
                payment_rate=self.payment_fee_percents.get(provider, Decimal("0"))
                / Decimal("100"),
                payout_rate=self.payout_fee_percents.get(provider, Decimal("0")) / Decimal("100"),
            )
        except ValidationError:
            return f"{self.provider_payment_fee_percent_text(provider=provider)}%"

        percent_text = self._format_percent(percent_value)
        fixed_component_cents = self._checkout_fixed_component_cents(provider=provider)
        if fixed_component_cents <= 0:
            return f"{percent_text}%"
        fixed_text = price_usd_for_cents(fixed_component_cents)
        if compact:
            return f"{percent_text}%+${fixed_text}"
        return f"{percent_text}% + {fixed_text} USD"

    def provider_currency(self, *, provider: StarsPaymentProvider) -> str:
        return self._provider_currency(provider=provider)

    def provider_supports_payment_amount(
        self,
        *,
        provider: StarsPaymentProvider,
        amount_cents: int,
    ) -> bool:
        if amount_cents <= 0:
            return False
        try:
            self._validate_provider_min_payment_amount(
                provider=provider,
                amount_cents=amount_cents,
            )
        except PaymentMinAmountError:
            return False
        return True

    def checkout_pricing_for_order(self, *, order: StarsOrderDto) -> CheckoutPricing:
        return self._build_checkout_pricing(
            provider=order.payment_provider,
            net_amount_cents=order.amount_cents,
        )

    def preview_checkout_pricing(
        self,
        *,
        provider: StarsPaymentProvider,
        net_amount_cents: int,
    ) -> CheckoutPricing:
        """Compute checkout pricing for a hypothetical order without persisting it."""

        return self._build_checkout_pricing(
            provider=provider,
            net_amount_cents=net_amount_cents,
        )

    def _build_checkout_pricing(
        self,
        *,
        provider: StarsPaymentProvider,
        net_amount_cents: int,
    ) -> CheckoutPricing:
        return build_checkout_pricing(
            provider=provider,
            net_amount_cents=net_amount_cents,
            payment_fee_percents=self.payment_fee_percents,
            payout_fee_percents=self.payout_fee_percents,
            payout_fixed_cents=self.payout_fixed_cents,
            error_type=ValidationError,
        )

    @staticmethod
    def _display_fee_percent(
        *,
        provider: StarsPaymentProvider,
        payment_rate: Decimal,
        payout_rate: Decimal,
    ) -> Decimal:
        return display_fee_percent(
            provider=provider,
            payment_rate=payment_rate,
            payout_rate=payout_rate,
        )

    def _checkout_fixed_component_cents(self, *, provider: StarsPaymentProvider) -> int:
        return checkout_fixed_component_cents(
            provider=provider,
            payment_fee_percents=self.payment_fee_percents,
            payout_fee_percents=self.payout_fee_percents,
            payout_fixed_cents=self.payout_fixed_cents,
        )

    @staticmethod
    def _net_after_fees(
        *,
        invoice_amount: Decimal,
        payment_rate: Decimal,
        payout_rate: Decimal,
        payout_fixed: Decimal,
        payment_fee_on_top: bool,
    ) -> Decimal:
        return calculate_net_after_fees(
            invoice_amount=invoice_amount,
            payment_rate=payment_rate,
            payout_rate=payout_rate,
            payout_fixed=payout_fixed,
            payment_fee_on_top=payment_fee_on_top,
        )

    @staticmethod
    def _parse_percent(value: str, *, default: str) -> Decimal:
        return parse_percent(value, default=default)

    @staticmethod
    def _parse_money_cents(value: str, *, default: str) -> int:
        return parse_money_cents(value, default=default)

    @staticmethod
    def _format_percent(value: Decimal) -> str:
        return format_percent(value)

    @staticmethod
    def _format_amount(value: Decimal) -> str:
        return format_amount(value)

    @staticmethod
    def _calculate_referral_reward_cents(*, amount_cents: int, percent: Decimal) -> int:
        if amount_cents <= 0 or percent <= 0:
            return 0
        reward = (Decimal(amount_cents) * percent / Decimal("100")).quantize(
            Decimal("1"),
            rounding=ROUND_DOWN,
        )
        return max(0, int(reward))

    def _provider_currency(self, *, provider: StarsPaymentProvider) -> str:
        return provider_currency_support(service=self, provider=provider)

    def _provider_min_payment_cents(self, *, provider: StarsPaymentProvider) -> int:
        configured = self.min_payment_amount_cents.get(provider, 100)
        return max(1, int(configured))

    def _validate_provider_min_payment_amount(
        self,
        *,
        provider: StarsPaymentProvider,
        amount_cents: int,
    ) -> None:
        minimum_cents = self._provider_min_payment_cents(provider=provider)
        if amount_cents >= minimum_cents:
            return
        min_amount_text = self._format_amount(Decimal(minimum_cents) / Decimal("100"))
        raise PaymentMinAmountError(
            provider=provider,
            currency="USD",
            min_amount_text=min_amount_text,
        )

    @staticmethod
    def _build_platega_payload(*, local_order_id: int) -> str:
        return build_platega_payload_support(local_order_id=local_order_id)

    @staticmethod
    def _build_heleket_order_id(*, local_order_id: int) -> str:
        return build_heleket_order_id_support(local_order_id=local_order_id)

    def _lzt_callback_url(self) -> str | None:
        return lzt_callback_url_support(service=self)

    def _xrocket_callback_url(self) -> str | None:
        return xrocket_callback_url_support(service=self)

    def _heleket_callback_url(self) -> str | None:
        return heleket_callback_url_support(service=self)
