from __future__ import annotations

import json
import logging
import time
from typing import TYPE_CHECKING, Any

import aiohttp

from .models import (
    _BASE_HEADERS,
    _DEVICE,
    _FRAGMENT_API_URL,
    _FRAGMENT_PAYMENT_METHOD,
    _FRAGMENT_PREMIUM_PAGE,
    _FRAGMENT_STARS_PAGE,
    _HASH_RE,
    _REQUIRED_COOKIE_KEYS,
    _WALLET_INIT_RE,
    FragmentRecipient,
)

if TYPE_CHECKING:
    from app.services.fragment_stars import FragmentStarsService

logger = logging.getLogger(__name__)


async def _resolve_fragment_hash(
    service: FragmentStarsService,
    *,
    session: aiohttp.ClientSession,
    page_url: str,
    context_name: str,
    use_configured_hash: bool,
) -> str:
    if use_configured_hash:
        configured_hash = service.fragment_hash.strip()
        if configured_hash:
            return configured_hash
    return await service._fetch_fragment_hash(
        session=session,
        page_url=page_url,
        context_name=context_name,
    )


def _is_fragment_access_denied(error: RuntimeError) -> bool:
    text = str(error).strip().lower()
    if not text:
        return False
    return "access denied" in text


def _fragment_api_url(service: FragmentStarsService, fragment_hash: str) -> str:
    return f"{_FRAGMENT_API_URL}?hash={fragment_hash}"


def _headers_for_stars(service: FragmentStarsService) -> dict[str, str]:
    return {
        **_BASE_HEADERS,
        "referer": _FRAGMENT_STARS_PAGE,
        "x-aj-referer": _FRAGMENT_STARS_PAGE,
    }


def _headers_for_premium(service: FragmentStarsService) -> dict[str, str]:
    return {
        **_BASE_HEADERS,
        "referer": _FRAGMENT_PREMIUM_PAGE,
        "x-aj-referer": _FRAGMENT_PREMIUM_PAGE,
    }


def _headers_for_page(service: FragmentStarsService, *, page_url: str) -> dict[str, str]:
    if page_url == _FRAGMENT_PREMIUM_PAGE:
        return service._headers_for_premium()
    return service._headers_for_stars()


def _headers_for_hash_page(service: FragmentStarsService) -> dict[str, str]:
    headers = {
        key: value
        for key, value in _BASE_HEADERS.items()
        if key not in {"accept", "content-type", "x-requested-with"}
    }
    headers.update(
        {
            "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "referer": "https://fragment.com/",
            "sec-fetch-dest": "document",
            "sec-fetch-mode": "navigate",
            "upgrade-insecure-requests": "1",
        }
    )
    return headers


async def _fetch_fragment_hash(
    service: FragmentStarsService,
    *,
    session: aiohttp.ClientSession,
    page_url: str = _FRAGMENT_STARS_PAGE,
    context_name: str = "stars",
) -> str:
    async with session.get(
        page_url,
        headers=service._headers_for_hash_page(),
    ) as response:
        if response.status != 200:
            raise RuntimeError(
                f"Failed to fetch Fragment {context_name} page: HTTP {response.status}."
            )
        page_source = await response.text()

    match = _HASH_RE.search(page_source)
    if match is None:
        raise RuntimeError(f"Failed to parse Fragment hash from {context_name} page.")
    return match.group(1)


