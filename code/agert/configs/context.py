"""Context-window management configurations for model calls.

Defines declarative policies controlling which subset or compressed form of
conversation history is forwarded to the model on each turn: full history,
a bounded sliding window, or LLM-generated summaries of older messages.
"""

from __future__ import annotations

from dataclasses import dataclass

from agert.core.config import Config


@dataclass(kw_only=True)
class FullContextConfig(Config):
    """Context strategy that sends the entire conversation history every turn.

    Attributes:
        type: Registry key identifying the full-context policy (``"full"``).
    """

    type: str = "full"


@dataclass(kw_only=True)
class WindowContextConfig(Config):
    """Context strategy keeping the initial user message and recent messages.

    Attributes:
        type: Registry key identifying the sliding-window policy (``"window"``).
        max_messages: Maximum number of messages forwarded per model call; the
            latest tool-call/result exchange is kept intact even if it exceeds
            this count.
    """

    type: str = "window"
    # Maximum messages sent per call; the latest tool exchange is never split.
    max_messages: int


@dataclass(kw_only=True)
class CompactContextConfig(Config):
    """Context strategy that summarizes older messages using the session model.

    Attributes:
        type: Registry key identifying the compaction policy (``"compact"``).
        max_tokens: Estimated token threshold (excluding system prompt and tool
            schemas) above which older history is compacted into a summary.
        keep: Number of most recent messages preserved verbatim; may expand
            automatically so an in-progress tool exchange is not split.
        instruction: Optional custom prompt instructing the model how to write
            the summary; ``None`` uses the built-in summarization prompt.
        bytes_per_token: Heuristic divisor converting UTF-8 message JSON byte
            length into estimated tokens; smaller values trigger compaction
            earlier.
    """

    type: str = "compact"
    # Estimated history token threshold triggering summarization; excludes system
    # prompt and tool definitions, so leave headroom below the model context limit.
    max_tokens: int
    # Recent messages kept verbatim; expands when needed to keep a tool exchange whole.
    keep: int
    # Custom summarization prompt; None selects the built-in prompt.
    instruction: str | None = None
    # UTF-8 JSON bytes counted per estimated token; lower values summarize earlier.
    bytes_per_token: float = 3.0
