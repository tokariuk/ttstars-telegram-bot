from __future__ import annotations

import unittest

from pydantic import SecretStr

from app.models.config.env.telegram import TelegramConfig


def _config(secret: str) -> TelegramConfig:
    return TelegramConfig(
        bot_token=SecretStr("bot-token"),
        locales=["en"],
        drop_pending_updates=False,
        use_webhook=True,
        reset_webhook=False,
        webhook_path="/telegram",
        webhook_secret=SecretStr(secret),
    )


class TelegramWebhookSecretConfigTests(unittest.TestCase):
    def test_secret_is_stripped_for_both_registration_and_verification(self) -> None:
        config = _config("  s3cret  ")

        self.assertEqual(config.webhook_secret.get_secret_value(), "s3cret")

    def test_blank_secret_stays_blank(self) -> None:
        config = _config("   ")

        self.assertEqual(config.webhook_secret.get_secret_value(), "")


if __name__ == "__main__":
    unittest.main()
