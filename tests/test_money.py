from __future__ import annotations

import unittest
from datetime import datetime, timezone
from decimal import Decimal

from app.money import (
    ProviderAmountQuote,
    fiat_minor_exponent,
    format_minor_units,
    format_rate,
    from_minor_units,
    resolve_display_currency,
    to_minor_units,
)


class MinorUnitsTests(unittest.TestCase):
    def test_charge_conversion_rounds_up(self) -> None:
        self.assertEqual(to_minor_units(Decimal("90.901"), "RUB"), 9_091)
        self.assertEqual(to_minor_units(Decimal("1.001"), "USD"), 101)

    def test_exact_amounts_are_not_shifted(self) -> None:
        self.assertEqual(to_minor_units(Decimal("412.34"), "UAH"), 41_234)

    def test_unknown_currency_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            to_minor_units(Decimal("1"), "TON")

    def test_round_trip_keeps_minor_units(self) -> None:
        for currency in ("USD", "UAH", "RUB"):
            self.assertEqual(
                to_minor_units(from_minor_units(minor=12_345, currency=currency), currency),
                12_345,
            )

    def test_fiat_exponents(self) -> None:
        self.assertEqual(fiat_minor_exponent("uah"), 2)
        self.assertEqual(fiat_minor_exponent("rub"), 2)
        self.assertIsNone(fiat_minor_exponent("TON"))


class FormattingTests(unittest.TestCase):
    def test_minor_units_render_with_local_separators(self) -> None:
        self.assertEqual(format_minor_units(minor=40_000, currency="UAH"), "400.00")
        self.assertEqual(format_minor_units(minor=123_456, currency="RUB"), "1 234.56")

    def test_non_fiat_currency_has_no_fiat_rendering(self) -> None:
        self.assertIsNone(format_minor_units(minor=1_000_000_000, currency="TON"))

    def test_rate_formatting_trims_zeroes(self) -> None:
        self.assertEqual(format_rate(Decimal("90.90100000")), "90.901")
        self.assertEqual(format_rate(Decimal("1")), "1")
        self.assertIsNone(format_rate(None))


class DisplayCurrencyResolutionTests(unittest.TestCase):
    def test_explicit_choice_wins(self) -> None:
        self.assertEqual(
            resolve_display_currency(currency="uah", language="en"),
            "UAH",
        )

    def test_language_defaults(self) -> None:
        self.assertEqual(resolve_display_currency(currency=None, language="uk"), "UAH")
        self.assertEqual(resolve_display_currency(currency=None, language="ru"), "RUB")
        self.assertEqual(resolve_display_currency(currency=None, language="en"), "USD")

    def test_unsupported_choice_falls_back_to_language(self) -> None:
        self.assertEqual(resolve_display_currency(currency="GBP", language="ru"), "RUB")


class ProviderAmountQuoteTests(unittest.TestCase):
    def test_quote_exposes_display_texts(self) -> None:
        quote = ProviderAmountQuote(
            currency="UAH",
            amount_major=Decimal("413"),
            amount_minor=41_300,
            fx_rate=Decimal("41.3"),
            fx_rate_at=datetime(2026, 12, 13, 10, 0, 0, tzinfo=timezone.utc),
            fx_rate_source="config",
        )

        self.assertEqual(quote.amount_text, "413.00")
        self.assertEqual(quote.fx_rate_text, "41.3")
        self.assertEqual(quote.fx_rate_source, "config")


if __name__ == "__main__":
    unittest.main()
