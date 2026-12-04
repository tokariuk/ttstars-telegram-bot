from __future__ import annotations

import unittest
from datetime import timedelta
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock, patch

from app.enums.stars_order import StarsOrderProductType, StarsPaymentProvider
from app.services.crud.stars_order_support.runtime_ops import _finalize_if_non_rewardable
from app.services.crud.user import UserService
from app.utils.time import datetime_now


class _FakeUsersRepository:
    def __init__(self, *, user: Any, referrer: Any) -> None:
        self.user = user
        self.referrer = referrer
        self.bind_calls: list[dict[str, int]] = []

    async def get(self, *, user_id: int) -> Any:
        if user_id == self.user.id:
            return self.user
        return self.referrer

    async def bind_referrer_if_empty(self, *, user_id: int, referrer_id: int) -> bool:
        self.bind_calls.append({"user_id": user_id, "referrer_id": referrer_id})
        return True


class _FakeContext:
    def __init__(self, repository: _FakeUsersRepository) -> None:
        self.repository = repository

    async def __aenter__(self) -> tuple[Any, None]:
        return SimpleNamespace(users=self.repository), None

    async def __aexit__(self, *_exc_info: object) -> None:
        return None


def _user(*, created_at: Any) -> Any:
    return SimpleNamespace(id=7, referrer_id=None, created_at=created_at)


def _referrer() -> Any:
    return SimpleNamespace(id=5, referrer_id=None)


def _service() -> UserService:
    return UserService(
        session_pool=cast(Any, object()),
        redis=cast(Any, SimpleNamespace(delete=AsyncMock())),
        config=cast(Any, SimpleNamespace()),
        promo_code_service=cast(Any, object()),
    )


class ReferralBindingWindowTests(unittest.IsolatedAsyncioTestCase):
    async def test_existing_user_cannot_be_bound_later(self) -> None:
        repository = _FakeUsersRepository(
            user=_user(created_at=datetime_now() - timedelta(days=30)),
            referrer=_referrer(),
        )

        with patch(
            "app.services.crud.user.SQLSessionContext",
            new=lambda *, session_pool: _FakeContext(repository),
        ):
            bound = await _service().try_bind_referrer(user_id=7, referrer_id=5)

        self.assertFalse(bound)
        self.assertEqual(repository.bind_calls, [])

    async def test_fresh_user_can_be_bound(self) -> None:
        repository = _FakeUsersRepository(
            user=_user(created_at=datetime_now() - timedelta(minutes=5)),
            referrer=_referrer(),
        )

        with patch(
            "app.services.crud.user.SQLSessionContext",
            new=lambda *, session_pool: _FakeContext(repository),
        ):
            bound = await _service().try_bind_referrer(user_id=7, referrer_id=5)

        self.assertTrue(bound)
        self.assertEqual(repository.bind_calls, [{"user_id": 7, "referrer_id": 5}])


class ReferralRewardExclusionTests(unittest.IsolatedAsyncioTestCase):
    async def _finalize(self, *, product_type: Any, provider: Any) -> tuple[bool, AsyncMock]:
        session = AsyncMock()
        order = SimpleNamespace(
            product_type=product_type.value,
            payment_provider=provider.value,
            referral_processed_at=None,
            referral_reward_total_cents=0,
            referral_reward_level1_cents=0,
            referral_reward_level2_cents=0,
            referral_reward_level3_cents=0,
        )

        result = await _finalize_if_non_rewardable(session=session, order=cast(Any, order))

        return result, session

    async def test_topup_orders_are_not_rewarded(self) -> None:
        finalized, session = await self._finalize(
            product_type=StarsOrderProductType.TOPUP,
            provider=StarsPaymentProvider.CRYPTO_BOT,
        )

        self.assertTrue(finalized)
        session.commit.assert_awaited_once()

    async def test_balance_funded_orders_are_not_rewarded(self) -> None:
        for product_type in (
            StarsOrderProductType.STARS,
            StarsOrderProductType.PREMIUM,
        ):
            with self.subTest(product_type=product_type):
                finalized, session = await self._finalize(
                    product_type=product_type,
                    provider=StarsPaymentProvider.BALANCE,
                )

                self.assertTrue(finalized)
                session.commit.assert_awaited_once()

    async def test_external_payments_still_earn_rewards(self) -> None:
        finalized, session = await self._finalize(
            product_type=StarsOrderProductType.STARS,
            provider=StarsPaymentProvider.CRYPTO_BOT,
        )

        self.assertFalse(finalized)
        session.commit.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
