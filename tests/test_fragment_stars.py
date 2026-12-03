from __future__ import annotations

import base64
import hashlib
import json
import struct
import unittest
from typing import cast
from unittest.mock import AsyncMock, patch

import aiohttp
from nacl.signing import SigningKey
from pytoniq_core.boc import begin_cell

from app.services.fragment_stars import FragmentStarsService, FragmentWalletCredentials


class FragmentTonConnectProofTests(unittest.TestCase):
    def test_proof_signature_matches_tonconnect_message(self) -> None:
        seed = bytes(range(32))
        signing_key = SigningKey(seed)
        address_hash = bytes(range(32, 64))
        account = {
            "address": f"0:{address_hash.hex()}",
            "publicKey": signing_key.verify_key.encode().hex(),
            "chain": "-239",
            "walletStateInit": "state-init",
        }

        with patch("app.services.fragment_support.wallet.time.time", return_value=1_700_000_000):
            proof = FragmentStarsService._build_tonconnect_proof(
                account=account,
                private_key_seed=seed,
                payload="fragment-challenge",
            )

        domain = b"fragment.com"
        message = (
            b"ton-proof-item-v2/"
            + struct.pack(">i", 0)
            + address_hash
            + struct.pack("<I", len(domain))
            + domain
            + struct.pack("<Q", 1_700_000_000)
            + b"fragment-challenge"
        )
        digest = hashlib.sha256(message).digest()
        signed_digest = hashlib.sha256(b"\xff\xffton-connect" + digest).digest()
        signature = base64.b64decode(proof["signature"])

        signing_key.verify_key.verify(signed_digest, signature)
        self.assertEqual(proof["timestamp"], 1_700_000_000)
        self.assertEqual(proof["domain"], {"lengthBytes": 12, "value": "fragment.com"})
        self.assertEqual(proof["payload"], "fragment-challenge")


class FragmentTonConnectAuthTests(unittest.IsolatedAsyncioTestCase):
    async def test_existing_fragment_login_skips_proof_request(self) -> None:
        service = object.__new__(FragmentStarsService)
        session = cast(aiohttp.ClientSession, object())
        fetch_options = AsyncMock(return_value={"logged_in": True})
        fragment_request = AsyncMock()

        with (
            patch.object(service, "_fetch_wallet_init_options", fetch_options),
            patch.object(service, "_fragment_request", fragment_request),
        ):
            await service._ensure_tonconnect_auth(
                session=session,
                page_url="https://fragment.com/stars/buy",
                context_name="stars",
            )

        fetch_options.assert_awaited_once_with(
            session=session,
            page_url="https://fragment.com/stars/buy",
            context_name="stars",
        )
        fragment_request.assert_not_awaited()

    async def test_missing_login_submits_verified_proof(self) -> None:
        service = object.__new__(FragmentStarsService)
        session = cast(aiohttp.ClientSession, object())
        seed = bytes(range(32))
        account = {
            "address": f"0:{bytes(range(32, 64)).hex()}",
            "publicKey": SigningKey(seed).verify_key.encode().hex(),
            "chain": "-239",
            "walletStateInit": "state-init",
        }
        fetch_options = AsyncMock(return_value={"ton_proof": "fragment-challenge"})
        get_credentials = AsyncMock(
            return_value=FragmentWalletCredentials(
                account=account,
                private_key_seed=seed,
            )
        )
        resolve_hash = AsyncMock(return_value="fragment-hash")
        fragment_request = AsyncMock(return_value={"verified": True})

        with (
            patch.object(service, "_fetch_wallet_init_options", fetch_options),
            patch.object(service, "_get_wallet_credentials", get_credentials),
            patch.object(service, "_resolve_fragment_hash", resolve_hash),
            patch.object(service, "_fragment_request", fragment_request),
            patch("app.services.fragment_support.wallet.time.time", return_value=1_700_000_000),
        ):
            await service._ensure_tonconnect_auth(
                session=session,
                page_url="https://fragment.com/stars/buy",
                context_name="stars",
            )

        resolve_hash.assert_awaited_once_with(
            session=session,
            page_url="https://fragment.com/stars/buy",
            context_name="stars",
            use_configured_hash=False,
        )
        self.assertIsNotNone(fragment_request.await_args)
        assert fragment_request.await_args is not None
        request = fragment_request.await_args.kwargs
        self.assertEqual(request["fragment_hash"], "fragment-hash")
        self.assertEqual(request["method"], "checkTonProofAuth")
        self.assertEqual(request["data"]["method"], "checkTonProofAuth")
        self.assertEqual(json.loads(request["data"]["device"])["appName"], "Tonkeeper")
        self.assertEqual(request["data"]["account"], json.dumps(account))
        proof = json.loads(request["data"]["proof"])
        self.assertEqual(proof["payload"], "fragment-challenge")


class FragmentHelperTests(unittest.TestCase):
    def _service(
        self, *, cookies: str = "stel_ssid=a; stel_dt=b; stel_token=c; stel_ton_token=d"
    ) -> FragmentStarsService:
        return FragmentStarsService(
            cookies=cookies,
            fragment_hash=None,
            wallet_api_key="api-key",
            wallet_mnemonic=" ".join(["word"] * 24),
        )

    def test_to_form_value_serializes_tonconnect_fields(self) -> None:
        service = self._service()

        self.assertEqual(service._to_form_value(True), "1")
        self.assertEqual(service._to_form_value(False), "0")
        self.assertEqual(service._to_form_value(None), "")
        self.assertEqual(service._to_form_value(42), "42")
        self.assertEqual(service._to_form_value({"a": 1}), '{"a":1}')

    def test_requires_wallet_verification_variants(self) -> None:
        service = self._service()

        payloads: tuple[dict[str, object], ...] = (
            {"need_verify": True},
            {"need_verify": 1},
            {"need_verify": " YES "},
        )
        for payload in payloads:
            self.assertTrue(service._requires_wallet_verification(payload))
        rejected: tuple[dict[str, object], ...] = (
            {},
            {"need_verify": 0},
            {"need_verify": "no"},
            {"need_verify": None},
        )
        for payload in rejected:
            self.assertFalse(service._requires_wallet_verification(payload))

    def test_decode_payload_round_trips_fragment_comment(self) -> None:
        cell = begin_cell().store_uint(0, 32).store_snake_string("hello stars").end_cell()  # type: ignore[no-untyped-call]
        payload = base64.b64encode(cell.to_boc()).decode()

        self.assertEqual(self._service()._decode_payload(payload), "hello stars")

    def test_decode_payload_rejects_non_cell_payload(self) -> None:
        payload = base64.b64encode(b"garbage").decode()

        with self.assertRaises(RuntimeError):
            self._service()._decode_payload(payload)

    def test_parse_cookies_accepts_header_and_json(self) -> None:
        expected = {
            "stel_ssid": "a",
            "stel_dt": "b",
            "stel_token": "c",
            "stel_ton_token": "d",
        }
        header = "stel_ssid=a; stel_dt=b; stel_token=c; stel_ton_token=d"
        json_form = json.dumps(expected)

        self.assertEqual(self._service(cookies=header)._parse_cookies(), expected)
        self.assertEqual(self._service(cookies=json_form)._parse_cookies(), expected)

    def test_parse_cookies_rejects_missing_keys(self) -> None:
        with self.assertRaises(RuntimeError):
            self._service(cookies="stel_ssid=a")._parse_cookies()


if __name__ == "__main__":
    unittest.main()
