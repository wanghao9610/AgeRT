"""Mistral model-family adapter for vLLM-served endpoints.

Registers the ``"vllm/mistral"`` model type in ``MODELS`` on top of
:class:`VLLMModel` for Mistral checkpoints that configure reasoning via
``effort``.
"""

from __future__ import annotations

from agert.core.registry import MODELS

from .base import VLLMModel


@MODELS.register("vllm/mistral")
class VLLMMistralModel(VLLMModel):
    """Mistral on vLLM. Server flags:

    ``--tokenizer-mode mistral --tool-call-parser mistral --reasoning-parser mistral``.
    That tokenizer mode rejects chat template variables, so there is no ``thinking``.

    Set ``effort`` to high or none, on models that support reasoning.
    """
    # ``--tokenizer-mode mistral`` rejects ``chat_template_kwargs``, so
    # ``thinking_key`` must stay None and callers configure ``effort`` instead.
