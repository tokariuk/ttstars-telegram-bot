from __future__ import annotations

import unittest
from types import SimpleNamespace
from typing import cast

from redis.asyncio import Redis

from app.endpoints.miniapp.deps import AuthContext
from app.endpoints.miniapp.routes.orders import validate_recipient
from app.enums.stars_order import StarsOrderProductType
from app.models.dto.miniapp.orders import RecipientValidateRequest
from app.services.crud.stars_order import StarsOrderService


class MiniAppRecipientValidationTests(unittest.IsolatedAsyncioTestCase):
    async def test_gift_recipient_is_unavailable(self) -> None:
        payload = RecipientValidateRequest(
            username="@valid_name", product_type=StarsOrderProductType.GIFT
        )
        result = await validate_recipient(
            payload,
            cast(AuthContext, SimpleNamespace()),
            cast(Redis, SimpleNamespace()),
            cast(StarsOrderService, SimpleNamespace()),
        )
        self.assertFalse(result.valid)

    async def test_other_recipient_remains_syntax_validated(self) -> None:
        payload = RecipientValidateRequest(username="@valid_name")
        result = await validate_recipient(
            payload,
            cast(AuthContext, SimpleNamespace()),
            cast(Redis, SimpleNamespace()),
            cast(StarsOrderService, SimpleNamespace()),
        )
        self.assertTrue(result.valid)
        self.assertEqual(result.normalized, "valid_name")


if __name__ == "__main__":
    unittest.main()
