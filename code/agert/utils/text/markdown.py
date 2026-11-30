"""Build Markdown fences and tables, and find complete blocks in streamed text."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from markdown_it import MarkdownIt

if TYPE_CHECKING:
    from collections.abc import Sequence

_PARSER: MarkdownIt = MarkdownIt().enable(["table", "strikethrough"])


def split_stable(text: str) -> tuple[str, str]:
    """Split off completed top-level Markdown blocks from the trailing open block.

    Used during streaming so finished paragraphs, lists, headings, and fences
    can be rendered incrementally while keeping the last still-growing block
    in the live buffer.

    Args:
        text: Accumulated Markdown reply text buffered so far.

    Returns:
        Two-tuple ``(stable, rest)`` where ``stable`` contains all top-level
        blocks except the final one, or ``("", text)`` when fewer than two
        top-level blocks exist.
    """
    starts = [t.map[0] for t in _PARSER.parse(text) if t.level == 0 and t.map and t.nesting >= 0]
    if len(starts) < 2:
        return "", text
    lines = text.split("\n")
    return "\n".join(lines[: starts[-1]]), "\n".join(lines[starts[-1] :])


def code_fence(text: str, language: str = "") -> str:
    """Wrap ``text`` in a Markdown fenced code block safe against inner backticks.

    Args:
        text: Body placed inside the code fence.
        language: Optional syntax-highlighting info string after the opening
            backticks.

    Returns:
        Fenced Markdown block using more backticks than any run inside ``text``.
    """
    longest = max((len(run) for run in re.findall("`+", text)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}{language}\n{text}\n{fence}"


def markdown_table(rows: Sequence[Sequence[str]]) -> str:
    """Format rows of cell strings as a compact Markdown table.

    Normalizes embedded newlines into single spaces, escapes pipe characters,
    drops completely empty rows, and pads ragged rows to the widest column count.

    Args:
        rows: Two-dimensional sequence of cell strings where the first non-empty
            row becomes the table header.

    Returns:
        GitHub-flavored Markdown table string, or ``""`` when all rows are empty.
    """
    cleaned = [
        [
            cell.replace("\r\n", " ").replace("\r", " ").replace("\n", " ").replace("|", "\\|").strip()
            for cell in row
        ]
        for row in rows
    ]
    cleaned = [row for row in cleaned if any(cell for cell in row)]
    if not cleaned:
        return ""
    # Pad shorter rows so every row matches the header's column count.
    width = max(len(row) for row in cleaned)
    padded = [row + [""] * (width - len(row)) for row in cleaned]
    header = "| " + " | ".join(padded[0]) + " |"
    divider = "| " + " | ".join("---" for _ in range(width)) + " |"
    body = ["| " + " | ".join(row) + " |" for row in padded[1:]]
    return "\n".join([header, divider, *body])
