"""Display formatting for counts, durations, and control characters."""

from __future__ import annotations


def count(number: int) -> str:
    """Format a token or item count compactly using ``k`` suffixes at 1,000+.

    Args:
        number: Non-negative integer quantity to format.

    Returns:
        Compact count string such as ``"420"`` or ``"12.3k"``.
    """
    return f"{number / 1000:.1f}k" if number >= 1000 else str(number)


def duration(seconds: float) -> str:
    """Format an elapsed duration in seconds or minutes and seconds.

    Args:
        seconds: Elapsed duration in seconds.

    Returns:
        Human-readable string (tenths of a second below 10s, integer seconds or
        ``Xm Ys`` thereafter).
    """
    if seconds < 10:
        return f"{seconds:.1f}s"
    minutes, seconds = divmod(int(seconds), 60)
    return f"{minutes}m {seconds}s" if minutes else f"{seconds}s"


def visible_controls(text: str) -> str:
    """Escape invisible or bidirectional control characters in ``text``.

    Preserves printable characters, newlines, and tabs while converting other
    characters (such as Unicode bidi overrides or terminal escapes) into
    ``\\uXXXX`` / ``\\xXX`` sequences so they cannot spoof rendered text.

    Args:
        text: Input string to sanitize for display.

    Returns:
        String with non-printable control characters escaped.
    """
    return "".join(
        char if char.isprintable() or char in "\n\t" else char.encode("unicode_escape").decode()
        for char in text
    )
