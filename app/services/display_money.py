from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_DOWN, Decimal
from typing import TYPE_CHECKING

from app.enums.stars_order import StarsPaymentProvider
from app.money import format_minor_units, resolve_display_currency, to_minor_units
from app.stars import price_usd_for_cents

if TYPE_CHECKING:
    from app.models.dto.user import UserDto
    from app.services.crud.stars_order import StarsOrderService


@dataclass(frozen=True, slots=True)
class DisplayMoney:
    """Formats USD-cent ledger amounts in the currency a user chose.

    ``rate`` is the effective USD -> currency rate of the payment rail for that
    currency (Monobank for UAH, Platega for RUB), so the price a user sees is
    the same one they would be charged at checkout.
    """

    currency: str
    rate: Decimal

    @property
    def is_usd(self) -> bool:
        return self.currency == "USD"

    def format(self, cents: int) -> str:
        cents = max(0, int(cents))
        if self.is_usd:
            return price_usd_for_cents(cents)
        amount = (Decimal(cents) / Decimal("100")) * self.rate
        minor = to_minor_units(amount, self.currency)
        text = format_minor_units(minor=minor, currency=self.currency)
        return text if text is not None else price_usd_for_cents(cents)

    def format_unit_rate(self, usd_rate: Decimal) -> str:
        local = Decimal(usd_rate) if self.is_usd else Decimal(usd_rate) * self.rate
        text = f"{local:.4f}".rstrip("0").rstrip(".")
        return text or "0"

    def to_usd_cents(self, amount: Decimal) -> int:
        """Convert a user-entered display amount back to USD cents.

        Rounds down so the ledger never credits more USD than the entered local
        amount is worth at the displayed rate.
        """

        usd = Decimal(amount) if self.is_usd or self.rate <= 0 else Decimal(amount) / self.rate
        return int((usd * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_DOWN))


async def display_money_for_user(
    *,
    stars_order_service: StarsOrderService,
    user: UserDto,
) -> DisplayMoney:
    currency = resolve_display_currency(currency=user.currency, language=user.language)
    if currency == "USD":
        return DisplayMoney(currency="USD", rate=Decimal("1"))

    provider = (
        StarsPaymentProvider.MONOBANK_PAY
        if currency == "UAH"
        else StarsPaymentProvider.PLATEGA_PAY
    )
    try:
        quote = await stars_order_service.preview_provider_amount(
            provider=provider,
            amount_cents=100,
        )
    except Exception:
        quote = None
    if quote is None or quote.fx_rate is None or quote.fx_rate <= 0:
        # The rail for this currency is unavailable; fall back to USD rather
        # than showing a price the user cannot actually pay.
        return DisplayMoney(currency="USD", rate=Decimal("1"))
    return DisplayMoney(currency=currency, rate=quote.fx_rate)
