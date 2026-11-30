"""JSON helpers with explicit display, tag-escaping, and parsing policies."""

from __future__ import annotations

import json
from typing import Any


def display_json(value: Any) -> str:
    """Format a tool argument value concisely without forcing quotes on strings.

    Args:
        value: Arbitrary JSON-serializable argument value.

    Returns:
        Unquoted string as-is, or UTF-8 JSON representation for other types.
    """
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def tagged_json(data: Any) -> str:
    """Serialize ``data`` to JSON while escaping ``<`` to prevent tag injection.

    Args:
        data: JSON-serializable object to encode.

    Returns:
        JSON string with ``<`` escaped as ``\\u003c`` so literal tags inside
        arguments or metadata stay confined inside JSON content.
    """
    # Arguments can contain literal XML-like tags, which must stay inside JSON.
    return json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")


def json_or_text(text: str) -> Any:
    """Parse text as JSON when possible, else return it unchanged.

    Args:
        text: Text to decode without preprocessing.

    Returns:
        Decoded JSON value (number, boolean, object, array, null, or string)
        or the original string if ``text`` is not valid JSON.
    """
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text
