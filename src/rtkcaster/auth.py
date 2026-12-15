from __future__ import annotations

import base64
import hmac


def basic_auth_ok(
    header: str | None,
    username: str,
    password: str,
) -> bool:
    """Validate an HTTP Basic Authorization header."""
    if not header or not header.startswith("Basic "):
        return False

    try:
        decoded = base64.b64decode(
            header[6:],
            validate=True,
        ).decode("utf-8")
        got_user, got_password = decoded.split(":", 1)
    except Exception:
        return False

    return (
        hmac.compare_digest(got_user, username)
        and hmac.compare_digest(got_password, password)
    )


def basic_auth_header(username: str, password: str) -> str:
    raw = f"{username}:{password}".encode("utf-8")
    token = base64.b64encode(raw).decode("ascii")
    return f"Basic {token}"
