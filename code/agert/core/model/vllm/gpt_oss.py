"""gpt-oss model-family adapter for vLLM-served endpoints.

Registers the ``"vllm/gpt_oss"`` model type in ``MODELS`` on top of
:class:`VLLMModel` for gpt-oss checkpoints whose reasoning depth is tuned via
``effort`` rather than a boolean chat-template switch.
"""

from __future__ import annotations

from agert.core.registry import MODELS

from .base import VLLMModel


@MODELS.register("vllm/gpt_oss")
class VLLMGptOssModel(VLLMModel):
    """gpt-oss on vLLM. Server flags:

    ``--tool-call-parser openai --reasoning-parser openai_gptoss``.

    Reasoning is always on; set ``effort`` to low, medium or high.
    """
    # Intentionally leaves ``thinking_key`` as None because gpt-oss controls
    # reasoning via ``reasoning_effort`` (set by ``CompatModel``) instead of a
    # template toggle.
