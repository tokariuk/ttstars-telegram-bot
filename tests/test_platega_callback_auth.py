from __future__ import annotations

import json
import unittest

from app.vendor.platega_sdk.callback import PlategaCallback

_BODY = json.dumps(
    {
        "id": "tx-1",
        "amount": 10,
        "currency": "RUB",
        "status": "CONFIRMED",
        "paymentMethod": 2,
    }
)


def _callback() -> PlategaCallback:
    return PlategaCallback("merchant", "secret")


class PlategaCallbackAuthTests(unittest.TestCase):
    def test_valid_credentials_are_accepted(self) -> None:
        callback = _callback()

        valid = callback.validate_raw(
            {"X-MerchantId": "merchant", "X-Secret": "secret"},
            _BODY,
        )

        self.assertTrue(valid)
        self.assertTrue(callback.is_success())
        self.assertEqual(callback.get_transaction_id(), "tx-1")

    def test_wrong_merchant_is_rejected(self) -> None:
        callback = _callback()

        valid = callback.validate_raw(
            {"X-MerchantId": "other", "X-Secret": "secret"},
            _BODY,
        )

        self.assertFalse(valid)

    def test_wrong_secret_is_rejected(self) -> None:
        callback = _callback()

        valid = callback.validate_raw(
            {"X-MerchantId": "merchant", "X-Secret": "other"},
            _BODY,
        )

        self.assertFalse(valid)

    def test_missing_headers_are_rejected(self) -> None:
        callback = _callback()

        self.assertFalse(callback.validate_raw({}, _BODY))


if __name__ == "__main__":
    unittest.main()
