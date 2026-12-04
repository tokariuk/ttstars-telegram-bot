from __future__ import annotations

import unittest
from typing import Any, cast

from app.services.crud.stars_order_support.order_payloads import (
    _prepare_external_topup_payload,
)
from app.services.crud.stars_order_support.queries import (
    _clamped_fetch_limit,
    _page_window,
)


class PaginationClampTests(unittest.TestCase):
    def test_normal_page_is_not_clamped(self) -> None:
        self.assertEqual(_clamped_fetch_limit(page=1, page_size=20), 41)

    def test_huge_page_is_clamped(self) -> None:
        self.assertEqual(_clamped_fetch_limit(page=10**9, page_size=100), 10_000)

    def test_negative_values_are_normalized(self) -> None:
        self.assertEqual(_clamped_fetch_limit(page=-5, page_size=0), 2)


class TopupAmountLimitTests(unittest.TestCase):
    class _Error(RuntimeError):
        pass

    def _build(self, amount_cents: int | None) -> Any:
        return _prepare_external_topup_payload(
            user_id=7,
            forced_amount_cents=amount_cents,
            validation_error_cls=cast(Any, self._Error),
        )

    def test_amount_below_minimum_is_rejected(self) -> None:
        with self.assertRaises(self._Error):
            self._build(99)

    def test_missing_amount_is_rejected(self) -> None:
        with self.assertRaises(self._Error):
            self._build(None)

    def test_amount_above_maximum_is_rejected(self) -> None:
        with self.assertRaises(self._Error):
            self._build(1_000_001)

    def test_reasonable_amount_is_accepted(self) -> None:
        payload = self._build(500)

        self.assertEqual(payload.amount_cents, 500)


class PaginationWindowTests(unittest.TestCase):
    def test_pages_within_the_window_have_next(self) -> None:
        has_next, total_pages = _page_window(total_count=250, page=0, page_size=100)

        self.assertTrue(has_next)
        self.assertEqual(total_pages, 3)

    def test_pages_beyond_the_window_do_not_advertise_more(self) -> None:
        has_next, total_pages = _page_window(
            total_count=50_000,
            page=200,
            page_size=100,
        )

        self.assertFalse(has_next)
        self.assertEqual(total_pages, 100)

    def test_empty_history_still_has_one_page(self) -> None:
        has_next, total_pages = _page_window(total_count=0, page=0, page_size=100)

        self.assertFalse(has_next)
        self.assertEqual(total_pages, 1)


if __name__ == "__main__":
    unittest.main()
