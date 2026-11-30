"""Kimi model-family adapter for vLLM-served endpoints.

Registers the ``"vllm/kimi"`` model type in ``MODELS`` on top of
:class:`VLLMModel` and configures Kimi's chat-template thinking switch.
"""

from __future__ import annotations

from typing import ClassVar

from agert.core.registry import MODELS

from .base import VLLMModel


@MODELS.register("vllm/kimi")
class VLLMKimiModel(VLLMModel):
    """Kimi on vLLM. Server flags:

    K2: ``--tool-call-parser kimi_k2 --reasoning-parser kimi_k2``; K3: ``kimi_k3``
    for both.

    Leave ``thinking`` unset for K2-Thinking, which always reasons.

    Attributes:
        thinking_key: Chat-template keyword argument toggling Kimi thinking
            mode on checkpoints that support switching.
    """

    # Kimi templates that support a toggle read ``thinking`` from
    # ``chat_template_kwargs``; always-thinking models omit ``thinking``.
    thinking_key: ClassVar[str] = "thinking"
