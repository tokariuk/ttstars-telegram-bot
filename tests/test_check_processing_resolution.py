from __future__ import annotations

import unittest
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock, patch

from app.enums.check import CheckProcessingResolution, CheckStatus
from app.services.crud.check import CheckService


class _Check:
    def __init__(self, *, status: CheckStatus = CheckStatus.PROCESSING) -> None:
        self.id = 11
        self.creator_id = 5
        self.status = status
        self.amount_cents = 150
        self.recipient_id: int | None = 7
        self.redeemed_at: Any = None
        self.closed_at: Any = None
        self.last_error: str | None = "timeout"

    def dto(self) -> Any:
        return SimpleNamespace(id=self.id, status=self.status)


class _Creator:
    def __init__(self) -> None:
        self.id = 5
        self.balance_cents = 1000


class _Session:
    def __init__(self, *responses: Any) -> None:
        self.responses = list(responses)
        self.commit = AsyncMock()
        self.refresh = AsyncMock()

    async def scalar(self, _query: Any) -> Any:
        return self.responses.pop(0) if self.responses else None


class _Context:
    def __init__(self, session: _Session) -> None:
        self.session = session

    async def __aenter__(self) -> tuple[Any, None]:
        return SimpleNamespace(session=self.session), None

    async def __aexit__(self, *_exc_info: object) -> None:
        return None


def _service(*, session: _Session) -> tuple[CheckService, AsyncMock]:
    delete = AsyncMock()
    service = CheckService(
        session_pool=cast(Any, object()),
        redis=cast(Any, SimpleNamespace(delete=delete)),
        config=cast(Any, SimpleNamespace()),
        fragment_stars_service=cast(Any, object()),
    )
    return service, delete


class ProcessingCheckResolutionTests(unittest.IsolatedAsyncioTestCase):
    async def _resolve(
        self,
        *,
        resolution: CheckProcessingResolution,
        check: _Check,
        responses: tuple[Any, ...] = (),
    ) -> tuple[Any, _Check, _Creator | None, AsyncMock, AsyncMock]:
        creator = responses[0] if responses else None
        session = _Session(check, *responses)
        service, delete = _service(session=session)
        with patch(
            "app.services.crud.check.SQLSessionContext",
            new=lambda *, session_pool: _Context(session),
        ):
            result = await service.resolve_processing_check(
                check_id=check.id,
                resolution=resolution,
            )
        return result, check, cast(Any, creator), session.commit, delete

    async def test_redeem_marks_check_redeemed(self) -> None:
        result, check, _creator, commit, delete = await self._resolve(
            resolution=CheckProcessingResolution.REDEEM,
            check=_Check(),
        )

        self.assertEqual(check.status, CheckStatus.REDEEMED)
        commit.assert_awaited_once()
        delete.assert_not_awaited()
        self.assertEqual(result.status, CheckStatus.REDEEMED)

    async def test_release_returns_check_to_active(self) -> None:
        _result, check, _creator, commit, _delete = await self._resolve(
            resolution=CheckProcessingResolution.RELEASE,
            check=_Check(),
        )

        self.assertEqual(check.status, CheckStatus.ACTIVE)
        self.assertIsNone(check.recipient_id)
        commit.assert_awaited_once()

    async def test_refund_credits_creator_and_closes_check(self) -> None:
        creator = _Creator()
        _result, check, _creator, commit, delete = await self._resolve(
            resolution=CheckProcessingResolution.REFUND,
            check=_Check(),
            responses=(creator,),
        )

        self.assertEqual(creator.balance_cents, 1150)
        self.assertEqual(check.status, CheckStatus.CLOSED)
        commit.assert_awaited_once()
        delete.assert_awaited_once()

    async def test_non_processing_check_is_left_untouched(self) -> None:
        check = _Check(status=CheckStatus.ACTIVE)

        result, check, _creator, commit, _delete = await self._resolve(
            resolution=CheckProcessingResolution.REFUND,
            check=check,
        )

        self.assertEqual(check.status, CheckStatus.ACTIVE)
        commit.assert_not_awaited()
        self.assertEqual(result.status, CheckStatus.ACTIVE)


if __name__ == "__main__":
    unittest.main()
