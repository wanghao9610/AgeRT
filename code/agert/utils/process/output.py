"""Command output recognition and character-limited stream formatting."""

from __future__ import annotations

import re

# Matches the structured output format emitted by command-execution tools.
COMMAND_RESULT: re.Pattern[str] = re.compile(
    r"stdout:\n(.*)\nstderr:\n(.*)\nexit code: (-?\d+)", re.DOTALL
)


def clip_output(text: str, max_chars: int | None) -> str:
    """Truncate already-captured text to at most ``max_chars`` characters.

    Args:
        text: Complete captured output string.
        max_chars: Maximum number of characters to keep, or ``None`` to return
            ``text`` unchanged.

    Returns:
        ``text`` unchanged when within ``max_chars`` (or ``max_chars`` is
        ``None``), otherwise the prefix followed by the omitted character count.
    """
    if max_chars is None:
        return text
    max_chars = max(0, max_chars)
    return _truncated(text[:max_chars], len(text) - max_chars)


def _truncated(text: str, omitted: int) -> str:
    """Append a standardized truncation notice when characters were omitted.

    Args:
        text: Retained output prefix.
        omitted: Number of characters discarded after ``text``.

    Returns:
        ``text`` alone if ``omitted <= 0``, or ``text`` followed by the
        omitted-character marker line.
    """
    if omitted <= 0:
        return text
    return f"{text}\n[truncated: {omitted} more characters]"
