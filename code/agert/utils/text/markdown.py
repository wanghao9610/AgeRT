"""Build Markdown fences and find complete blocks in streamed text."""

from __future__ import annotations

import re

from markdown_it import MarkdownIt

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
