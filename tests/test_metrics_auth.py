from __future__ import annotations

import unittest
from types import SimpleNamespace
from typing import Any, cast

from fastapi import HTTPException
from pydantic import SecretStr
from starlette.requests import Request

from app.endpoints.metrics import require_metrics_token, router


def _request(*, token: SecretStr | None) -> Request:
    config = SimpleNamespace(server=SimpleNamespace(metrics_api_key=token))
    app = SimpleNamespace(state=SimpleNamespace(config=config))
    return Request({"type": "http", "app": app, "headers": []})


class MetricsTokenTests(unittest.IsolatedAsyncioTestCase):
    async def test_unconfigured_endpoint_is_hidden(self) -> None:
        for secret in (None, SecretStr(""), SecretStr("   ")):
            with self.subTest(secret=secret):
                with self.assertRaises(HTTPException) as raised:
                    await require_metrics_token(_request(token=secret), x_metrics_token=None)
                self.assertEqual(raised.exception.status_code, 404)

    async def test_missing_or_wrong_token_is_rejected(self) -> None:
        for provided in (None, "", "wrong"):
            with self.subTest(provided=provided):
                with self.assertRaises(HTTPException) as raised:
                    await require_metrics_token(
                        _request(token=SecretStr("right-token")),
                        x_metrics_token=provided,
                    )
                self.assertEqual(raised.exception.status_code, 401)

    async def test_correct_token_is_accepted(self) -> None:
        await require_metrics_token(
            _request(token=SecretStr("right-token")),
            x_metrics_token="right-token",
        )


class MetricsRouteWiringTests(unittest.TestCase):
    def _dependencies(self, path: str) -> list[Any]:
        route = next(route for route in router.routes if getattr(route, "path", None) == path)
        dependant = cast(Any, route).dependant
        return [dependency.call for dependency in dependant.dependencies]

    def test_stats_route_requires_token(self) -> None:
        self.assertIn(
            require_metrics_token,
            self._dependencies("/api/metrics/stats"),
        )

    def test_pricing_route_stays_public(self) -> None:
        self.assertNotIn(
            require_metrics_token,
            self._dependencies("/api/metrics/pricing/star"),
        )


if __name__ == "__main__":
    unittest.main()
