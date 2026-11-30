"""Llama model-family adapter for SGLang-served endpoints.

Registers the ``"sglang/llama"`` model type in ``MODELS`` on top of
:class:`SGLangModel` with no additional reasoning switch.
"""

from __future__ import annotations

from agert.core.registry import MODELS

from .base import SGLangModel


@MODELS.register("sglang/llama")
class SGLangLlamaModel(SGLangModel):
    """Llama on SGLang. Server flags:

    Llama 3.x: ``--tool-call-parser llama3``; Llama 4: ``pythonic``.
    """
    # Llama checkpoints served by SGLang do not expose a chat-template
    # reasoning switch, so ``thinking_key`` remains None.
