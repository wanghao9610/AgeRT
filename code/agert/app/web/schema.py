"""Data schemas and keybinding metadata for the AgeRT web interface.

Defines immutable payloads serialized over WebSocket between ``agert.app.web``
and the browser client: ``SHORTCUTS`` for ``/help`` and ``?`` hints, ``Entry``
for rendered transcript items, and ``Pending`` for interactive prompts.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from agert.app import schema

# Keyboard and prefix shortcuts advertised to browser clients via the initial
# chat payload and displayed in the /help / ? reference.
SHORTCUTS: tuple[tuple[str, str], ...] = (
    ("enter", "send; while the agent works, send next"),
    ("!", "run a shell command and show its output to the agent"),
    ("@", "complete a file path or attach media and documents"),
    ("shift+enter, alt+enter, ctrl+j, \\ enter", "new line"),
    ("up, down", "earlier prompts of the chat"),
    ("esc", "interrupt"),
    ("shift+tab", "permissions: ask, accept edits, approve all"),
    ("ctrl+o", "unfold or fold thoughts and tool output"),
)


@dataclass(frozen=True)
class Entry:
    """Immutable rendered transcript entry displayed in a browser chat log.

    Attributes:
        id: Monotonically increasing per-chat entry identifier used for DOM
            keying and history truncation (``cut`` events).
        kind: Entry presentation kind and CSS class modifier (for example
            ``"user"``, ``"assistant"``, ``"more"``, ``"thought"``,
            ``"call warn"``, ``"call good"``, ``"call bad"``, ``"notice"``,
            ``"rows"``, ``"chart"``, ``"source"``, or ``"end"``).
        html: Server-rendered and escaped HTML body for the entry.
        text: Optional raw Markdown or prompt text preserved for client-side
            clipboard copying and prompt recall.
        at: Index in ``session.messages`` associated with this entry when it
            belongs to a model-visible turn, or ``None`` for UI-only notices.
    """

    id: int
    # Entry look/CSS class: user, assistant, more, thought, call*, notice, rows, chart, source, or end.
    kind: str
    html: str
    # Raw Markdown or prompt text behind the entry, used for copying and history recall.
    text: str = ""
    # Session message index bound to this entry; None when independent of session history.
    at: int | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize the entry into the JSON-compatible WebSocket payload.

        Excludes the internal ``at`` session index used only for server-side
        history truncation.

        Returns:
            Dictionary with ``id``, ``kind``, ``html``, and ``text`` keys.
        """
        return {"id": self.id, "kind": self.kind, "html": self.html, "text": self.text}


@dataclass(frozen=True, kw_only=True)
class Pending(schema.Pending):
    """Web-specific pending approval or choice prompt extending ``schema.Pending``.

    Attributes:
        id: Unique per-chat request identifier matched against incoming browser
            ``answer`` events to ignore stale or duplicate replies.
        title: Short summary heading shown at the top of the prompt card.
        html: Optional escaped HTML body (for example a file diff or command
            preview) describing what the pending action will do.
        question: Optional question line rendered above the selectable options
            (inherited from ``schema.Pending``).
        options: Ordered option labels presented to the user (inherited from
            ``schema.Pending``).
        escape: Option index resolved when the user dismisses the prompt with
            Escape, or ``None`` (inherited from ``schema.Pending``).
        answer: Async future resolved with the selected option index or
            ``escape`` (inherited from ``schema.Pending``).
    """

    id: int
    title: str
    # Escaped HTML context describing the pending tool call or question.
    html: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Serialize client-facing fields into a JSON-compatible dictionary.

        Omits server-only fields (``escape`` and the ``answer`` future).

        Returns:
            Dictionary containing ``id``, ``title``, ``html``, ``question``, and
            ``options``.
        """
        names = ("id", "title", "html", "question", "options")
        return {name: getattr(self, name) for name in names}
