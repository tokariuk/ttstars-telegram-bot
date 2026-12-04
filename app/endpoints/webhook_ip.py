from __future__ import annotations

import logging
from ipaddress import IPv4Address, IPv4Network, IPv6Address, IPv6Network, ip_address, ip_network

from fastapi import HTTPException, Request, status

logger = logging.getLogger(__name__)

IPAddressOrNetwork = IPv4Address | IPv6Address | IPv4Network | IPv6Network


def parse_trusted_sources(raw: str | None) -> tuple[IPAddressOrNetwork, ...]:
    if raw is None:
        return ()

    parsed: list[IPAddressOrNetwork] = []
    for token in raw.replace(";", ",").split(","):
        value = token.strip()
        if not value:
            continue
        try:
            source = ip_network(value, strict=False) if "/" in value else ip_address(value)
            parsed.append(source)
        except ValueError as error:
            # Fail fast: a typo must not silently disable the allowlist.
            raise ValueError(f"Invalid webhook trusted source: {value!r}") from error
    return tuple(parsed)


def resolve_source_ip(*, request: Request, trust_forwarded_ip: bool) -> str | None:
    if trust_forwarded_ip:
        x_forwarded_for = request.headers.get("x-forwarded-for")
        if x_forwarded_for:
            # The rightmost entry is the hop appended by our own reverse proxy;
            # everything to its left is attacker-controlled.
            last = x_forwarded_for.rsplit(",", 1)[-1].strip()
            if last:
                return last
    if request.client is not None:
        return request.client.host
    return None


def is_source_allowed(
    *,
    source_ip: str | None,
    trusted: tuple[IPAddressOrNetwork, ...],
) -> bool:
    if source_ip is None:
        return False
    try:
        source = ip_address(source_ip)
    except ValueError:
        return False

    for candidate in trusted:
        if isinstance(candidate, (IPv4Address, IPv6Address)):
            if source == candidate:
                return True
            continue
        if source.version != candidate.version:
            continue
        if source in candidate:
            return True
    return False


def validate_source_or_raise(
    *,
    request: Request,
    trusted_sources: tuple[IPAddressOrNetwork, ...],
    trust_forwarded_ip: bool,
) -> None:
    if not trusted_sources:
        return
    source_ip = resolve_source_ip(request=request, trust_forwarded_ip=trust_forwarded_ip)
    if is_source_allowed(source_ip=source_ip, trusted=trusted_sources):
        return
    logger.warning("Webhook rejected: source IP is not trusted (%s)", source_ip)
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Forbidden.",
    )
