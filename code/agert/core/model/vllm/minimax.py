"""MiniMax model-family adapter for vLLM-served endpoints.

Registers the ``"vllm/minimax"`` model type in ``MODELS`` on top of
:class:`VLLMModel` and maps boolean ``thinking`` flags to MiniMax's string
chat-template mode values.
"""

from __future__ import annotations

from typing import ClassVar

from agert.core.registry import MODELS

from .base import VLLMModel


@MODELS.register("vllm/minimax")
class VLLMMiniMaxModel(VLLMModel):
    """MiniMax on vLLM. Server flags:

    M2: ``--tool-call-parser minimax_m2 --reasoning-parser minimax_m2``; M3:
    ``minimax_m3`` for both.

    Leave ``thinking`` unset for M2, which always reasons.

    Attributes:
        thinking_key: Chat-template keyword argument specifying MiniMax's
            thinking mode.
        thinking_values: String mode values corresponding to ``(False, True)``
            for ``CompatModel``'s boolean ``thinking`` argument.
    """

    # MiniMax templates expect string mode labels rather than a boolean.
    thinking_key: ClassVar[str] = "thinking_mode"
    thinking_values: ClassVar[tuple[str, str]] = ("disabled", "enabled")
