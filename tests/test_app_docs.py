from __future__ import annotations

import unittest
from types import SimpleNamespace
from typing import Any, cast

from app.models.config.env.server import ServerConfig
from app.runners.app import fastapi_kwargs


def _config(*, docs_enabled: bool) -> Any:
    return cast(Any, SimpleNamespace(server=SimpleNamespace(docs_enabled=docs_enabled)))


class FastApiDocsTests(unittest.TestCase):
    def test_docs_are_disabled_by_default(self) -> None:
        self.assertEqual(
            fastapi_kwargs(_config(docs_enabled=False)),
            {"docs_url": None, "redoc_url": None, "openapi_url": None},
        )

    def test_docs_can_be_enabled_explicitly(self) -> None:
        self.assertEqual(fastapi_kwargs(_config(docs_enabled=True)), {})

    def test_server_config_defaults_to_docs_disabled(self) -> None:
        config = ServerConfig(port=8080, host="0.0.0.0", url="https://example.test")

        self.assertFalse(config.docs_enabled)


if __name__ == "__main__":
    unittest.main()
