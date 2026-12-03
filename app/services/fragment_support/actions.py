from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING, Any

import aiohttp

from .models import _DEVICE

if TYPE_CHECKING:
    from app.services.fragment_stars import FragmentStarsService

logger = logging.getLogger(__name__)


async def _ensure_tonconnect_auth(
    service: FragmentStarsService,
    *,
    session: aiohttp.ClientSession,
    page_url: str,
    context_name: str,
) -> None:
    options = await service._fetch_wallet_init_options(
        session=session,
        page_url=page_url,
        context_name=context_name,
    )
    if options.get("logged_in") is True:
        return

    proof_payload = options.get("ton_proof")
    if not isinstance(proof_payload, str) or not proof_payload.strip():
        raise RuntimeError(f"Fragment {context_name} TonConnect proof is missing.")

    credentials = await service._get_wallet_credentials()
    proof = service._build_tonconnect_proof(
        account=credentials.account,
        private_key_seed=credentials.private_key_seed,
        payload=proof_payload,
    )
    fragment_hash = await service._resolve_fragment_hash(
        session=session,
        page_url=page_url,
        context_name=context_name,
        use_configured_hash=False,
    )
    result = await service._fragment_request(
        session=session,
        fragment_hash=fragment_hash,
        method="checkTonProofAuth",
        data={
            "account": json.dumps(credentials.account),
            "device": _DEVICE,
            "proof": json.dumps(proof),
            "method": "checkTonProofAuth",
        },
        headers=service._headers_for_page(page_url=page_url),
    )
    if result.get("verified") is not True:
        error_text = result.get("error")
        if isinstance(error_text, str) and error_text.strip():
            raise RuntimeError(
                f"Fragment {context_name} TonConnect proof failed: {error_text.strip()}."
            )
        raise RuntimeError(f"Fragment {context_name} TonConnect proof was not verified.")


async def _link_wallet(
    service: FragmentStarsService,
    *,
    session: aiohttp.ClientSession,
    fragment_hash: str,
    account: dict[str, str],
) -> bool:
    payload = await service._fragment_request(
        session=session,
        fragment_hash=fragment_hash,
        method="linkWallet",
        data={
            "account": json.dumps(account),
            "device": _DEVICE,
            "method": "linkWallet",
        },
    )
    if payload.get("ok"):
        return True

    if isinstance(payload.get("transaction"), dict):
        try:
            await service._send_transaction(payload)
            return True
        except RuntimeError:
            return False
    return False


async def _confirm_fragment_transaction(
    service: FragmentStarsService,
    *,
    session: aiohttp.ClientSession,
    fragment_hash: str,
    payload: dict[str, Any],
    headers: dict[str, str],
) -> None:
    confirm_method_raw = payload.get("confirm_method")
    if not isinstance(confirm_method_raw, str):
        return
    confirm_method = confirm_method_raw.strip()
    if not confirm_method:
        return

    confirm_params = payload.get("confirm_params")
    if not isinstance(confirm_params, dict):
        return

    data: dict[str, str] = {"method": confirm_method}
    for key, value in confirm_params.items():
        normalized_key = str(key).strip()
        if not normalized_key:
            continue
        data[normalized_key] = service._to_form_value(value)

    try:
        response = await service._fragment_request(
            session=session,
            fragment_hash=fragment_hash,
            method=confirm_method,
            data=data,
            headers=headers,
        )
    except Exception:
        logger.warning(
            "Fragment confirmation request failed for method %s.",
            confirm_method,
            exc_info=True,
        )
        return

    ok = response.get("ok")
    if ok is False:
        logger.warning(
            "Fragment confirmation returned non-ok response for method %s: %s",
            confirm_method,
            response,
        )


def _to_form_value(value: Any) -> str:
    if isinstance(value, bool):
        return str(int(value))
    if value is None:
        return ""
    if isinstance(value, (int, float, str)):
        return str(value)
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)