async def _fragment_request(
    service: FragmentStarsService,
    *,
    session: aiohttp.ClientSession,
    fragment_hash: str,
    method: str,
    data: dict[str, str],
    headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    async with session.post(
        service._fragment_api_url(fragment_hash=fragment_hash),
        headers=headers if headers is not None else service._headers_for_stars(),
        data=data,
    ) as response:
        response.raise_for_status()
        return await service._parse_response_json(response=response, method=method)


async def _parse_response_json(
    service: FragmentStarsService,
    *,
    response: aiohttp.ClientResponse,
    method: str,
) -> dict[str, Any]:
    try:
        payload = await response.json(content_type=None)
    except Exception as error:
        raise RuntimeError(f"Fragment returned unreadable JSON for method '{method}'.") from error
    if not isinstance(payload, dict):
        raise RuntimeError(f"Fragment returned invalid payload for method '{method}'.")
    return payload


async def _search_recipient(
    service: FragmentStarsService,
    *,
    session: aiohttp.ClientSession,
    fragment_hash: str,
    username: str,
) -> FragmentRecipient:
    payload = await service._fragment_request(
        session=session,
        fragment_hash=fragment_hash,
        method="searchStarsRecipient",
        data={
            "query": username,
            "quantity": "",
            "method": "searchStarsRecipient",
        },
        headers=service._headers_for_stars(),
    )
    found = payload.get("found")
    if not isinstance(found, dict):
        raise RuntimeError("Recipient not found on Fragment.")
    name = found.get("name")
    recipient_address = found.get("recipient")
    if not isinstance(name, str) or not name:
        raise RuntimeError("Recipient not found on Fragment.")
    if not isinstance(recipient_address, str) or not recipient_address:
        raise RuntimeError("Fragment recipient address is missing.")
    return FragmentRecipient(name=name, address=recipient_address)


async def _init_buy_stars_request(
    service: FragmentStarsService,
    *,
    session: aiohttp.ClientSession,
    fragment_hash: str,
    recipient: str,
    stars_count: int,
) -> str:
    payload = await service._fragment_request(
        session=session,
        fragment_hash=fragment_hash,
        method="initBuyStarsRequest",
        data={
            "recipient": recipient,
            "quantity": str(stars_count),
            "payment_method": _FRAGMENT_PAYMENT_METHOD,
            "method": "initBuyStarsRequest",
        },
        headers=service._headers_for_stars(),
    )
    return service._extract_req_id(
        payload=payload,
        request_name="initBuyStarsRequest",
    )


async def _get_buy_stars_link(
    service: FragmentStarsService,
    *,
    session: aiohttp.ClientSession,
    fragment_hash: str,
    account: dict[str, str],
    req_id: str,
    show_sender: bool,
) -> dict[str, Any]:
    return await service._fragment_request(
        session=session,
        fragment_hash=fragment_hash,
        method="getBuyStarsLink",
        data={
            "account": json.dumps(account),
            "device": _DEVICE,
            "transaction": "1",
            "id": req_id,
            "show_sender": str(int(show_sender)),
            "method": "getBuyStarsLink",
        },
        headers=service._headers_for_stars(),
    )


async def _search_premium_recipient(
    service: FragmentStarsService,
    *,
    session: aiohttp.ClientSession,
    fragment_hash: str,
    username: str,
    months: int,
) -> FragmentRecipient:
    payload = await service._fragment_request(
        session=session,
        fragment_hash=fragment_hash,
        method="searchPremiumGiftRecipient",
        data={
            "query": username,
            "months": str(months),
            "method": "searchPremiumGiftRecipient",
        },
        headers=service._headers_for_premium(),
    )
    found = payload.get("found")
    if not isinstance(found, dict):
        raise RuntimeError("Recipient not found on Fragment.")
    name = found.get("name")
    recipient_address = found.get("recipient")
    if not isinstance(name, str) or not name:
        raise RuntimeError("Recipient not found on Fragment.")
    if not isinstance(recipient_address, str) or not recipient_address:
        raise RuntimeError("Fragment recipient address is missing.")
    return FragmentRecipient(name=name, address=recipient_address)


async def _init_buy_premium_request(
    service: FragmentStarsService,
    *,
    session: aiohttp.ClientSession,
    fragment_hash: str,
    recipient: str,
    months: int,
) -> str:
    await service._fragment_request(
        session=session,
        fragment_hash=fragment_hash,
        method="updatePremiumState",
        data={
            "mode": "new",
            "lv": "false",
            "dh": str(int(time.time())),
            "method": "updatePremiumState",
        },
        headers=service._headers_for_premium(),
    )
    payload = await service._fragment_request(
        session=session,
        fragment_hash=fragment_hash,
        method="initGiftPremiumRequest",
        data={
            "recipient": recipient,
            "months": str(months),
            "payment_method": _FRAGMENT_PAYMENT_METHOD,
            "method": "initGiftPremiumRequest",
        },
        headers=service._headers_for_premium(),
    )
    return service._extract_req_id(
        payload=payload,
        request_name="initGiftPremiumRequest",
    )


def _extract_req_id(
    *,
    payload: dict[str, Any],
    request_name: str,
) -> str:
    req_id = payload.get("req_id")
    if isinstance(req_id, str) and req_id.strip():
        return req_id

    message_parts: list[str] = []
    error_text = payload.get("error")
    if isinstance(error_text, str) and error_text.strip():
        message_parts.append(error_text.strip())
    message_text = payload.get("message")
    if isinstance(message_text, str) and message_text.strip():
        message_parts.append(message_text.strip())
    description_text = payload.get("description")
    if isinstance(description_text, str) and description_text.strip():
        message_parts.append(description_text.strip())

    if message_parts:
        details = " | ".join(message_parts)
        raise RuntimeError(f"Fragment {request_name} failed: {details}")
    raise RuntimeError(f"Fragment {request_name} did not return req_id.")


async def _get_buy_premium_link(
    service: FragmentStarsService,
    *,
    session: aiohttp.ClientSession,
    fragment_hash: str,
    account: dict[str, str],
    req_id: str,
    show_sender: bool,
) -> dict[str, Any]:
    return await service._fragment_request(
        session=session,
        fragment_hash=fragment_hash,
        method="getGiftPremiumLink",
        data={
            "account": json.dumps(account),
            "device": _DEVICE,
            "transaction": "1",
            "id": req_id,
            "show_sender": str(int(show_sender)),
            "method": "getGiftPremiumLink",
        },
        headers=service._headers_for_premium(),
    )


async def _fetch_wallet_init_options(
    service: FragmentStarsService,
    *,
    session: aiohttp.ClientSession,
    page_url: str,
    context_name: str,
) -> dict[str, Any]:
    async with session.get(
        page_url,
        headers=service._headers_for_hash_page(),
    ) as response:
        if response.status != 200:
            raise RuntimeError(
                f"Failed to fetch Fragment {context_name} page: HTTP {response.status}."
            )
        page_source = await response.text()

    match = _WALLET_INIT_RE.search(page_source)
    if match is None:
        raise RuntimeError(f"Failed to parse Fragment {context_name} wallet init options.")
    try:
        options = json.loads(match.group(1))
    except Exception as error:
        raise RuntimeError(f"Fragment {context_name} wallet init options are invalid.") from error
    if not isinstance(options, dict):
        raise RuntimeError(f"Fragment {context_name} wallet init options are invalid.")
    return options


def _parse_cookies(service: FragmentStarsService) -> dict[str, str]:
    raw = service.cookies_raw.strip()
    if not raw:
        raise RuntimeError("Fragment cookies are missing.")

    cookies: dict[str, str]
    if raw.startswith("{"):
        try:
            loaded = json.loads(raw)
        except Exception as error:
            raise RuntimeError("Fragment cookies JSON is invalid.") from error
        if not isinstance(loaded, dict):
            raise RuntimeError("Fragment cookies JSON must be an object.")
        cookies = {
            str(key).strip(): str(value).strip()
            for key, value in loaded.items()
            if str(key).strip() and str(value).strip()
        }
    else:
        cookies = {}
        for pair in raw.split(";"):
            token = pair.strip()
            if not token or "=" not in token:
                continue
            key, value = token.split("=", 1)
            normalized_key = key.strip()
            normalized_value = value.strip()
            if normalized_key and normalized_value:
                cookies[normalized_key] = normalized_value

    missing_keys = [key for key in _REQUIRED_COOKIE_KEYS if not cookies.get(key)]
    if missing_keys:
        raise RuntimeError(
            "Fragment cookies are missing required keys: " + ", ".join(missing_keys) + "."
        )
    return cookies
