from __future__ import annotations

import hashlib
import secrets
import time
from dataclasses import dataclass
from datetime import datetime, timedelta

from redis.asyncio import Redis

from app.utils import mjson
from app.utils.key_builder import build_key
from app.utils.time import datetime_now

_SESSION_PREFIX = "miniapp_session"
_TOKEN_BYTES = 32
_MIN_TTL_SECONDS = 60
_DEFAULT_MAX_TTL_SECONDS = 30 * 24 * 60 * 60


@dataclass(frozen=True, slots=True)
class IssuedSession:
    token: str
    expires_in: int
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class ResolvedSession:
    user_id: int
    expires_at: datetime


def _session_key(token: str) -> str:
    token_digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
    return build_key(_SESSION_PREFIX, token_digest)


def _legacy_session_key(token: str) -> str:
    """Pre-hashing key format; kept only to migrate live sessions."""

    return build_key(_SESSION_PREFIX, token)


def _safe_ttl(ttl_seconds: int) -> int:
    return max(_MIN_TTL_SECONDS, int(ttl_seconds))


def _decode_session_payload(value: str | bytes) -> tuple[int, int | None] | None:
    try:
        payload = mjson.decode(value if isinstance(value, bytes) else value.encode())
    except Exception:
        return None
    if not isinstance(payload, dict):
        return None
    raw_issued_at = payload.get("issued_at")
    issued_at = int(raw_issued_at) if isinstance(raw_issued_at, int) else None
    user_id = payload.get("user_id")
    if isinstance(user_id, int) and user_id > 0:
        return user_id, issued_at
    if isinstance(user_id, str) and user_id.isdigit():
        parsed = int(user_id)
        return (parsed, issued_at) if parsed > 0 else None
    return None


async def issue_session(*, redis: Redis, user_id: int, ttl_seconds: int) -> IssuedSession:
    token = secrets.token_urlsafe(_TOKEN_BYTES)
    ttl = _safe_ttl(ttl_seconds)
    payload = {"user_id": user_id, "issued_at": int(time.time())}
    await redis.set(_session_key(token), mjson.encode(payload), ex=ttl)
    return IssuedSession(
        token=token,
        expires_in=ttl,
        expires_at=datetime_now() + timedelta(seconds=ttl),
    )


async def resolve_session(
    *,
    redis: Redis,
    token: str,
    ttl_seconds: int,
    max_ttl_seconds: int = _DEFAULT_MAX_TTL_SECONDS,
) -> ResolvedSession | None:
    key = _session_key(token)
    value = await redis.get(key)
    if value is None:
        legacy_key = _legacy_session_key(token)
        legacy_value = await redis.get(legacy_key)
        if legacy_value is not None:
            await redis.set(key, legacy_value, ex=_safe_ttl(ttl_seconds))
            await redis.delete(legacy_key)
        value = legacy_value
    if value is None:
        return None
    decoded = _decode_session_payload(value)
    if decoded is None:
        await redis.delete(key)
        return None
    user_id, issued_at = decoded
    # Sliding TTL must not make a stolen token immortal: enforce an absolute cap
    # measured from issuance.
    max_ttl = max(_MIN_TTL_SECONDS, int(max_ttl_seconds))
    now = int(time.time())
    if issued_at is None or issued_at > now + 60 or now - issued_at > max_ttl:
        await redis.delete(key)
        return None
    ttl = _safe_ttl(ttl_seconds)
    await redis.expire(key, ttl)  # sliding expiration
    return ResolvedSession(user_id=user_id, expires_at=datetime_now() + timedelta(seconds=ttl))


async def revoke_session(*, redis: Redis, token: str) -> None:
    await redis.delete(_session_key(token))
    await redis.delete(_legacy_session_key(token))
