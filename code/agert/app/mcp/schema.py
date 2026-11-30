"""Data schemas for MCP server session state and structured tool replies."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field

from pydantic import BaseModel, Field

from agert.app.sdk import Client


@dataclass
class Chat:
    """Pooled MCP conversation state wrapping a single ``Client`` session.

    Attributes:
        client: Open SDK ``Client`` driving the underlying agent session.
        lock: Per-chat mutex serializing concurrent ``agert_reply`` calls on
            the same session.
        refused: Name of the tool most recently denied by the non-interactive
            permission policy, used to format human-readable refusal reasons.
    """

    client: Client
    # Serializes concurrent tool requests targeting the same session.
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    # Tracks the last refused tool name so stop reasons explain what was blocked.
    refused: str = ""


class Reply(BaseModel):
    """Structured tool response returned to MCP callers by ``agert`` and ``agert_reply``.

    Attributes:
        session_id: Identifier passed to ``agert_reply`` to continue this
            conversation in subsequent tool calls.
        text: Final assistant reply text produced during the turn.
        stop: Explanation when the agent terminated early (for example via a
            hook or permission refusal), or an empty string on normal completion.
    """

    session_id: str = Field(description="Goes to agert_reply to go on with the session.")
    text: str = Field(description="The last reply of the agent.")
    stop: str = Field(description="Why the agent stopped early; empty if it finished.")
