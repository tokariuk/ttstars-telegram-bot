from __future__ import annotations

import unittest
from typing import Any, cast

from app.endpoints.telegram import TelegramRequestHandler
from app.runners.app import require_webhook_secret


def _handler(secret_token: str | None) -> TelegramRequestHandler:
    return TelegramRequestHandler(
        dispatcher=cast(Any, object()),
        bot=cast(Any, object()),
        path="/telegram",
        secret_token=secret_token,
    )


class TelegramWebhookSecretTests(unittest.TestCase):
    def test_missing_secret_rejects_every_token(self) -> None:
        handler = _handler(None)

        self.assertFalse(handler.verify_secret(""))
        self.assertFalse(handler.verify_secret("anything"))

    def test_blank_secret_rejects_every_token(self) -> None:
        handler = _handler("   ")

        self.assertFalse(handler.verify_secret("   "))
        self.assertFalse(handler.verify_secret("anything"))

    def test_configured_secret_requires_exact_constant_time_match(self) -> None:
        handler = _handler("s3cret-token")

        self.assertTrue(handler.verify_secret("s3cret-token"))
        self.assertFalse(handler.verify_secret("s3cret-toke"))
        self.assertFalse(handler.verify_secret("s3cret-token "))
        self.assertFalse(handler.verify_secret(""))

    def test_startup_validation_rejects_empty_secret(self) -> None:
        for value in (None, "", "   "):
            with self.subTest(value=value):
                with self.assertRaises(RuntimeError):
                    require_webhook_secret(value)

    def test_startup_validation_returns_configured_secret(self) -> None:
        self.assertEqual(require_webhook_secret("  s3cret-token  "), "s3cret-token")


if __name__ == "__main__":
    unittest.main()
