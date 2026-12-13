from __future__ import annotations

import time
import unittest
from decimal import Decimal
from unittest.mock import AsyncMock, patch

from app.endpoints.miniapp.providers import (
    SUPPORTED_PAYMENT_PROVIDERS,
    TOPUP_PAYMENT_PROVIDERS,
    provider_title,
)
from app.enums.stars_order import StarsPaymentProvider
from app.services.monobank_pay import (
    MonobankPayService,
    MonobankTransfer,
)


def _service(**overrides: object) -> MonobankPayService:
    params: dict[str, object] = {
        "token": "token",
        "jar_send_id": "jar123",
        "base_url": "https://api.monobank.ua",
        "send_base_url": "https://send.monobank.ua/jar",
        "usd_to_uah_rate": "40",
        "round_amount_to_whole": True,
    }
    params.update(overrides)
    return MonobankPayService(**params)  # type: ignore[arg-type]


def _transfer(
    *,
    item_id: str = "item-1",
    amount_minor: int = 40_000,
    comment: str = "TTABCDEF",
    hold: bool = False,
    currency_code: int = 980,
) -> MonobankTransfer:
    return MonobankTransfer(
        item_id=item_id,
        time=1_700_000_000,
        amount_minor=amount_minor,
        comment=comment,
        description="Від: Test",
        hold=hold,
        currency_code=currency_code,
    )


class MonobankCodeTests(unittest.TestCase):
    def test_generate_code_has_expected_shape(self) -> None:
        code = MonobankPayService.generate_code()
        self.assertRegex(code, r"^TT[A-Z0-9]{6}$")
        self.assertEqual(MonobankPayService.extract_code(code), code)

    def test_extract_code_ignores_surrounding_text_and_case(self) -> None:
        self.assertEqual(
            MonobankPayService.extract_code("Пополнение tt7k3f9q спасибо"),
            "TT7K3F9Q",
        )
        self.assertIsNone(MonobankPayService.extract_code("без кода"))
        self.assertIsNone(MonobankPayService.extract_code(""))


class MonobankInvoiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_create_invoice_converts_and_prefills_link(self) -> None:
        service = _service()

        invoice = await service.create_invoice(amount_usd="10")

        self.assertEqual(invoice.amount_minor, 40_000)
        self.assertEqual(invoice.currency, "UAH")
        self.assertEqual(invoice.fx_rate, Decimal("40"))
        self.assertEqual(invoice.fx_rate_source, "config")
        self.assertIsNone(invoice.fx_rate_at)
        self.assertRegex(invoice.code, r"^TT[A-Z0-9]{6}$")
        self.assertIn("a=400.00", invoice.pay_url)
        self.assertIn(f"t={invoice.code}", invoice.pay_url)
        self.assertTrue(invoice.pay_url.startswith("https://send.monobank.ua/jar/jar123?"))

    async def test_create_invoice_rounds_up_to_whole_hryvnia(self) -> None:
        service = _service(usd_to_uah_rate="41.234")

        invoice = await service.create_invoice(amount_usd="10")

        self.assertEqual(invoice.amount_minor, 41_300)
        self.assertEqual(invoice.fx_rate, Decimal("41.234"))
        self.assertIn("a=413.00", invoice.pay_url)

    async def test_create_invoice_keeps_kopecks_when_rounding_disabled(self) -> None:
        service = _service(usd_to_uah_rate="41.234", round_amount_to_whole=False)

        invoice = await service.create_invoice(amount_usd="10")

        self.assertEqual(invoice.amount_minor, 41_234)
        self.assertIn("a=412.34", invoice.pay_url)

    async def test_preview_amount_reports_currency_and_rate(self) -> None:
        service = _service(usd_to_uah_rate="41.234")

        quote = await service.preview_amount(amount_usd="10")

        self.assertEqual(quote.currency, "UAH")
        self.assertEqual(quote.amount_major, Decimal("413"))
        self.assertEqual(quote.amount_minor, 41_300)
        self.assertEqual(quote.amount_text, "413.00")
        self.assertEqual(quote.fx_rate_text, "41.234")

    async def test_unconfigured_service_rejects_invoice(self) -> None:
        service = _service(token="")

        with self.assertRaises(RuntimeError):
            await service.create_invoice(amount_usd="10")


