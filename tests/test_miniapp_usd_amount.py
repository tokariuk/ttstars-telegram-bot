from __future__ import annotations

import unittest

from app.endpoints.miniapp.pricing import parse_usd_amount_to_cents
from app.models.dto.miniapp.orders import CreateTopupOrderRequest, QuoteRequest


def _quote(**overrides: object) -> QuoteRequest:
    payload: dict[str, object] = {
        "product_type": "topup",
        "provider": "monobank_pay",
        "amount_usd": 10,
    }
    payload.update(overrides)
    return QuoteRequest.model_validate(payload)


class UsdAmountNormalizationTests(unittest.TestCase):
    def test_quote_accepts_integer_amount(self) -> None:
        request = _quote()

        self.assertEqual(request.amount_usd, "10")
        self.assertEqual(parse_usd_amount_to_cents(request.amount_usd or ""), 1000)

    def test_quote_accepts_float_amount(self) -> None:
        self.assertEqual(_quote(amount_usd=10.5).amount_usd, "10.5")
        self.assertEqual(_quote(amount_usd=10.0).amount_usd, "10.0")

    def test_quote_keeps_string_amount(self) -> None:
        self.assertEqual(_quote(amount_usd="10.50").amount_usd, "10.50")

    def test_topup_order_accepts_numeric_amount(self) -> None:
        request = CreateTopupOrderRequest.model_validate(
            {"provider": "monobank_pay", "amount_usd": 10}
        )

        self.assertEqual(request.amount_usd, "10")

    def test_amount_is_required_for_topup_quotes(self) -> None:
        request = _quote(amount_usd=None)

        self.assertIsNone(request.amount_usd)


if __name__ == "__main__":
    unittest.main()
