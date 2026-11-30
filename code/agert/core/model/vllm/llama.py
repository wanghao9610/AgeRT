"""Llama model-family adapter for vLLM-served endpoints.

Registers the ``"vllm/llama"`` model type in ``MODELS`` on top of
:class:`VLLMModel` with no additional reasoning switch.
"""

from __future__ import annotations

from agert.core.registry import MODELS

from .base import VLLMModel


@MODELS.register("vllm/llama")
class VLLMLlamaModel(VLLMModel):
    """Llama on vLLM. Server flags:

    Llama 3.x: ``--tool-call-parser llama3_json``; Llama 4: ``llama4_pythonic``.
    Both need the matching ``--chat-template`` from vLLM's examples.
    """
    # Llama checkpoints served by vLLM do not expose a chat-template
    # reasoning switch, so ``thinking_key`` remains None.
