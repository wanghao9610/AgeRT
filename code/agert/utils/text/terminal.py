"""Rich terminal segment helpers independent of the application theme."""

from __future__ import annotations

from collections.abc import Iterable

from rich.segment import Segment


def strip_padding(line: Iterable[Segment]) -> list[Segment]:
    """Drop trailing unstyled padding spaces added by Rich line rendering.

    Args:
        line: Sequence of Rich ``Segment`` objects representing one rendered line.

    Returns:
        Trimmed list of segments with background-colored spans preserved intact.
    """
    line = list(line)
    # Stop stripping as soon as a segment carries an explicit background color
    # (for example user message blocks or diff highlights).
    while line and not line[-1].is_control and not (line[-1].style and line[-1].style.bgcolor):
        text = line[-1].text.rstrip(" ")
        if text:
            line[-1] = Segment(text, line[-1].style, line[-1].control)
            break
        line.pop()
    return line
