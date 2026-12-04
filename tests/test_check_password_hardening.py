from __future__ import annotations

import hashlib
import unittest
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import patch

from app.enums.check import CheckStatus
from app.services.crud.check import (
    _MAX_CLAIM_PASSWORD_ATTEMPTS,
    CheckClaimOutcome,
    CheckService,
    ValidationError,
)


class _FakeRedis:
    def __init__(self) -> None:
        self.values: dict[str, int] = {}

    async def get(self, key: str) -> int | None:
        return self.values.get(key)

    async def eval(self, _script: str, _numkeys: int, key: str, _ttl: int) -> int:
        value = int(self.values.get(key, 0)) + 1
        self.values[key] = value
        return value

    async def delete(self, key: str) -> int:
        return 1 if self.values.pop(key, None) is not None else 0


class _FakeCheck:
    def __init__(self, *, password_hash: str | None) -> None:
        self.id = 11
        self.status = CheckStatus.ACTIVE
        self.claim_username = None
        self.claim_password_hash = password_hash
        self.recipient_id: int | None = None
        self.last_error: str | None = None

    def dto(self) -> Any:
        return SimpleNamespace(id=self.id, status=self.status)


class _FakeChecksRepository:
    def __init__(self, check: _FakeCheck) -> None:
        self.check = check

    async def get_by_code_for_update(self, *, code: str) -> _FakeCheck:
        return self.check


class _FakeSession:
    async def scalar(self, _query: Any) -> Any:
        return SimpleNamespace(id=7)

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


def _service(redis: _FakeRedis) -> CheckService:
    return CheckService(
        session_pool=cast(Any, object()),
        redis=cast(Any, redis),
        config=cast(Any, SimpleNamespace()),
        fragment_stars_service=cast(Any, object()),
    )


class CheckPasswordHashTests(unittest.TestCase):
    def test_hash_is_salted_and_verifiable(self) -> None:
        first = CheckService._hash_password("secret")
        second = CheckService._hash_password("secret")

        self.assertNotEqual(first, second)
        self.assertTrue(CheckService._verify_password("secret", first))
        self.assertTrue(CheckService._verify_password("secret", second))

    def test_wrong_password_is_rejected(self) -> None:
        stored = CheckService._hash_password("secret")

        self.assertFalse(CheckService._verify_password("Secret", stored))
        self.assertFalse(CheckService._verify_password("", stored))

    def test_legacy_sha256_hashes_still_verify(self) -> None:
        legacy = hashlib.sha256("old-secret".encode("utf-8")).hexdigest()

        self.assertTrue(CheckService._verify_password("old-secret", legacy))
        self.assertFalse(CheckService._verify_password("nope", legacy))

    def test_creation_rejects_short_passwords(self) -> None:
        with self.assertRaises(ValidationError):
            CheckService._normalize_and_hash_password("abc")

    def test_creation_accepts_long_enough_passwords(self) -> None:
        stored = CheckService._normalize_and_hash_password("abcd")

        self.assertIsNotNone(stored)
        assert stored is not None
        self.assertTrue(CheckService._verify_password("abcd", stored))

    def test_none_password_stays_none(self) -> None:
        self.assertIsNone(CheckService._normalize_and_hash_password(None))


class CheckPasswordAttemptLimitTests(unittest.IsolatedAsyncioTestCase):
    async def test_attempts_are_counted_and_cleared(self) -> None:
        redis = _FakeRedis()
        service = _service(redis)
        key = service._claim_attempts_key(code="a" * 16, recipient_user_id=7)

        for _ in range(_MAX_CLAIM_PASSWORD_ATTEMPTS - 1):
            self.assertFalse(await service._claim_password_attempts_exceeded(key))
            await service._record_failed_claim_password(key)

        self.assertFalse(await service._claim_password_attempts_exceeded(key))
        await service._record_failed_claim_password(key)
        self.assertTrue(await service._claim_password_attempts_exceeded(key))

        await service._clear_claim_password_attempts(key)
        self.assertFalse(await service._claim_password_attempts_exceeded(key))

    async def test_lockout_blocks_even_the_correct_password(self) -> None:
        redis = _FakeRedis()
        service = _service(redis)
        check = _FakeCheck(password_hash=CheckService._hash_password("right-pass"))
        session = _FakeSession()

        with patch(
            "app.services.crud.check.SQLSessionContext",
            new=lambda *, session_pool: _FakeContext(_FakeChecksRepository(check), session),
        ):
            for _ in range(_MAX_CLAIM_PASSWORD_ATTEMPTS):
                result = await service._reserve_for_claim(
                    code="b" * 16,
                    recipient_user_id=7,
                    recipient_username=None,
                    claim_password="wrong-pass",
                )
                self.assertEqual(result.outcome, CheckClaimOutcome.PASSWORD_INVALID)

            locked = await service._reserve_for_claim(
                code="b" * 16,
                recipient_user_id=7,
                recipient_username=None,
                claim_password="right-pass",
            )

        self.assertEqual(locked.outcome, CheckClaimOutcome.PASSWORD_INVALID)

    async def test_correct_password_resets_attempt_counter(self) -> None:
        redis = _FakeRedis()
        service = _service(redis)
        check = _FakeCheck(password_hash=CheckService._hash_password("right-pass"))
        session = _FakeSession()
        key = service._claim_attempts_key(code="c" * 16, recipient_user_id=7)

        with patch(
            "app.services.crud.check.SQLSessionContext",
            new=lambda *, session_pool: _FakeContext(_FakeChecksRepository(check), session),
        ):
            await service._record_failed_claim_password(key)
            result = await service._reserve_for_claim(
                code="c" * 16,
                recipient_user_id=7,
                recipient_username=None,
                claim_password="right-pass",
            )

        self.assertEqual(result.outcome, CheckClaimOutcome.CLAIMED)
        self.assertFalse(await service._claim_password_attempts_exceeded(key))


if __name__ == "__main__":
    unittest.main()
