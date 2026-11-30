"""GLM model-family adapter for vLLM-served endpoints.

Registers the ``"vllm/glm"`` model type in ``MODELS`` on top of
:class:`VLLMModel` and configures GLM's chat-template reasoning switch.
"""

from __future__ import annotations

from typing import ClassVar

from agert.core.registry import MODELS

from .base import VLLMModel


@MODELS.register("vllm/glm")
class VLLMGLMModel(VLLMModel):
    """GLM on vLLM. Server flags:

    GLM-4.5 and 4.6: ``--tool-call-parser glm45``; GLM-4.7: ``glm47``.
    Reasoning: ``--reasoning-parser glm45``.

    Attributes:
        thinking_key: Chat-template keyword argument enabling or disabling
            GLM reasoning when ``thinking`` is provided.
    """

    # GLM-4.5+ templates accept ``enable_thinking`` in ``chat_template_kwargs``.
    thinking_key: ClassVar[str] = "enable_thinking"
