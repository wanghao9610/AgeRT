"""URL formatting without credentials or request-specific details."""

from __future__ import annotations

from urllib.parse import urlsplit, urlunsplit


def url_origin(url: str) -> str:
    """Return the scheme and host of ``url`` without credentials, path, or query.

    Args:
        url: Raw URL that may embed credentials or tokens.

    Returns:
        Origin string ``"<scheme>://<host>"``, or ``"***"`` if ``url`` cannot
        be parsed cleanly.
    """
    if not isinstance(url, str):
        return "***"
    try:
        parts = urlsplit(url)
        host = parts.hostname
        port = parts.port
    except ValueError:
        return "***"
    if not parts.scheme or not host:
        return "***"
    netloc = f"[{host}]" if ":" in host else host
    if port is not None:
        netloc = f"{netloc}:{port}"
    return urlunsplit((parts.scheme, netloc, "", "", ""))
