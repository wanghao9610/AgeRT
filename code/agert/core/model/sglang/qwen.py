"""Qwen model-family adapter for SGLang-served endpoints.

Registers the ``"sglang/qwen"`` model type in ``MODELS`` on top of
:class:`SGLangModel` and configures Qwen's chat-template thinking switch.
"""

from __future__ import annotations

from typing import ClassVar

from agert.core.registry import MODELS

from .base import SGLangModel


@MODELS.register("sglang/qwen")
class SGLangQwenModel(SGLangModel):
    """Qwen on SGLang. Server flags:

    Qwen2.5 and Qwen3: ``--tool-call-parser qwen``.
    Qwen3-Coder and Qwen3.5: ``--tool-call-parser qwen3_coder``.
    Reasoning: ``--reasoning-parser qwen3`` (always-thinking checkpoints:
    ``qwen3-thinking``).

    Leave ``thinking`` unset for checkpoints without the switch (Coder, QwQ, Thinking).

    Attributes:
        thinking_key: Chat-template keyword argument controlling hybrid
            thinking mode on Qwen checkpoints that support switching.
    """

    # Hybrid Qwen3/Qwen3.5 templates gate thinking on ``enable_thinking``;
    # Coder, QwQ, and Thinking checkpoints reject or ignore the switch if set.
    thinking_key: ClassVar[str] = "enable_thinking"
