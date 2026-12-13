from __future__ import annotations

import unittest
from decimal import Decimal

from app.services.platega_pay import PlategaPayService


def _service(**overrides: object) -> PlategaPayService:
    params: dict[str, object] = {
        "merchant_id": "merchant",
        "secret_key": "secret",
        "base_url": "https://app.platega.io",
        "currency": "RUB",
        "usd_to_currency_rate": "90.901",
    }
    params.update(overrides)
    return PlategaPayService(**params)  # type: ignore[arg-type]


class PlategaPreviewAmountTests(unittest.IsolatedAsyncioTestCase):
    async def test_conversion_rounds_up_to_kopecks(self) -> None:
        service = _service()

        quote = await service.preview_amount(amount_usd="1")

        # 1 * 90.901 = 90.901 -> 90.91 (never 90.90: rounding must not cost money).
        self.assertEqual(quote.amount_major, Decimal("90.91"))
        self.assertEqual(quote.amount_minor, 9_091)
        self.assertEqual(quote.amount_text, "90.91")
        self.assertEqual(quote.currency, "RUB")

    async def test_quote_carries_effective_rate_metadata(self) -> None:
        service = _service()

        quote = await service.preview_amount(amount_usd="10")

        self.assertEqual(quote.fx_rate, Decimal("90.901"))
        self.assertEqual(quote.fx_rate_source, "config")
        self.assertIsNone(quote.fx_rate_at)

    async def test_usd_provider_has_identity_rate(self) -> None:
        service = _service(currency="USD")

        quote = await service.preview_amount(amount_usd="1.005")

        self.assertEqual(quote.amount_major, Decimal("1.01"))
        self.assertEqual(quote.amount_minor, 101)
        self.assertEqual(quote.fx_rate, Decimal("1"))
        self.assertEqual(quote.fx_rate_source, "identity")

    async def test_unconfigured_service_rejects_preview(self) -> None:
        service = _service(secret_key="")

        with self.assertRaises(RuntimeError):
            await service.preview_amount(amount_usd="1")


if __name__ == "__main__":
    unittest.main()
