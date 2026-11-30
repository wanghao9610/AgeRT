"""CLI-specific UI schemas extending ``agert.app.schema``.

Defines the keyboard shortcut reference table (``SHORTCUTS``), the rich
renderable ``Pending`` prompt payload used by ``Screen``, and the ``Item``
entry representing completion rows under the input prompt. Re-exports
``Change`` from ``agert.app.schema`` for convenience within ``agert.app.cli``.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from rich.console import RenderableType

from agert.app import schema
from agert.app.schema import Change

__all__ = ["SHORTCUTS", "Change", "Item", "Pending"]

# Ordered (key_binding, description) pairs shown by ``?`` and ``/help``.
SHORTCUTS: tuple[tuple[str, str], ...] = (
    ("enter", "send; while the agent works, send next"),
    ("!", "run a shell command and show its output to the agent"),
    ("@", "complete a file path or attach media and documents"),
    ("ctrl+j, alt+enter, \\ enter", "new line"),
    ("esc, ctrl+c", "interrupt"),
    ("shift+tab", "permissions: ask, accept edits, approve all"),
    ("ctrl+o", "full tool approval details or conversation transcript"),
    ("ctrl+d", "exit"),
)


@dataclass(frozen=True, kw_only=True)
class Pending(schema.Pending):
    """Terminal-specific pending prompt carrying a lazy ``rich`` body builder.

    Inherits ``question``, ``options``, ``escape``, and ``answer`` from
    ``agert.app.schema.Pending``.

    Attributes:
        body: Callable receiving an optional line limit (or ``None`` when
            opened in full-screen ``Ctrl+O`` review) and returning a ``rich``
            renderable describing the request or question.
        review: Whether ``Ctrl+O`` should open the uncapped ``body(None)``
            renderable in a pager instead of the full conversation transcript.
    """

    # Accepts a line cap for inline display or None when opened in full review.
    body: Callable[[int | None], RenderableType]
    review: bool = False


@dataclass(frozen=True)
class Item:
    """Single autocomplete suggestion row displayed beneath the prompt.

    Attributes:
        label: Primary text shown in the left column (command usage or path).
        text: Secondary description shown in the right column.
        value: Insertion token replacing the active ``/command`` or ``@path``.
    """

    label: str
    text: str
    # Text inserted into the buffer to complete the active token.
    value: str
