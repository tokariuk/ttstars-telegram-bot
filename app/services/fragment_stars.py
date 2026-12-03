from __future__ import annotations

import logging
from typing import Any, cast

import aiohttp
from tonutils.contracts.wallet import WalletV4R2, WalletV5R1

from app.services.fragment_support import actions as fragment_actions
from app.services.fragment_support import api as fragment_api
from app.services.fragment_support import wallet as fragment_wallet
from app.services.fragment_support.models import (
    _ALLOWED_PREMIUM_MONTHS,
    _FRAGMENT_PREMIUM_PAGE,
    _FRAGMENT_STARS_PAGE,
    _MIN_STARS_AMOUNT,
    FragmentPurchaseResult,
    FragmentRecipient,
    FragmentWalletCredentials,
    WalletVersion,
)
from app.services.fragment_support.wallet import _WALLET_BY_VERSION

logger = logging.getLogger(__name__)

__all__ = [
    "FragmentPurchaseResult",
    "FragmentRecipient",
    "FragmentStarsService",
    "FragmentWalletCredentials",
    "WalletVersion",
]


class FragmentStarsService:
    def __init__(
        self,
        *,
        cookies: str | None,
        fragment_hash: str | None,
        wallet_api_key: str | None,
        wallet_mnemonic: str | None,
        wallet_version: WalletVersion | str | None = None,
    ) -> None:
        self.cookies_raw = (cookies or "").strip()
        self.fragment_hash = (fragment_hash or "").strip()
        self.wallet_api_key = (wallet_api_key or "").strip()
        self.wallet_mnemonic_raw = (wallet_mnemonic or "").strip()

        raw_wallet_version = (wallet_version or "V5R1").strip().upper()
        self.wallet_version: WalletVersion
        if raw_wallet_version in _WALLET_BY_VERSION:
            self.wallet_version = cast(WalletVersion, raw_wallet_version)
        else:
            self.wallet_version = "V5R1"

    @property
    def configured(self) -> bool:
        return (
            bool(self.cookies_raw)
            and bool(self.wallet_api_key)
            and len(self.wallet_mnemonic) >= 12
        )

    @property
    def wallet_mnemonic(self) -> list[str]:
        words = self.wallet_mnemonic_raw.replace(",", " ").split()
        return [word.strip() for word in words if word.strip()]

    async def buy_stars(  # noqa: C901
        self,
        *,
        recipient_username: str,
        stars_count: int,
    ) -> FragmentPurchaseResult:
        if not self.configured:
            raise RuntimeError("Fragment service is not configured.")
        if stars_count < _MIN_STARS_AMOUNT:
            raise RuntimeError(f"Invalid stars count. Minimal amount is {_MIN_STARS_AMOUNT}.")

        username = recipient_username.lstrip("@")
        if not username:
            raise RuntimeError("Recipient username is invalid.")

        cookies = self._parse_cookies()
        account = await self._get_wallet_account()

        async with aiohttp.ClientSession(cookies=cookies) as session:
            await self._ensure_tonconnect_auth(
                session=session,
                page_url=_FRAGMENT_STARS_PAGE,
                context_name="stars",
            )
            for attempt in range(2):
                fragment_hash = await self._resolve_fragment_hash(
                    session=session,
                    page_url=_FRAGMENT_STARS_PAGE,
                    context_name="stars",
                    use_configured_hash=(attempt == 0),
                )
                if attempt == 1:
                    try:
                        await self._link_wallet(
                            session=session,
                            fragment_hash=fragment_hash,
                            account=account,
                        )
                    except Exception:
                        logger.warning(
                            "Fragment stars pre-link attempt failed before retry.",
                            exc_info=True,
                        )
                try:
                    recipient = await self._search_recipient(
                        session=session,
                        fragment_hash=fragment_hash,
                        username=username,
                    )
                    req_id = await self._init_buy_stars_request(
                        session=session,
                        fragment_hash=fragment_hash,
                        recipient=recipient.address,
                        stars_count=stars_count,
                    )
                    transaction = await self._get_buy_stars_link(
                        session=session,
                        fragment_hash=fragment_hash,
                        account=account,
                        req_id=req_id,
                        show_sender=True,
                    )
                    if self._requires_wallet_verification(transaction):
                        linked = await self._link_wallet(
                            session=session,
                            fragment_hash=fragment_hash,
                            account=account,
                        )
                        if not linked:
                            raise RuntimeError("Failed to link TON wallet in Fragment session.")

                        transaction = await self._get_buy_stars_link(
                            session=session,
                            fragment_hash=fragment_hash,
                            account=account,
                            req_id=req_id,
                            show_sender=True,
                        )
                    tx_hash = await self._send_transaction(transaction)
                    await self._confirm_fragment_transaction(
                        session=session,
                        fragment_hash=fragment_hash,
                        payload=transaction,
                        headers=self._headers_for_stars(),
                    )
                    return FragmentPurchaseResult(tx_hash=tx_hash, recipient=recipient)
                except RuntimeError as error:
                    if attempt == 0 and self._is_fragment_access_denied(error):
                        logger.warning(
                            (
                                "Fragment stars purchase got access denial, "
                                "retrying with refreshed hash."
                            )
                        )
                        continue
                    raise

        raise RuntimeError("Fragment stars purchase failed after retry.")

    async def buy_premium(  # noqa: C901
        self,
        *,
        recipient_username: str,
        months: int,
    ) -> FragmentPurchaseResult:
        if not self.configured:
            raise RuntimeError("Fragment service is not configured.")
        if months not in _ALLOWED_PREMIUM_MONTHS:
            raise RuntimeError("Invalid premium period. Allowed: 3, 6, 12 months.")

        username = recipient_username.lstrip("@")
        if not username:
            raise RuntimeError("Recipient username is invalid.")

        cookies = self._parse_cookies()
        account = await self._get_wallet_account()

        async with aiohttp.ClientSession(cookies=cookies) as session:
            await self._ensure_tonconnect_auth(
                session=session,
                page_url=_FRAGMENT_PREMIUM_PAGE,
                context_name="premium",
            )
            for attempt in range(2):
                fragment_hash = await self._resolve_fragment_hash(
                    session=session,
                    page_url=_FRAGMENT_PREMIUM_PAGE,
                    context_name="premium",
                    use_configured_hash=(attempt == 0),
                )
                if attempt == 1:
                    try:
                        await self._link_wallet(
                            session=session,
                            fragment_hash=fragment_hash,
                            account=account,
                        )
                    except Exception:
                        logger.warning(
                            "Fragment premium pre-link attempt failed before retry.",
                            exc_info=True,
                        )
                try:
                    recipient = await self._search_premium_recipient(
                        session=session,
                        fragment_hash=fragment_hash,
                        username=username,
                        months=months,
                    )
                    req_id = await self._init_buy_premium_request(
                        session=session,
                        fragment_hash=fragment_hash,
                        recipient=recipient.address,
                        months=months,
                    )
                    transaction = await self._get_buy_premium_link(
                        session=session,
                        fragment_hash=fragment_hash,
                        account=account,
                        req_id=req_id,
                        show_sender=True,
                    )
                    if self._requires_wallet_verification(transaction):
                        linked = await self._link_wallet(
                            session=session,
                            fragment_hash=fragment_hash,
                            account=account,
                        )
                        if not linked:
                            raise RuntimeError("Failed to link TON wallet in Fragment session.")

                        transaction = await self._get_buy_premium_link(
                            session=session,
                            fragment_hash=fragment_hash,
                            account=account,
                            req_id=req_id,
                            show_sender=True,
                        )
                    tx_hash = await self._send_transaction(transaction)
                    await self._confirm_fragment_transaction(
                        session=session,
                        fragment_hash=fragment_hash,
                        payload=transaction,
                        headers=self._headers_for_premium(),
                    )
                    return FragmentPurchaseResult(tx_hash=tx_hash, recipient=recipient)
                except RuntimeError as error:
                    if attempt == 0 and self._is_fragment_access_denied(error):
                        logger.warning(
                            (
                                "Fragment premium purchase got access denial, "
                                "retrying with refreshed hash."
                            )
                        )
                        continue
                    raise

        raise RuntimeError("Fragment premium purchase failed after retry.")

    async def _resolve_fragment_hash(
        self,
        *,
        session: aiohttp.ClientSession,
        page_url: str,
        context_name: str,
        use_configured_hash: bool,
    ) -> str:
        return await fragment_api._resolve_fragment_hash(
            self,
            session=session,
            page_url=page_url,
            context_name=context_name,
            use_configured_hash=use_configured_hash,
        )

    @staticmethod
    def _is_fragment_access_denied(error: RuntimeError) -> bool:
        return fragment_api._is_fragment_access_denied(error=error)

    def _fragment_api_url(self, fragment_hash: str) -> str:
        return fragment_api._fragment_api_url(self, fragment_hash=fragment_hash)

    def _headers_for_stars(self) -> dict[str, str]:
        return fragment_api._headers_for_stars(self)

    def _headers_for_premium(self) -> dict[str, str]:
        return fragment_api._headers_for_premium(self)

    def _headers_for_page(self, *, page_url: str) -> dict[str, str]:
        return fragment_api._headers_for_page(self, page_url=page_url)

    def _headers_for_hash_page(self) -> dict[str, str]:
        return fragment_api._headers_for_hash_page(self)

    async def _fetch_fragment_hash(
        self,
        *,
        session: aiohttp.ClientSession,
        page_url: str = _FRAGMENT_STARS_PAGE,
        context_name: str = "stars",
    ) -> str:
        return await fragment_api._fetch_fragment_hash(
            self, session=session, page_url=page_url, context_name=context_name
        )

    async def _fragment_request(
        self,
        *,
        session: aiohttp.ClientSession,
        fragment_hash: str,
        method: str,
        data: dict[str, str],
        headers: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        return await fragment_api._fragment_request(
            self,
            session=session,
            fragment_hash=fragment_hash,
            method=method,
            data=data,
            headers=headers,
        )

    async def _parse_response_json(
        self,
        *,
        response: aiohttp.ClientResponse,
        method: str,
    ) -> dict[str, Any]:
        return await fragment_api._parse_response_json(self, response=response, method=method)

    async def _search_recipient(
        self,
        *,
        session: aiohttp.ClientSession,
        fragment_hash: str,
        username: str,
    ) -> FragmentRecipient:
        return await fragment_api._search_recipient(
            self, session=session, fragment_hash=fragment_hash, username=username
        )

    async def _init_buy_stars_request(
        self,
        *,
        session: aiohttp.ClientSession,
        fragment_hash: str,
        recipient: str,
        stars_count: int,
    ) -> str:
        return await fragment_api._init_buy_stars_request(
            self,
            session=session,
            fragment_hash=fragment_hash,
            recipient=recipient,
            stars_count=stars_count,
        )

    async def _get_buy_stars_link(
        self,
        *,
        session: aiohttp.ClientSession,
        fragment_hash: str,
        account: dict[str, str],
        req_id: str,
        show_sender: bool,
    ) -> dict[str, Any]:
        return await fragment_api._get_buy_stars_link(
            self,
            session=session,
            fragment_hash=fragment_hash,
            account=account,
            req_id=req_id,
            show_sender=show_sender,
        )

    async def _search_premium_recipient(
        self,
        *,
        session: aiohttp.ClientSession,
        fragment_hash: str,
        username: str,
        months: int,
    ) -> FragmentRecipient:
        return await fragment_api._search_premium_recipient(
            self, session=session, fragment_hash=fragment_hash, username=username, months=months
        )

    async def _init_buy_premium_request(
        self,
        *,
        session: aiohttp.ClientSession,
        fragment_hash: str,
        recipient: str,
        months: int,
    ) -> str:
        return await fragment_api._init_buy_premium_request(
            self, session=session, fragment_hash=fragment_hash, recipient=recipient, months=months
        )

    @staticmethod
    def _extract_req_id(
        *,
        payload: dict[str, Any],
        request_name: str,
    ) -> str:
        return fragment_api._extract_req_id(payload=payload, request_name=request_name)

    async def _get_buy_premium_link(
        self,
        *,
        session: aiohttp.ClientSession,
        fragment_hash: str,
        account: dict[str, str],
        req_id: str,
        show_sender: bool,
    ) -> dict[str, Any]:
        return await fragment_api._get_buy_premium_link(
            self,
            session=session,
            fragment_hash=fragment_hash,
            account=account,
            req_id=req_id,
            show_sender=show_sender,
        )

    async def _link_wallet(
        self,
        *,
        session: aiohttp.ClientSession,
        fragment_hash: str,
        account: dict[str, str],
    ) -> bool:
        return await fragment_actions._link_wallet(
            self, session=session, fragment_hash=fragment_hash, account=account
        )

    async def _confirm_fragment_transaction(
        self,
        *,
        session: aiohttp.ClientSession,
        fragment_hash: str,
        payload: dict[str, Any],
        headers: dict[str, str],
    ) -> None:
        return await fragment_actions._confirm_fragment_transaction(
            self, session=session, fragment_hash=fragment_hash, payload=payload, headers=headers
        )

    @staticmethod
    def _to_form_value(value: Any) -> str:
        return fragment_actions._to_form_value(value=value)

    def _wallet_class(self) -> type[WalletV4R2] | type[WalletV5R1]:
        return fragment_wallet._wallet_class(self)

    def _derive_wallet(self, client: Any) -> tuple[Any, Any, Any]:
        return fragment_wallet._derive_wallet(self, client=client)

    async def _get_wallet_account(self) -> dict[str, str]:
        return await fragment_wallet._get_wallet_account(self)

    async def _get_wallet_credentials(self) -> FragmentWalletCredentials:
        return await fragment_wallet._get_wallet_credentials(self)

    async def _ensure_tonconnect_auth(
        self,
        *,
        session: aiohttp.ClientSession,
        page_url: str,
        context_name: str,
    ) -> None:
        return await fragment_actions._ensure_tonconnect_auth(
            self, session=session, page_url=page_url, context_name=context_name
        )

    async def _fetch_wallet_init_options(
        self,
        *,
        session: aiohttp.ClientSession,
        page_url: str,
        context_name: str,
    ) -> dict[str, Any]:
        return await fragment_api._fetch_wallet_init_options(
            self, session=session, page_url=page_url, context_name=context_name
        )

    @staticmethod
    def _build_tonconnect_proof(
        *,
        account: dict[str, str],
        private_key_seed: bytes,
        payload: str,
    ) -> dict[str, Any]:
        return fragment_wallet._build_tonconnect_proof(
            account=account, private_key_seed=private_key_seed, payload=payload
        )

    @staticmethod
    def _extract_transaction_message(payload: dict[str, Any]) -> dict[str, Any]:
        return fragment_wallet._extract_transaction_message(payload=payload)

    @staticmethod
    def _decode_payload(payload: str) -> str:
        return fragment_wallet._decode_payload(payload=payload)

    @staticmethod
    def _requires_wallet_verification(payload: dict[str, Any]) -> bool:
        return fragment_wallet._requires_wallet_verification(payload=payload)

    def _parse_cookies(self) -> dict[str, str]:
        return fragment_api._parse_cookies(self)

    async def _send_transaction(self, payload: dict[str, Any]) -> str:  # noqa: C901
        return await fragment_wallet._send_transaction(self, payload=payload)
