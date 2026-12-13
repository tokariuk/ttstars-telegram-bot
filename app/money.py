from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_CEILING, Decimal
from typing import Final

# Currencies whose minor unit we can render and compare. Crypto assets use
# provider-specific units (nano-TON, 6-decimal USDT) and keep their own
# formatting, so they are intentionally not listed here.
FIAT_MINOR_EXPONENTS: Final[dict[str, int]] = {
    "USD": 2,
    "EUR": 2,
    "UAH": 2,
    "RUB": 2,
}

SUPPORTED_DISPLAY_CURRENCIES: Final[tuple[str, ...]] = ("USD", "UAH", "RUB")

_LANGUAGE_DEFAULT_CURRENCY: Final[dict[str, str]] = {
    "uk": "UAH",
    "ru": "RUB",
}


@dataclass(frozen=True, slots=True)
class ProviderAmountQuote:
    """What a payment provider will charge, with the FX rate used to get there.

    ``amount_major`` is the human-facing amount and is kept as ``Decimal`` so the
    provider request is built without float drift. ``amount_minor`` is the exact
    integer value persisted on the order for reconciliation.
    """

    currency: str
    amount_major: Decimal
    amount_minor: int
    fx_rate: Decimal | None = None
    fx_rate_at: datetime | None = None
    fx_rate_source: str | None = None

    @property
    def amount_text(self) -> str | None:
        return format_minor_units(minor=self.amount_minor, currency=self.currency)

    @property
    def fx_rate_text(self) -> str | None:
        return format_rate(self.fx_rate)


def fiat_minor_exponent(currency: str) -> int | None:
    return FIAT_MINOR_EXPONENTS.get((currency or "").strip().upper())


def is_supported_display_currency(currency: str) -> bool:
    return (currency or "").strip().upper() in SUPPORTED_DISPLAY_CURRENCIES


def resolve_display_currency(*, currency: str | None, language: str | None) -> str:
    """Pick the currency used for prices shown to a user.

    An explicit profile choice wins. Without one, Ukrainian and Russian
    accounts default to the currency of their usual payment rail.
    """

    normalized = (currency or "").strip().upper()
    if normalized in SUPPORTED_DISPLAY_CURRENCIES:
        return normalized
    language_code = (language or "").strip().lower()
    return _LANGUAGE_DEFAULT_CURRENCY.get(language_code, "USD")


def to_minor_units(
    amount: Decimal,
    currency: str,
    *,
    rounding: str = ROUND_CEILING,
) -> int:
    """Convert a major-unit amount to integer minor units without float math.

    Customer-facing charges default to ``ROUND_CEILING`` so rounding always works
    in the merchant's favour instead of donating fractions of a unit.
    """

    exponent = fiat_minor_exponent(currency)
    if exponent is None:
        raise ValueError(f"Unsupported currency for minor units: {currency!r}")
    scale = Decimal(10) ** exponent
    return int((Decimal(amount) * scale).quantize(Decimal("1"), rounding=rounding))


def from_minor_units(*, minor: int, currency: str) -> Decimal:
    exponent = fiat_minor_exponent(currency)
    if exponent is None:
        raise ValueError(f"Unsupported currency for minor units: {currency!r}")
    return Decimal(int(minor)) / (Decimal(10) ** exponent)


def format_minor_units(*, minor: int, currency: str) -> str | None:
    """Render minor units for display, or ``None`` for non-fiat currencies."""

    exponent = fiat_minor_exponent(currency)
    if exponent is None:
        return None
    amount = from_minor_units(minor=minor, currency=currency).quantize(
        Decimal(1).scaleb(-exponent)
    )
    return f"{amount:,.{exponent}f}".replace(",", " ")


def format_rate(rate: Decimal | None) -> str | None:
    if rate is None:
        return None
    text = f"{rate:.8f}".rstrip("0").rstrip(".")
    return text or "0"
