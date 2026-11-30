"""Gemma model-family adapter for vLLM-served endpoints.

Registers the ``"vllm/gemma"`` model type in ``MODELS`` on top of
:class:`VLLMModel` and configures Gemma's chat-template reasoning switch.
"""

from __future__ import annotations

from typing import ClassVar

from agert.core.registry import MODELS

from .base import VLLMModel


@MODELS.register("vllm/gemma")
class VLLMGemmaModel(VLLMModel):
    """Gemma on vLLM. Server flags:

    Gemma 4: ``--tool-call-parser gemma4 --reasoning-parser gemma4``.

    Gemma 4 does not reason unless ``thinking`` is True.

    Attributes:
        thinking_key: Chat-template keyword argument enabling reasoning for
            Gemma checkpoints that support a thinking toggle.
    """

    # Gemma 4's Jinja chat template gates reasoning output on ``enable_thinking``.
    thinking_key: ClassVar[str] = "enable_thinking"
