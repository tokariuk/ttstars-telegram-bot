from __future__ import annotations

import unittest

from app.enums.stars_sell_order import StarsSellPayoutMethod
from app.models.dto.miniapp.sell import CreateSellOrderRequest
from app.services.crud.stars_sell_order import (
    ValidationError,
    detect_payout_method,
    normalize_payout_destination,
)

TON_WALLET = "UQ" + "A" * 46
UA_CARD = "4242424242424242"


class PayoutMethodDetectionTests(unittest.TestCase):
    def test_detects_ton_wallet(self) -> None:
        self.assertEqual(detect_payout_method(TON_WALLET), StarsSellPayoutMethod.TON_USDT)

    def test_detects_ukrainian_bank_card(self) -> None:
        self.assertEqual(
            detect_payout_method(UA_CARD),
            StarsSellPayoutMethod.UKRAINIAN_BANK_CARD,
        )

    def test_detects_card_with_spaces_and_dashes(self) -> None:
        self.assertEqual(
            detect_payout_method("4242 4242-4242 4242"),
            StarsSellPayoutMethod.UKRAINIAN_BANK_CARD,
        )

    def test_rejects_unknown_destination(self) -> None:
        self.assertIsNone(detect_payout_method("not-a-wallet"))
        self.assertIsNone(detect_payout_method(""))


class PayoutDestinationNormalizationTests(unittest.TestCase):
    def test_ton_wallet_is_kept_as_is(self) -> None:
        self.assertEqual(
            normalize_payout_destination(
                payout_method=StarsSellPayoutMethod.TON_USDT,
                value=f"  {TON_WALLET}  ",
            ),
            TON_WALLET,
        )

    def test_card_number_is_reduced_to_digits(self) -> None:
        self.assertEqual(
            normalize_payout_destination(
                payout_method=StarsSellPayoutMethod.UKRAINIAN_BANK_CARD,
                value="4242 4242-4242 4242",
            ),
            UA_CARD,
        )

    def test_card_with_invalid_checksum_is_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            normalize_payout_destination(
                payout_method=StarsSellPayoutMethod.UKRAINIAN_BANK_CARD,
                value="4441111111111111",
            )

    def test_card_with_wrong_length_is_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            normalize_payout_destination(
                payout_method=StarsSellPayoutMethod.UKRAINIAN_BANK_CARD,
                value="424242424242424",
            )

    def test_ton_wallet_is_rejected_for_card_method(self) -> None:
        with self.assertRaises(ValidationError):
            normalize_payout_destination(
                payout_method=StarsSellPayoutMethod.UKRAINIAN_BANK_CARD,
                value=TON_WALLET,
            )

    def test_empty_destination_is_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            normalize_payout_destination(
                payout_method=StarsSellPayoutMethod.TON_USDT,
                value="   ",
            )


class SellOrderRequestContractTests(unittest.TestCase):
    def test_request_accepts_ukrainian_bank_card_method(self) -> None:
        payload = CreateSellOrderRequest(
            stars_count=100,
            payout_wallet="4242 4242 4242 4242",
            payout_method="ukrainian_bank_card",
        )

        self.assertEqual(
            payload.payout_method,
            StarsSellPayoutMethod.UKRAINIAN_BANK_CARD,
        )

    def test_request_defaults_to_ton_wallet(self) -> None:
        payload = CreateSellOrderRequest(stars_count=100, payout_wallet=TON_WALLET)

        self.assertEqual(payload.payout_method, StarsSellPayoutMethod.TON_USDT)

    def test_request_rejects_unknown_payout_method(self) -> None:
        with self.assertRaises(ValueError):
            CreateSellOrderRequest(
                stars_count=100,
                payout_wallet=TON_WALLET,
                payout_method="cash",
            )


if __name__ == "__main__":
    unittest.main()
