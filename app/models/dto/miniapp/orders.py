from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Optional

from pydantic import BeforeValidator, Field

from app.enums.stars_order import StarsOrderProductType, StarsOrderStatus, StarsPaymentProvider
from app.models.base import PydanticModel


def _normalize_usd_amount(value: Any) -> Any:
    """Accept numeric JSON amounts and normalize them to the string contract.

    Clients (including the Mini App) send ``amount_usd`` as a number for quotes,
    which a plain ``str`` field rejects with 422.
    """

    if isinstance(value, bool):
        return value
    if isinstance(value, (int, Decimal)):
        return format(Decimal(str(value)), "f")
    if isinstance(value, float):
        return format(Decimal(str(value)), "f")
    return value


UsdAmount = Annotated[str, BeforeValidator(_normalize_usd_amount)]


class OrderResponse(PydanticModel):
    id: int
    user_id: int
    product_type: StarsOrderProductType
    status: StarsOrderStatus
    is_open: bool
    recipient_username: str
    stars_count: int
    premium_months: Optional[int] = None
    amount_cents: int
    amount_usd: str
    payment_provider: StarsPaymentProvider
    payment_currency: str
    checkout_total_cents: int
    checkout_total_usd: str
    checkout_fee_percent: str
    payment_amount_minor: Optional[int] = None
    payment_amount_text: Optional[str] = None
    payment_total_minor: Optional[int] = None
    payment_total_text: Optional[str] = None
    fx_rate: Optional[str] = None
    fx_rate_at: Optional[datetime] = None
    fx_rate_source: Optional[str] = None
    checkout_url: Optional[str] = None
    provider_status: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    paid_at: Optional[datetime] = None
    fulfilled_at: Optional[datetime] = None
    canceled_at: Optional[datetime] = None
    failed_at: Optional[datetime] = None


class OrdersPageResponse(PydanticModel):
    items: list[OrderResponse]
    page: int
    page_size: int
    total_pages: int
    has_next: bool


class CreateStarsOrderRequest(PydanticModel):
    provider: StarsPaymentProvider
    recipient_username: str = Field(min_length=5, max_length=64)
    stars_count: int = Field(ge=1)


class CreatePremiumOrderRequest(PydanticModel):
    provider: StarsPaymentProvider
    recipient_username: str = Field(min_length=5, max_length=64)
    months: int = Field(ge=1)


class CreateTopupOrderRequest(PydanticModel):
    provider: StarsPaymentProvider
    amount_usd: UsdAmount = Field(min_length=1, max_length=32)


class QuoteRequest(PydanticModel):
    product_type: StarsOrderProductType
    provider: StarsPaymentProvider
    stars_count: Optional[int] = Field(default=None, ge=1)
    months: Optional[int] = Field(default=None, ge=1)
    amount_usd: Optional[UsdAmount] = Field(default=None, max_length=32)


class QuoteResponse(PydanticModel):
    product_type: StarsOrderProductType
    provider: StarsPaymentProvider
    currency: str
    net_amount_cents: int
    net_amount_usd: str
    checkout_total_cents: int
    checkout_total_usd: str
    fee_percent: str
    fee_display: str
    # Local-currency amount the provider will charge. Present for fiat
    # providers (UAH/RUB) and ``None`` for crypto assets.
    payment_amount_minor: Optional[int] = None
    payment_amount_text: Optional[str] = None
    # The payer total including fees charged on top by the provider.
    payment_total_minor: Optional[int] = None
    payment_total_text: Optional[str] = None
    fx_rate: Optional[str] = None
    fx_rate_at: Optional[datetime] = None
    fx_rate_source: Optional[str] = None


class PaymentCheckResponse(PydanticModel):
    outcome: str
    provider_status: Optional[str] = None
    order: Optional[OrderResponse] = None


class RecipientValidateRequest(PydanticModel):
    username: str = Field(min_length=1, max_length=64)
    product_type: Optional[StarsOrderProductType] = None


class RecipientValidateResponse(PydanticModel):
    valid: bool
    normalized: Optional[str] = None
