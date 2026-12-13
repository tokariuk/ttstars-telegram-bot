from __future__ import annotations

import asyncio
import json
import logging
import re
import secrets
import time
from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from aiohttp import ClientSession, ClientTimeout

from app.money import ProviderAmountQuote, to_minor_units
from app.services.parsing import extract_optional_string
from app.utils.time import datetime_now

logger = logging.getLogger(__name__)

_FIAT_RATE_API_URL = "https://open.er-api.com/v6/latest/USD"
_UAH_CURRENCY_CODE = 980
_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_CODE_PREFIX = "TT"
_CODE_LENGTH = 6
_CODE_RE = re.compile(r"TT[A-Z0-9]{6}")


@dataclass(frozen=True, slots=True)
class MonobankInvoice:
    code: str
    pay_url: str
    amount_minor: int
    currency: str
    status: str
    fx_rate: Decimal | None = None
    fx_rate_at: datetime | None = None
    fx_rate_source: str | None = None


@dataclass(frozen=True, slots=True)
class MonobankTransfer:
    item_id: str
    time: int
    amount_minor: int
    comment: str
    description: str
    hold: bool
    currency_code: int


@dataclass(frozen=True, slots=True)
class MonobankTransferStatus:
    is_paid: bool
    status: str
    item_id: str | None = None


@dataclass(frozen=True, slots=True)
class MonobankWebhookEvent:
    item_id: str
    account: str
    amount_minor: int
    comment: str
    hold: bool
    currency_code: int
    time: int


class _MonobankApiError(RuntimeError):
    pass


class _MonobankRateLimitError(_MonobankApiError):
    pass


