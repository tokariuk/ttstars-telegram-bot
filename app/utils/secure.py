from __future__ import annotations

import secrets


def secure_equals(left: str, right: str) -> bool:
    """Constant-time comparison that never raises on malformed input."""

    if not isinstance(left, str) or not isinstance(right, str):
        return False
    try:
        return secrets.compare_digest(left.encode("utf-8"), right.encode("utf-8"))
    except TypeError, UnicodeEncodeError:
        return False
