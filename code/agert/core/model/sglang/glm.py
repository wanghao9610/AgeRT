"""GLM model-family adapter for SGLang-served endpoints.

Registers the ``"sglang/glm"`` model type in ``MODELS`` on top of
:class:`SGLangModel` and configures GLM's chat-template reasoning switch.
"""

from __future__ import annotations

from typing import ClassVar

from agert.core.registry import MODELS

from .base import SGLangModel


@MODELS.register("sglang/glm")
class SGLangGLMModel(SGLangModel):
    """GLM on SGLang. Server flags:

    GLM-4.5 and 4.6: ``--tool-call-parser glm``; GLM-4.7: ``glm47``.
    Reasoning: ``--reasoning-parser glm45``.

    Attributes:
        thinking_key: Chat-template keyword argument enabling or disabling
            GLM reasoning when ``thinking`` is provided.
    """

    # GLM-4.5+ templates accept ``enable_thinking`` in ``chat_template_kwargs``.
    thinking_key: ClassVar[str] = "enable_thinking"