class MonobankTransferStatusTests(unittest.IsolatedAsyncioTestCase):
    def _prime(self, service: MonobankPayService, transfers: list[MonobankTransfer]) -> None:
        service._statement_cache = transfers  # noqa: SLF001
        service._statement_fetched_at = time.monotonic()  # noqa: SLF001

    async def test_matches_by_comment_code(self) -> None:
        service = _service()
        self._prime(service, [_transfer(comment="заказ TTABCDEF")])

        status = await service.get_transfer_status(
            code="TTABCDEF",
            expected_amount_minor=40_000,
        )

        self.assertTrue(status.is_paid)
        self.assertEqual(status.status, "paid")
        self.assertEqual(status.item_id, "item-1")

    async def test_ignores_hold_and_other_codes(self) -> None:
        service = _service()
        self._prime(
            service,
            [
                _transfer(item_id="held", hold=True),
                _transfer(item_id="other", comment="TTZZZZZZ"),
            ],
        )

        status = await service.get_transfer_status(
            code="TTABCDEF",
            expected_amount_minor=40_000,
        )

        self.assertFalse(status.is_paid)
        self.assertEqual(status.status, "pending")

    async def test_underpayment_is_not_paid(self) -> None:
        service = _service()
        self._prime(service, [_transfer(amount_minor=10_000)])

        status = await service.get_transfer_status(
            code="TTABCDEF",
            expected_amount_minor=40_000,
        )

        self.assertFalse(status.is_paid)
        self.assertEqual(status.status, "underpaid")

    async def test_small_currency_difference_within_tolerance_is_paid(self) -> None:
        service = _service(amount_tolerance_percent="2")
        self._prime(service, [_transfer(amount_minor=39_600)])

        status = await service.get_transfer_status(
            code="TTABCDEF",
            expected_amount_minor=40_000,
        )

        self.assertTrue(status.is_paid)

    async def test_underpayment_is_rejected_by_default(self) -> None:
        service = _service()
        self._prime(service, [_transfer(amount_minor=39_600)])

        status = await service.get_transfer_status(
            code="TTABCDEF",
            expected_amount_minor=40_000,
        )

        self.assertFalse(status.is_paid)
        self.assertEqual(status.status, "underpaid")

    async def test_overpayment_is_paid(self) -> None:
        service = _service()
        self._prime(service, [_transfer(amount_minor=45_000)])

        status = await service.get_transfer_status(
            code="TTABCDEF",
            expected_amount_minor=40_000,
        )

        self.assertTrue(status.is_paid)

    async def test_missing_code_is_reported(self) -> None:
        service = _service()

        status = await service.get_transfer_status(
            code="",
            expected_amount_minor=40_000,
        )

        self.assertFalse(status.is_paid)
        self.assertEqual(status.status, "code_missing")


class MonobankWebhookTests(unittest.TestCase):
    def _payload(self, **item_overrides: object) -> dict[str, object]:
        item: dict[str, object] = {
            "id": "item-9",
            "time": 1_700_000_000,
            "amount": 40_000,
            "currencyCode": 980,
            "comment": "TTABCDEF",
            "hold": False,
        }
        item.update(item_overrides)
        return {"type": "StatementItem", "data": {"account": "acc", "statementItem": item}}

    def test_parses_statement_item(self) -> None:
        service = _service()

        event = service.parse_webhook_event(self._payload())

        assert event is not None
        self.assertEqual(event.item_id, "item-9")
        self.assertEqual(event.amount_minor, 40_000)
        self.assertEqual(event.comment, "TTABCDEF")
        self.assertFalse(event.hold)

    def test_ignores_hello_and_malformed_events(self) -> None:
        service = _service()

        self.assertIsNone(service.parse_webhook_event({"type": "Hello"}))
        self.assertIsNone(service.parse_webhook_event({"type": "StatementItem"}))
        self.assertIsNone(service.parse_webhook_event([]))

    def test_relevance_filters_hold_outgoing_and_foreign_currency(self) -> None:
        service = _service()
        account_id = "acc"
        service._account_id = account_id  # noqa: SLF001

        base = service.parse_webhook_event(self._payload())
        assert base is not None
        self.assertTrue(service.is_relevant_event(base))

        held = service.parse_webhook_event(self._payload(hold=True))
        assert held is not None
        self.assertFalse(service.is_relevant_event(held))

        outgoing = service.parse_webhook_event(self._payload(amount=-40_000))
        assert outgoing is not None
        self.assertFalse(service.is_relevant_event(outgoing))

        foreign = service.parse_webhook_event(self._payload(currencyCode=840))
        assert foreign is not None
        self.assertFalse(service.is_relevant_event(foreign))

        other_account = service.parse_webhook_event(
            {
                "type": "StatementItem",
                "data": {
                    "account": "other",
                    "statementItem": {
                        "id": "1",
                        "amount": 1,
                        "currencyCode": 980,
                        "comment": "TTABCDEF",
                        "time": 0,
                    },
                },
            }
        )
        assert other_account is not None
        self.assertFalse(service.is_relevant_event(other_account))


