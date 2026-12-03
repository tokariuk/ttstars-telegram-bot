from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import logging
import struct
import time
import unicodedata
from typing import TYPE_CHECKING, Any, cast

from nacl.signing import SigningKey
from pytoniq_core.boc.cell import Cell
from ton_core import NetworkGlobalID, PrivateKey
from tonutils.clients import TonapiClient
from tonutils.contracts.wallet import WalletV4R2, WalletV5R1

from .models import (
    _FRAGMENT_DOMAIN,
    _MIN_NETWORK_FEE_NANO,
    _SEQNO_WAIT_SECONDS,
    FragmentWalletCredentials,
    WalletVersion,
)

if TYPE_CHECKING:
    from app.services.fragment_stars import FragmentStarsService

logger = logging.getLogger(__name__)


_WALLET_BY_VERSION: dict[WalletVersion, type[WalletV4R2] | type[WalletV5R1]] = {
    "V4R2": WalletV4R2,
    "V5R1": WalletV5R1,
}


def _wallet_class(service: FragmentStarsService) -> type[WalletV4R2] | type[WalletV5R1]:
    return _WALLET_BY_VERSION[service.wallet_version]


def _derive_wallet(service: FragmentStarsService, client: Any) -> tuple[Any, Any, Any]:
    if len(service.wallet_mnemonic) != 12:
        wallet, public, private, *_ = service._wallet_class().from_mnemonic(
            client=client,
            mnemonic=service.wallet_mnemonic,
        )
        return wallet, public, private
    phrase = unicodedata.normalize("NFKD", " ".join(service.wallet_mnemonic))
    seed = hashlib.pbkdf2_hmac("sha512", phrase.encode(), b"mnemonic", 2048)
    node = hmac.new(b"ed25519 seed", seed, hashlib.sha512).digest()
    # SLIP-0010: left half is key, right half is chain code.
    for index in (44, 607, 0):
        data = b"\x00" + node[:32] + (index | 0x80000000).to_bytes(4, "big")
        node = hmac.new(node[32:], data, hashlib.sha512).digest()
    private = PrivateKey(node[:32])
    wallet = service._wallet_class().from_private_key(client, private)
    return wallet, private.public_key, private


async def _get_wallet_account(service: FragmentStarsService) -> dict[str, str]:
    return (await service._get_wallet_credentials()).account


async def _get_wallet_credentials(service: FragmentStarsService) -> FragmentWalletCredentials:
    async with TonapiClient(NetworkGlobalID.MAINNET, api_key=service.wallet_api_key) as client:
        wallet: Any
        public_key: Any
        private_key: Any
        wallet, public_key, private_key = service._derive_wallet(client)
        state_init_boc = wallet.state_init.serialize().to_boc()

    account = {
        "address": wallet.address.to_str(False, False),
        "publicKey": public_key.as_hex,
        "chain": "-239",
        "walletStateInit": base64.b64encode(state_init_boc).decode("utf-8"),
    }
    return FragmentWalletCredentials(
        account=account,
        private_key_seed=private_key.as_bytes,
    )


