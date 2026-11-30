"""DeepSeek model-family adapter for SGLang-served endpoints.

Registers the ``"sglang/deepseek"`` model type in ``MODELS`` on top of
:class:`SGLangModel` and configures DeepSeek's chat-template reasoning toggle.
"""

from __future__ import annotations

from typing import ClassVar

from agert.core.registry import MODELS

from .base import SGLangModel


@MODELS.register("sglang/deepseek")
class SGLangDeepSeekModel(SGLangModel):
    """DeepSeek on SGLang. Server flags:

    ``--tool-call-parser deepseekv3``, ``deepseekv31``, ``deepseekv32``,
    ``deepseekv4`` or ``deepseekv41``, by version.
    Reasoning: ``--reasoning-parser deepseek-r1`` for R1, ``deepseek-v3`` for V3.1,
    ``deepseek-v4`` and ``deepseek-v41`` for V4 and V4.1.

    Leave ``thinking`` unset for R1, which always reasons.

    Attributes:
        thinking_key: Chat-template keyword argument controlling DeepSeek
            hybrid thinking mode when ``thinking`` is specified.
    """

    # Hybrid DeepSeek checkpoints (such as V3.1+) expect ``thinking`` inside
    # ``chat_template_kwargs`` rather than ``enable_thinking``.
    thinking_key: ClassVar[str] = "thinking"