class MonobankMiniappCatalogTests(unittest.TestCase):
    def test_method_is_exposed_in_miniapp(self) -> None:
        self.assertIn(StarsPaymentProvider.MONOBANK_PAY, SUPPORTED_PAYMENT_PROVIDERS)
        self.assertIn(StarsPaymentProvider.MONOBANK_PAY, TOPUP_PAYMENT_PROVIDERS)
        self.assertEqual(provider_title(StarsPaymentProvider.MONOBANK_PAY), "Monobank")


class MonobankAccountResolutionTests(unittest.TestCase):
    def test_finds_jar_by_prefixed_send_id(self) -> None:
        service = _service()

        resolved = service._find_jar_account_id(  # noqa: SLF001
            [{"id": "acc-1", "sendId": "jar/jar123"}]
        )

        self.assertEqual(resolved, "acc-1")

    def test_finds_jar_by_full_link_send_id(self) -> None:
        service = _service()

        resolved = service._find_jar_account_id(  # noqa: SLF001
            [{"id": "acc-1", "sendId": "https://send.monobank.ua/jar/jar123"}]
        )

        self.assertEqual(resolved, "acc-1")

    def test_ignores_other_jars(self) -> None:
        service = _service()

        resolved = service._find_jar_account_id(  # noqa: SLF001
            [{"id": "acc-2", "sendId": "jar/other"}]
        )

        self.assertIsNone(resolved)

    def test_build_pay_url_normalizes_send_id(self) -> None:
        service = _service(jar_send_id="jar/jar123")

        url = service.build_pay_url(amount_minor=40_000, code="TTABCDEF")

        self.assertEqual(url, "https://send.monobank.ua/jar/jar123?a=400.00&t=TTABCDEF")


class MonobankWebhookAmountTests(unittest.TestCase):
    def test_accepts_payment_within_tolerance(self) -> None:
        service = _service()

        is_paid, status = service.webhook_payment_status(
            amount_minor=40_000,
            expected_amount_minor=40_000,
        )

        self.assertTrue(is_paid)
        self.assertEqual(status, "paid_webhook")

    def test_accepts_overpayment(self) -> None:
        service = _service()

        is_paid, _ = service.webhook_payment_status(
            amount_minor=45_000,
            expected_amount_minor=40_000,
        )

        self.assertTrue(is_paid)

    def test_rejects_underpayment(self) -> None:
        service = _service()

        is_paid, status = service.webhook_payment_status(
            amount_minor=10_000,
            expected_amount_minor=40_000,
        )

        self.assertFalse(is_paid)
        self.assertEqual(status, "underpaid")

    def test_rejects_small_underpayment_by_default(self) -> None:
        service = _service()

        is_paid, status = service.webhook_payment_status(
            amount_minor=39_600,
            expected_amount_minor=40_000,
        )

        self.assertFalse(is_paid)
        self.assertEqual(status, "underpaid")

    def test_rejects_missing_amounts(self) -> None:
        service = _service()

        is_paid, status = service.webhook_payment_status(
            amount_minor=0,
            expected_amount_minor=40_000,
        )

        self.assertFalse(is_paid)
        self.assertEqual(status, "amount_missing")


class MonobankWebhookRegistrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_registers_webhook_url(self) -> None:
        service = _service()
        with patch.object(service, "_request_json", new_callable=AsyncMock) as request:
            registered = await service.register_webhook(webhook_url="https://example.test/hook")

        self.assertTrue(registered)
        request.assert_awaited_once_with(
            "/personal/webhook",
            method="POST",
            json_payload={"webHookUrl": "https://example.test/hook"},
        )

    async def test_rejects_invalid_url(self) -> None:
        service = _service()
        with patch.object(service, "_request_json", new_callable=AsyncMock) as request:
            registered = await service.register_webhook(webhook_url="not-a-url")

        self.assertFalse(registered)
        request.assert_not_awaited()

    async def test_unconfigured_service_skips_registration(self) -> None:
        service = _service(token="")
        with patch.object(service, "_request_json", new_callable=AsyncMock) as request:
            registered = await service.register_webhook(webhook_url="https://example.test/hook")

        self.assertFalse(registered)
        request.assert_not_awaited()


class MonobankRateTests(unittest.TestCase):
    def test_fixed_rate_is_used_as_is(self) -> None:
        service = _service(usd_to_uah_rate="41.5")

        self.assertEqual(service.usd_to_uah_rate, Decimal("41.5"))
        self.assertIsNone(service._rate_cache)  # noqa: SLF001


if __name__ == "__main__":
    unittest.main()