class MonobankPayService:
    """Accept UAH card transfers to a Monobank jar (send.monobank.ua).

    There is no invoice API on the receiving side: a payment is a P2P transfer
    with a prefilled amount and comment. Every order carries a short code in the
    comment, and the personal statement API is used to confirm the transfer.
    """

    def __init__(
        self,
        *,
        token: str | None,
        jar_send_id: str | None,
        base_url: str = "https://api.monobank.ua",
        send_base_url: str = "https://send.monobank.ua/jar",
        statement_account: str | None = None,
        usd_to_uah_rate: str | None = None,
        rate_markup_percent: str = "3",
        rate_cache_ttl_seconds: int = 900,
        statement_window_seconds: int = 86_400,
        statement_min_interval_seconds: int = 60,
        amount_tolerance_percent: str = "0",
        round_amount_to_whole: bool = True,
        trust_webhook: bool = True,
    ) -> None:
        self.token = (token or "").strip()
        self.jar_send_id = (jar_send_id or "").strip()
        self.base_url = (base_url or "https://api.monobank.ua").strip().rstrip("/")
        self.send_base_url = (send_base_url or "https://send.monobank.ua/jar").strip().rstrip("/")
        self.statement_account = (statement_account or "").strip()
        self.usd_to_uah_rate = self._parse_optional_positive_decimal(
            usd_to_uah_rate,
            label="Monobank USD/UAH rate",
        )
        self.rate_markup_percent = self._parse_non_negative_decimal(
            rate_markup_percent,
            default="3",
        )
        self.rate_cache_ttl_seconds = max(60, int(rate_cache_ttl_seconds))
        self.statement_window_seconds = max(300, int(statement_window_seconds))
        self.statement_min_interval_seconds = max(15, int(statement_min_interval_seconds))
        self.amount_tolerance_percent = min(
            Decimal("50"),
            self._parse_non_negative_decimal(
                amount_tolerance_percent,
                default="0",
            ),
        )
        self.round_amount_to_whole = bool(round_amount_to_whole)
        self.trust_webhook = bool(trust_webhook)
        self.timeout = ClientTimeout(total=20)

        self._account_id: str | None = self.statement_account or None
        self._account_lock = asyncio.Lock()
        self._statement_cache: list[MonobankTransfer] = []
        self._statement_fetched_at = 0.0
        self._statement_lock = asyncio.Lock()
        self._rate_cache: tuple[Decimal, float] | None = None
        self._rate_fetched_at: datetime | None = None

    @property
    def configured(self) -> bool:
        return bool(self.token and self.jar_send_id and self.base_url and self.send_base_url)

    async def preview_amount(self, *, amount_usd: str) -> ProviderAmountQuote:
        """Resolve the exact UAH amount the jar link will request.

        The effective rate (including the configured markup) is returned so the
        caller can persist it on the order. Rounding always goes up: charging a
        fraction of a hryvnia less than the USD price would be a loss.
        """

        if not self.configured:
            raise RuntimeError("Monobank Pay service is not configured.")

        usd_amount = self._parse_positive_decimal(amount_usd, label="Monobank amount")
        rate, rate_source, rate_at = await self._get_usd_to_uah_rate_details()
        uah_amount = usd_amount * rate
        if self.round_amount_to_whole:
            uah_amount = uah_amount.quantize(Decimal("1"), rounding=ROUND_CEILING)
        else:
            uah_amount = uah_amount.quantize(Decimal("0.01"), rounding=ROUND_CEILING)
        if uah_amount <= 0:
            raise RuntimeError("Monobank payment amount must be positive.")

        return ProviderAmountQuote(
            currency="UAH",
            amount_major=uah_amount,
            amount_minor=to_minor_units(uah_amount, "UAH", rounding=ROUND_CEILING),
            fx_rate=rate,
            fx_rate_at=rate_at,
            fx_rate_source=rate_source,
        )

    async def create_invoice(self, *, amount_usd: str) -> MonobankInvoice:
        """Build a jar payment link with a prefilled amount and order code."""

        quote = await self.preview_amount(amount_usd=amount_usd)
        code = self.generate_code()
        return MonobankInvoice(
            code=code,
            pay_url=self.build_pay_url(amount_minor=quote.amount_minor, code=code),
            amount_minor=quote.amount_minor,
            currency=quote.currency,
            status="pending",
            fx_rate=quote.fx_rate,
            fx_rate_at=quote.fx_rate_at,
            fx_rate_source=quote.fx_rate_source,
        )

    async def get_transfer_status(
        self,
        *,
        code: str,
        expected_amount_minor: int,
    ) -> MonobankTransferStatus:
        if not self.configured:
            return MonobankTransferStatus(is_paid=False, status="unconfigured")

        normalized_code = self.extract_code(code)
        if normalized_code is None:
            return MonobankTransferStatus(is_paid=False, status="code_missing")
        if expected_amount_minor <= 0:
            return MonobankTransferStatus(is_paid=False, status="amount_missing")

        transfers = await self.get_statement()
        matching = next(
            (
                transfer
                for transfer in transfers
                if not transfer.hold and self.extract_code(transfer.comment) == normalized_code
            ),
            None,
        )
        if matching is None:
            return MonobankTransferStatus(is_paid=False, status="pending")
        if matching.amount_minor < self._minimum_acceptable_amount(expected_amount_minor):
            return MonobankTransferStatus(
                is_paid=False,
                status="underpaid",
                item_id=matching.item_id,
            )
        return MonobankTransferStatus(
            is_paid=True,
            status="paid",
            item_id=matching.item_id,
        )

    def webhook_payment_status(
        self,
        *,
        amount_minor: int,
        expected_amount_minor: int,
    ) -> tuple[bool, str]:
        """Check a webhook item against the amount stored at order creation.

        Account, currency and the hold flag are validated by ``is_relevant_event``
        before this is called; here we only compare what was actually paid.
        """

        if expected_amount_minor <= 0 or amount_minor <= 0:
            return False, "amount_missing"
        if amount_minor < self._minimum_acceptable_amount(expected_amount_minor):
            return False, "underpaid"
        return True, "paid_webhook"

    async def get_statement_item_ids(self) -> set[str]:
        transfers = await self.get_statement()
        return {transfer.item_id for transfer in transfers}

    async def get_statement(self) -> list[MonobankTransfer]:
        """Return the statement cache, refreshing it at most once per interval."""

        if not self.configured:
            return []
        if self._is_statement_fresh():
            return self._statement_cache

        async with self._statement_lock:
            if self._is_statement_fresh():
                return self._statement_cache
            try:
                transfers = await self._fetch_statement()
            except _MonobankRateLimitError:
                # Back off: retrying on every call would keep hitting the limit.
                logger.warning("Monobank statement is rate limited, serving stale data")
                self._statement_fetched_at = time.monotonic()
                return self._statement_cache
            except _MonobankApiError as error:
                logger.warning("Monobank statement fetch failed: %s", error)
                self._statement_fetched_at = time.monotonic()
                return self._statement_cache
            self._statement_cache = transfers
            self._statement_fetched_at = time.monotonic()
            return transfers

    async def register_webhook(self, *, webhook_url: str) -> bool:
        """Subscribe the personal API to statement updates for this deployment."""

        if not self.configured:
            return False
        normalized_url = webhook_url.strip()
        if not normalized_url.startswith(("http://", "https://")):
            logger.warning("Monobank webhook URL is invalid: %s", normalized_url)
            return False
        try:
            await self._request_json(
                "/personal/webhook",
                method="POST",
                json_payload={"webHookUrl": normalized_url},
            )
        except _MonobankApiError as error:
            logger.warning("Monobank webhook registration failed: %s", error)
            return False
        return True

    def parse_webhook_event(self, payload: Any) -> MonobankWebhookEvent | None:
        if not isinstance(payload, dict):
            return None
        if str(payload.get("type") or "").strip().lower() != "statementitem":
            return None
        data = payload.get("data")
        if not isinstance(data, dict):
            return None
        item = data.get("statementItem")
        if not isinstance(item, dict):
            return None
        item_id = extract_optional_string(item.get("id"))
        if item_id is None:
            return None
        try:
            amount_minor = int(item.get("amount") or 0)
            currency_code = int(item.get("currencyCode") or 0)
            event_time = int(item.get("time") or 0)
        except TypeError, ValueError:
            return None
        if amount_minor == 0:
            return None
        return MonobankWebhookEvent(
            item_id=item_id,
            account=extract_optional_string(data.get("account")) or "",
            amount_minor=amount_minor,
            comment=str(item.get("comment") or ""),
            hold=bool(item.get("hold")),
            currency_code=currency_code,
            time=event_time,
        )

    def is_relevant_event(self, event: MonobankWebhookEvent) -> bool:
        if event.hold:
            return False
        if event.amount_minor <= 0:
            return False
        if event.currency_code not in {0, _UAH_CURRENCY_CODE}:
            return False
        expected_account = self._account_id
        if expected_account and event.account and event.account != expected_account:
            return False
        return True

    def build_pay_url(self, *, amount_minor: int, code: str) -> str:
        amount_text = (Decimal(amount_minor) / Decimal("100")).quantize(Decimal("0.01"))
        jar_id = self._normalize_send_id(self.jar_send_id)
        return f"{self.send_base_url}/{jar_id}?a={amount_text}&t={code}"

    @classmethod
    def generate_code(cls) -> str:
        suffix = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(_CODE_LENGTH))
        return f"{_CODE_PREFIX}{suffix}"

    @classmethod
    def extract_code(cls, value: str | None) -> str | None:
        if not value:
            return None
        match = _CODE_RE.search(value.strip().upper())
        return match.group(0) if match is not None else None

    def _is_statement_fresh(self) -> bool:
        if self._statement_fetched_at <= 0:
            return False
        return time.monotonic() - self._statement_fetched_at < self.statement_min_interval_seconds

    async def _fetch_statement(self) -> list[MonobankTransfer]:
        account_id = await self._resolve_account_id()
        now = int(time.time())
        since = now - self.statement_window_seconds
        payload = await self._request_json(f"/personal/statement/{account_id}/{since}/{now}")
        if not isinstance(payload, list):
            raise _MonobankApiError("statement payload is not a list")
        transfers: list[MonobankTransfer] = []
        for raw in payload:
            transfer = self._parse_transfer(raw)
            if transfer is not None:
                transfers.append(transfer)
        return transfers

    async def _resolve_account_id(self) -> str:
        if self._account_id:
            return self._account_id
        async with self._account_lock:
            if self._account_id:
                return self._account_id
            payload = await self._request_json("/personal/client-info")
            if not isinstance(payload, dict):
                raise _MonobankApiError("client-info payload is not an object")
            account_id = self._find_jar_account_id(payload.get("jars"))
            if account_id is None:
                raise _MonobankApiError(f"jar {self.jar_send_id!r} was not found in client-info")
            self._account_id = account_id
            return account_id

    def _find_jar_account_id(self, jars: Any) -> str | None:
        if not isinstance(jars, list):
            return None
        expected_send_id = self._normalize_send_id(self.jar_send_id)
        if not expected_send_id:
            return None
        for jar in jars:
            if not isinstance(jar, dict):
                continue
            send_id = self._normalize_send_id(extract_optional_string(jar.get("sendId")))
            jar_id = extract_optional_string(jar.get("id"))
            if send_id == expected_send_id and jar_id is not None:
                return jar_id
        return None

    @staticmethod
    def _normalize_send_id(value: str | None) -> str:
        """`client-info` returns jar send ids as ``jar/<id>``, links use ``<id>``."""

        normalized = (value or "").strip().rstrip("/")
        if not normalized:
            return ""
        normalized = normalized.split("?", 1)[0]
        return normalized.rsplit("/", 1)[-1]

    @staticmethod
    def _parse_transfer(raw: Any) -> MonobankTransfer | None:
        if not isinstance(raw, dict):
            return None
        item_id = extract_optional_string(raw.get("id"))
        if item_id is None:
            return None
        try:
            amount_minor = int(raw.get("amount") or 0)
            event_time = int(raw.get("time") or 0)
            currency_code = int(raw.get("currencyCode") or 0)
        except TypeError, ValueError:
            return None
        return MonobankTransfer(
            item_id=item_id,
            time=event_time,
            amount_minor=amount_minor,
            comment=str(raw.get("comment") or ""),
            description=str(raw.get("description") or ""),
            hold=bool(raw.get("hold")),
            currency_code=currency_code,
        )

    async def _request_json(
        self,
        path: str,
        *,
        method: str = "GET",
        json_payload: Any = None,
    ) -> Any:
        url = f"{self.base_url}{path}"
        try:
            async with ClientSession(timeout=self.timeout) as session:
                async with session.request(
                    method,
                    url,
                    headers={"X-Token": self.token},
                    json=json_payload if json_payload is not None else None,
                ) as response:
                    if response.status == 429:
                        raise _MonobankRateLimitError(f"{path} returned 429")
                    if response.status not in {200, 204}:
                        body = (await response.text())[:200]
                        raise _MonobankApiError(f"{path} returned {response.status}: {body}")
                    if response.status == 204:
                        return None
                    raw = await response.read()
                    if not raw:
                        return None
                    try:
                        return json.loads(raw)
                    except json.JSONDecodeError:
                        return None
        except _MonobankApiError:
            raise
        except Exception as error:
            raise _MonobankApiError(f"{path} request failed: {error}") from error

    async def _get_usd_to_uah_rate_details(self) -> tuple[Decimal, str, datetime | None]:
        if self.usd_to_uah_rate is not None:
            return self.usd_to_uah_rate, "config", None

        now = time.monotonic()
        if self._rate_cache is not None:
            cached_rate, cached_until = self._rate_cache
            if now < cached_until:
                return cached_rate, "public_api", self._rate_fetched_at

        base_rate = await asyncio.to_thread(self._fetch_public_usd_to_uah_rate)
        rate = base_rate * (Decimal("1") + self.rate_markup_percent / Decimal("100"))
        self._rate_cache = (rate, now + self.rate_cache_ttl_seconds)
        self._rate_fetched_at = datetime_now()
        return rate, "public_api", self._rate_fetched_at

    @staticmethod
    def _fetch_public_usd_to_uah_rate() -> Decimal:
        request = Request(
            _FIAT_RATE_API_URL,
            headers={
                "Accept": "application/json",
                "User-Agent": "TTStars/1.0",
            },
            method="GET",
        )
        try:
            with urlopen(request, timeout=10) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as error:
            raise RuntimeError("Failed to fetch USD/UAH rate.") from error

        if not isinstance(payload, dict) or payload.get("result") != "success":
            raise RuntimeError("USD/UAH rate source returned an error.")
        rates = payload.get("rates")
        if not isinstance(rates, dict):
            raise RuntimeError("USD/UAH rate source returned invalid payload.")
        return MonobankPayService._parse_positive_decimal(
            rates.get("UAH"),
            label="USD/UAH rate",
        )

    def _minimum_acceptable_amount(self, expected_amount_minor: int) -> int:
        multiplier = Decimal("1") - self.amount_tolerance_percent / Decimal("100")
        minimum = (Decimal(expected_amount_minor) * multiplier).to_integral_value(
            rounding=ROUND_HALF_UP
        )
        return max(1, int(minimum))

    @staticmethod
    def _parse_positive_decimal(value: Any, *, label: str) -> Decimal:
        try:
            parsed = Decimal(str(value))
        except (InvalidOperation, TypeError) as error:
            raise RuntimeError(f"{label} is invalid.") from error
        if parsed <= 0:
            raise RuntimeError(f"{label} must be positive.")
        return parsed

    @staticmethod
    def _parse_optional_positive_decimal(value: Any, *, label: str) -> Decimal | None:
        if value is None:
            return None
        if isinstance(value, str) and not value.strip():
            return None
        return MonobankPayService._parse_positive_decimal(value, label=label)

    @staticmethod
    def _parse_non_negative_decimal(value: Any, *, default: str) -> Decimal:
        raw = str(value).strip() if value is not None else ""
        try:
            parsed = Decimal(raw or default)
        except InvalidOperation, TypeError:
            parsed = Decimal(default)
        return parsed if parsed > 0 else Decimal("0")
