"""URL formatting, data-URL encoding, and scheme classification."""

from __future__ import annotations

import base64
from urllib.parse import urlparse, urlsplit, urlunsplit

# URL schemes treated as remote/inline references rather than workspace paths.
_REMOTE_SCHEMES: frozenset[str] = frozenset({"http", "https", "ftp", "ftps", "data", "file"})


def data_url(data: bytes, mime: str) -> str:
    """Encode raw ``data`` and ``mime`` as a base64 ``data:`` URL.

    Args:
        data: Raw binary payload to base64-encode.
        mime: MIME media type embedded in the URL header.

    Returns:
        RFC 2397 ``data:<mime>;base64,<payload>`` string.
    """
    encoded = base64.b64encode(data).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def is_remote_url(value: str) -> bool:
    """Return ``True`` if ``value`` uses an external or inline URL scheme.

    Args:
        value: Candidate path or URI string.

    Returns:
        ``True`` when the parsed scheme is in ``_REMOTE_SCHEMES``, else
        ``False``.
    """
    if not isinstance(value, str):
        return False
    cleaned = value.strip()
    try:
        scheme = urlparse(cleaned).scheme
    except ValueError:
        scheme = cleaned.partition(":")[0] if ":" in cleaned else ""
    return scheme.lower() in _REMOTE_SCHEMES


def url_origin(url: str) -> str:
    """Return the scheme and host of ``url`` without credentials, path, or query.

    Args:
        url: Raw URL that may embed credentials or tokens.

    Returns:
        Origin string ``"<scheme>://<host>[:<port>]"``, or ``"***"`` if ``url``
        cannot be parsed cleanly.
    """
    if not isinstance(url, str):
        return "***"
    raw = url.strip()
    try:
        parts = urlsplit(raw)
        host = parts.hostname
        port = parts.port
    except ValueError:
        return "***"
    if not parts.scheme or not host or any(ch.isspace() or ord(ch) < 32 for ch in host):
        return "***"
    if "@" not in parts.netloc and not parts.path and ("@" in parts.query or "@" in parts.fragment):
        return "***"
    netloc = f"[{host}]" if ":" in host else host
    if port is not None:
        netloc = f"{netloc}:{port}"
    return urlunsplit((parts.scheme, netloc, "", "", ""))
