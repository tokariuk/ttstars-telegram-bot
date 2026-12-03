from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Literal

WalletVersion = Literal["V4R2", "V5R1"]
_FRAGMENT_STARS_PAGE: str = "https://fragment.com/stars/buy"
_FRAGMENT_PREMIUM_PAGE: str = "https://fragment.com/premium/gift"
_FRAGMENT_API_URL: str = "https://fragment.com/api"
_FRAGMENT_DOMAIN: str = "fragment.com"
_HASH_RE = re.compile(r"(?:https://fragment\.com)?/api\?hash=([a-f0-9]+)")
_WALLET_INIT_RE = re.compile(r"Wallet\.init\((.*?)\);", re.S)
_MIN_STARS_AMOUNT = 50
_ALLOWED_PREMIUM_MONTHS: set[int] = {3, 6, 12}
_FRAGMENT_PAYMENT_METHOD = "ton"
_MIN_NETWORK_FEE_NANO = 50_000_000  # 0.05 TON safety reserve for fees
_SEQNO_WAIT_SECONDS = 45
_REQUIRED_COOKIE_KEYS: tuple[str, ...] = (
    "stel_ssid",
    "stel_dt",
    "stel_token",
    "stel_ton_token",
)
_BASE_HEADERS: dict[str, str] = {
    "accept": "application/json, text/javascript, */*; q=0.01",
    "accept-language": "en-US,en;q=0.9,uk;q=0.8,ru;q=0.7",
    "content-type": "application/x-www-form-urlencoded; charset=UTF-8",
    "origin": "https://fragment.com",
    "priority": "u=1, i",
    "sec-fetch-dest": "empty",
    "sec-fetch-mode": "cors",
    "sec-fetch-site": "same-origin",
    "user-agent": (
        "Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) "
        "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.5 "
        "Mobile/15E148 Safari/604.1"
    ),
    "x-requested-with": "XMLHttpRequest",
}
_DEVICE: str = json.dumps(
    {
        "platform": "iphone",
        "appName": "Tonkeeper",
        "appVersion": "5.5.2",
        "maxProtocolVersion": 2,
        "features": [
            "SendTransaction",
            {"name": "SendTransaction", "maxMessages": 255},
            {"name": "SignData", "types": ["text", "binary", "cell"]},
        ],
    }
)


@dataclass(frozen=True, slots=True)
class FragmentRecipient:
    name: str
    address: str


@dataclass(frozen=True, slots=True)
class FragmentPurchaseResult:
    tx_hash: str
    recipient: FragmentRecipient


@dataclass(frozen=True, slots=True)
class FragmentWalletCredentials:
    account: dict[str, str]
    private_key_seed: bytes