async def _send_transaction(service: FragmentStarsService, payload: dict[str, Any]) -> str:  # noqa: C901
    message = service._extract_transaction_message(payload)
    tx_address = message.get("address")
    tx_amount = message.get("amount")
    tx_payload = message.get("payload")

    if not isinstance(tx_address, str) or not tx_address:
        raise RuntimeError("Fragment transaction address is missing.")
    if isinstance(tx_amount, int):
        amount = tx_amount
    elif isinstance(tx_amount, str) and tx_amount.isdigit():
        amount = int(tx_amount)
    else:
        raise RuntimeError("Fragment transaction amount is invalid.")
    if amount <= 0:
        raise RuntimeError("Fragment transaction amount must be positive.")
    if not isinstance(tx_payload, str) or not tx_payload:
        raise RuntimeError("Fragment transaction payload is missing.")

    comment = service._decode_payload(tx_payload)

    async with TonapiClient(NetworkGlobalID.MAINNET, api_key=service.wallet_api_key) as client:
        wallet: Any
        wallet, *_ = service._derive_wallet(client)
        await wallet.refresh()
        initial_seqno = int(await wallet.seqno())
        balance = int(wallet.balance)
        required_balance = amount + _MIN_NETWORK_FEE_NANO
        if balance < required_balance:
            raise RuntimeError("TON wallet balance is too low for Fragment payment transaction.")
        transfer_result = await wallet.transfer(
            destination=tx_address,
            amount=amount,
            body=comment,
        )
        # Best-effort confirmation wait.
        # If transfer already returned tx hash, we must not fail fulfillment due transient
        # TonAPI errors here because it can cause duplicate star delivery on retries.
        for _ in range(_SEQNO_WAIT_SECONDS):
            await asyncio.sleep(1)
            try:
                await wallet.refresh()
                if int(await wallet.seqno()) > initial_seqno:
                    break
            except Exception:
                continue

    tx_hash = transfer_result.normalized_hash
    if not isinstance(tx_hash, str) or not tx_hash:
        raise RuntimeError("Wallet transfer did not return transaction hash.")
    return tx_hash


def _decode_payload(payload: str) -> str:
    encoded_payload = payload.strip()
    if not encoded_payload:
        return ""

    encoded_payload += "=" * (-len(encoded_payload) % 4)
    decoded = base64.b64decode(encoded_payload)
    try:
        cell = Cell.one_from_boc(decoded)
        slice_ = cell.begin_parse()  # type: ignore[no-untyped-call]
        # For text comments Fragment returns BOC with 32-bit opcode + snake string.
        slice_.load_uint(32)
        return cast(str, slice_.load_snake_string()).strip()
    except Exception as error:
        raise RuntimeError("Fragment transaction payload is not a valid BOC comment.") from error


def _extract_transaction_message(payload: dict[str, Any]) -> dict[str, Any]:
    transaction = payload.get("transaction")
    if not isinstance(transaction, dict):
        raise RuntimeError("Fragment transaction payload is missing.")
    messages = transaction.get("messages")
    if not isinstance(messages, list) or not messages:
        raise RuntimeError("Fragment transaction messages are missing.")
    first_message = messages[0]
    if not isinstance(first_message, dict):
        raise RuntimeError("Fragment transaction message is malformed.")
    return first_message


def _requires_wallet_verification(payload: dict[str, Any]) -> bool:
    need_verify = payload.get("need_verify")
    if isinstance(need_verify, bool):
        return need_verify
    if isinstance(need_verify, int):
        return need_verify != 0
    if isinstance(need_verify, str):
        return need_verify.strip().lower() in {"1", "true", "yes"}
    return False


def _build_tonconnect_proof(
    *,
    account: dict[str, str],
    private_key_seed: bytes,
    payload: str,
) -> dict[str, Any]:
    address = account.get("address", "")
    workchain_raw, address_hash_hex = address.split(":", 1)
    workchain = int(workchain_raw)
    address_hash = bytes.fromhex(address_hash_hex)
    domain_bytes = _FRAGMENT_DOMAIN.encode("utf-8")
    timestamp = int(time.time())

    message = (
        b"ton-proof-item-v2/"
        + struct.pack(">i", workchain)
        + address_hash
        + struct.pack("<I", len(domain_bytes))
        + domain_bytes
        + struct.pack("<Q", timestamp)
        + payload.encode("utf-8")
    )
    digest = hashlib.sha256(message).digest()
    signature_payload = hashlib.sha256(b"\xff\xff" + b"ton-connect" + digest).digest()
    signature = SigningKey(private_key_seed).sign(signature_payload).signature

    return {
        "timestamp": timestamp,
        "domain": {
            "lengthBytes": len(domain_bytes),
            "value": _FRAGMENT_DOMAIN,
        },
        "signature": base64.b64encode(signature).decode("utf-8"),
        "payload": payload,
    }
