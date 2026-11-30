"""Qwen model-family adapter for vLLM-served endpoints.

Registers the ``"vllm/qwen"`` model type in ``MODELS`` on top of
:class:`VLLMModel` and configures Qwen's chat-template thinking switch.
"""

from __future__ import annotations

from typing import ClassVar

from agert.core.registry import MODELS

from .base import VLLMModel


@MODELS.register("vllm/qwen")
class VLLMQwenModel(VLLMModel):
    """Qwen on vLLM. Server flags:

    Qwen2.5 and Qwen3: ``--tool-call-parser hermes``.
    Qwen3-Coder and Qwen3.5: ``--tool-call-parser qwen3_xml``.
    Reasoning: ``--reasoning-parser qwen3`` (QwQ: ``deepseek_r1``).

    Leave ``thinking`` unset for checkpoints without the switch (Coder, QwQ, Thinking).

    Attributes:
        thinking_key: Chat-template keyword argument controlling hybrid
            thinking mode on Qwen checkpoints that support switching.
    """

    # Hybrid Qwen3/Qwen3.5 templates gate thinking on ``enable_thinking``;
    # Coder, QwQ, and Thinking checkpoints reject or ignore the switch if set.
    thinking_key: ClassVar[str] = "enable_thinking"
