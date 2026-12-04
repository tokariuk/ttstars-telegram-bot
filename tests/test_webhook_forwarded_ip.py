from __future__ import annotations

import unittest

from fastapi import HTTPException
from starlette.requests import Request

from app.endpoints.webhook_ip import (
    parse_trusted_sources,
    resolve_source_ip,
    validate_source_or_raise,
)


def _request(*, forwarded_for: str | None) -> Request:
    headers = []
    if forwarded_for is not None:
        headers.append((b"x-forwarded-for", forwarded_for.encode("utf-8")))
    return Request(
        {
            "type": "http",
            "headers": headers,
            "client": ("10.0.0.9", 12345),
        }
    )


class ForwardedIpResolutionTests(unittest.TestCase):
    def test_rightmost_hop_is_used(self) -> None:
        request = _request(forwarded_for="203.0.113.7, 198.51.100.1")

        self.assertEqual(
            resolve_source_ip(request=request, trust_forwarded_ip=True),
            "198.51.100.1",
        )

    def test_single_value_is_used(self) -> None:
        request = _request(forwarded_for="198.51.100.1")

        self.assertEqual(
            resolve_source_ip(request=request, trust_forwarded_ip=True),
            "198.51.100.1",
        )

    def test_socket_address_is_used_when_not_trusting_headers(self) -> None:
        request = _request(forwarded_for="203.0.113.7")

        self.assertEqual(
            resolve_source_ip(request=request, trust_forwarded_ip=False),
            "10.0.0.9",
        )


class TrustedSourceValidationTests(unittest.TestCase):
    def test_empty_allowlist_skips_the_check(self) -> None:
        validate_source_or_raise(
            request=_request(forwarded_for=None),
            trusted_sources=(),
            trust_forwarded_ip=False,
        )

    def test_matching_rightmost_hop_passes(self) -> None:
        validate_source_or_raise(
            request=_request(forwarded_for="203.0.113.7, 198.51.100.1"),
            trusted_sources=parse_trusted_sources("198.51.100.0/24"),
            trust_forwarded_ip=True,
        )

    def test_untrusted_source_is_rejected(self) -> None:
        with self.assertRaises(HTTPException) as raised:
            validate_source_or_raise(
                request=_request(forwarded_for="203.0.113.7, 10.0.0.9"),
                trusted_sources=parse_trusted_sources("198.51.100.0/24"),
                trust_forwarded_ip=True,
            )

        self.assertEqual(raised.exception.status_code, 403)

    def test_forged_leftmost_entry_is_ignored(self) -> None:
        with self.assertRaises(HTTPException) as raised:
            validate_source_or_raise(
                request=_request(forwarded_for="198.51.100.1, 203.0.113.7"),
                trusted_sources=parse_trusted_sources("198.51.100.1"),
                trust_forwarded_ip=True,
            )

        self.assertEqual(raised.exception.status_code, 403)

    def test_invalid_entry_fails_fast(self) -> None:
        with self.assertRaises(ValueError):
            parse_trusted_sources("999.1.1.1")


if __name__ == "__main__":
    unittest.main()
