from __future__ import annotations

import unittest
from decimal import Decimal

from app.services.display_money import DisplayMoney


class DisplayMoneyTests(unittest.TestCase):
    def test_usd_is_a_passthrough(self) -> None:
        money = DisplayMoney(currency="USD", rate=Decimal("1"))

        self.assertEqual(money.format(1_234), "12.34")
        self.assertEqual(money.format_unit_rate(Decimal("0.0162")), "0.0162")
        self.assertEqual(money.to_usd_cents(Decimal("12.34")), 1_234)

    def test_uah_conversion_rounds_prices_up(self) -> None:
        money = DisplayMoney(currency="UAH", rate=Decimal("41.234"))

        # 1.00 USD * 41.234 = 41.234 UAH -> 41.24 (never 41.23).
        self.assertEqual(money.format(100), "41.24")
        self.assertEqual(money.format_unit_rate(Decimal("0.0162")), "0.668")

    def test_user_input_converts_back_without_overcrediting(self) -> None:
        money = DisplayMoney(currency="UAH", rate=Decimal("40"))

        self.assertEqual(money.to_usd_cents(Decimal("400")), 1_000)
        # 399.99 UAH is worth 9.99975 USD; floor keeps the ledger from gaining.
        self.assertEqual(money.to_usd_cents(Decimal("399.99")), 999)


if __name__ == "__main__":
    unittest.main()
