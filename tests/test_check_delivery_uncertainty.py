from __future__ import annotations

import unittest
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock, patch

from app.enums.check import CheckStatus
from app.services.crud.check import (
    CheckClaimOutcome,
    CheckService,
)


class _FakeCheck:
    def __init__(self) -> None:
        self.id = 11
        self.creator_id = 5
        self.status = CheckStatus.ACTIVE
        self.stars_count = 100
        self.amount_cents = 150
        self.claim_username = None
        self.claim_password_hash = None
        self.recipient_id: int | None = None
        self.last_error: str | None = None

    def dto(self) -> Any:
        return SimpleNamespace(
            id=self.id,
            status=self.status,
            stars_count=self.stars_count,
            last_error=self.last_error,
        )


class _FakeChecksRepository:
    def __init__(self, check: _FakeCheck) -> None:
        self.check = check

    async def get_by_code_for_update(self, *, code: str) -> _FakeCheck:
        return self.check

    async def get(self, *, check_id: int) -> _FakeCheck:
        return self.check


class _FakeSession:
    def __init__(self, check: _FakeCheck) -> None:
        self.check = check

    async def scalar(self, _query: Any) -> Any:
        return self.check

    async def commit(self) -> None:
        return None

    async def refresh(self, _obj: Any) -> None:
        return None


class _FakeContext:
    def __init__(self, repository: _FakeChecksRepository, session: _FakeSession) -> None:
        self.repository = repository
        self.session = session

    async def __aenter__(self) -> tuple[Any, None]:
        return SimpleNamespace(checks=self.repository, session=self.session), None

    async def __aexit__(self, *_exc_info: object) -> None:
        return None


def _service(*, delivery_error: Exception) -> CheckService:
    fragment = SimpleNamespace(
        configured=True,
        buy_stars=AsyncMock(side_effect=delivery_error),
    )
    service = CheckService(
        session_pool=cast(Any, object()),
        redis=cast(Any, SimpleNamespace()),
        config=cast(Any, SimpleNamespace()),
        fragment_stars_service=cast(Any, fragment),
    )
    return service


class CheckDeliveryErrorClassificationTests(unittest.TestCase):
    def test_definite_failures_are_retryable(self) -> None:
        for text in (
            "Fragment service balance is too low",
            "payload is not a valid boc comment",
            "Invalid stars count. Minimal amount is 50.",
            "Recipient username is invalid.",
        ):
            with self.subTest(text=text):
                self.assertTrue(CheckService._is_definitely_undelivered_delivery_error(text))

    def test_ambiguous_errors_are_not_retryable(self) -> None:
        for text in (
            "connection reset by peer",
            "Transaction was not confirmed on-chain in time",
            "429 Too Many Requests",
            "Unknown fragment delivery error.",
        ):
            with self.subTest(text=text):
                self.assertFalse(CheckService._is_definitely_undelivered_delivery_error(text))


class CheckDeliveryFailureTests(unittest.IsolatedAsyncioTestCase):
    async def _claim(self, service: CheckService) -> tuple[CheckClaimOutcome, _FakeCheck]:
        check = _FakeCheck()
        repository = _FakeChecksRepository(check)
        session = _FakeSession(check)
        with patch(
            "app.services.crud.check.SQLSessionContext",
            new=lambda *, session_pool: _FakeContext(repository, session),
        ):
            result = await service.claim_check(
                code="a" * 16,
                recipient_user_id=7,
                recipient_username="recipient",
                claim_password=None,
            )
        return result.outcome, check

    async def test_ambiguous_error_keeps_check_processing(self) -> None:
        service = _service(delivery_error=RuntimeError("connection reset by peer"))

        with patch.object(
            service,
            "_release_processing_check",
            new=AsyncMock(),
        ) as release:
            outcome, check = await self._claim(service)

        self.assertEqual(outcome, CheckClaimOutcome.DELIVERY_FAILED)
        release.assert_not_awaited()
        self.assertEqual(check.status, CheckStatus.PROCESSING)
        self.assertEqual(check.last_error, "connection reset by peer")

    async def test_definite_error_releases_check_for_retry(self) -> None:
        service = _service(delivery_error=RuntimeError("Fragment service balance is too low"))

        with patch.object(
            service,
            "_release_processing_check",
            new=AsyncMock(),
        ) as release:
            outcome, _check = await self._claim(service)

        self.assertEqual(outcome, CheckClaimOutcome.DELIVERY_FAILED)
        release.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()
