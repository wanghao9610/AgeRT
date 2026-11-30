"""gpt-oss model-family adapter for SGLang-served endpoints.

Registers the ``"sglang/gpt_oss"`` model type in ``MODELS`` on top of
:class:`SGLangModel` for gpt-oss checkpoints whose reasoning depth is tuned via
``effort`` rather than a boolean chat-template switch.
"""

from __future__ import annotations

from agert.core.registry import MODELS

from .base import SGLangModel


@MODELS.register("sglang/gpt_oss")
class SGLangGptOssModel(SGLangModel):
    """gpt-oss on SGLang. Server flags:

    ``--tool-call-parser gpt-oss --reasoning-parser gpt-oss``.

    Reasoning is always on; set ``effort`` to low, medium or high.
    """
    # Intentionally leaves ``thinking_key`` as None because gpt-oss controls
    # reasoning via ``reasoning_effort`` (set by ``CompatModel``) instead of a
    # template toggle.
