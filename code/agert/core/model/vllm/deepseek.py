"""DeepSeek model-family adapter for vLLM-served endpoints.

Registers the ``"vllm/deepseek"`` model type in ``MODELS`` on top of
:class:`VLLMModel` and configures DeepSeek's chat-template reasoning toggle.
"""

from __future__ import annotations

from typing import ClassVar

from agert.core.registry import MODELS

from .base import VLLMModel


@MODELS.register("vllm/deepseek")
class VLLMDeepSeekModel(VLLMModel):
    """DeepSeek on vLLM. Server flags:

    V3-0324 and R1-0528: ``--tool-call-parser deepseek_v3``; V3.1, V3.2, V4, V4.1:
    ``deepseek_v31``, ``deepseek_v32``, ``deepseek_v4``, ``deepseek_v41``.
    Reasoning: ``--reasoning-parser deepseek_r1`` for R1, ``deepseek_v3`` for V3.1,
    ``deepseek_v4`` and ``deepseek_v41`` for V4 and V4.1.

    Leave ``thinking`` unset for R1, which always reasons.

    Attributes:
        thinking_key: Chat-template keyword argument controlling DeepSeek
            hybrid thinking mode when ``thinking`` is specified.
    """

    # Hybrid DeepSeek checkpoints (such as V3.1+) expect ``thinking`` inside
    # ``chat_template_kwargs`` rather than ``enable_thinking``.
    thinking_key: ClassVar[str] = "thinking"
