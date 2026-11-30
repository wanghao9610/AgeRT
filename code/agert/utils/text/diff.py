"""Contextual line differences shared by terminal and HTML renderers."""

from __future__ import annotations

from difflib import SequenceMatcher


def _split_nl(text: str) -> list[str]:
    """Split ``text`` strictly on ``"\\n"``, preserving trailing ``"\\n"`` characters."""
    if not text:
        return []
    parts = text.split("\n")
    lines = [f"{part}\n" for part in parts[:-1]]
    if parts[-1]:
        lines.append(parts[-1])
    return lines


def diff_lines(before: str, after: str) -> tuple[list[tuple[int | None, str, str]], int, int]:
    """Return numbered diff rows, added count, and removed count.

    Rows contain a one-based line number, a sign, and the original line text.
    Context uses the new line numbers; deletions use the old line numbers.
    Two unchanged lines surround each change, with ``(None, " ", "⋮")``
    separating hunks. Line endings are retained for missing-newline markers.

    Args:
        before: Original text before modification.
        after: Updated text after modification.

    Returns:
        Three-tuple ``(rows, added, removed)`` of diff lines and line-change counts.
    """
    a, b = _split_nl(before), _split_nl(after)
    rows: list[tuple[int | None, str, str]] = []
    added, removed = 0, 0
    for group in SequenceMatcher(None, a, b, autojunk=False).get_grouped_opcodes(2):
        if rows:
            rows.append((None, " ", "⋮"))
        for tag, i1, i2, j1, j2 in group:
            if tag == "equal":
                rows += [(j + 1, " ", b[j]) for j in range(j1, j2)]
                continue
            rows += [(i + 1, "-", a[i]) for i in range(i1, i2)]
            rows += [(j + 1, "+", b[j]) for j in range(j1, j2)]
            removed += i2 - i1
            added += j2 - j1
    return rows, added, removed
