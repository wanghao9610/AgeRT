"""Mistral model-family adapter for SGLang-served endpoints.

Registers the ``"sglang/mistral"`` model type in ``MODELS`` on top of
:class:`SGLangModel` for Mistral checkpoints that configure reasoning via
``effort``.
"""

from __future__ import annotations

from agert.core.registry import MODELS

from .base import SGLangModel


@MODELS.register("sglang/mistral")
class SGLangMistralModel(SGLangModel):
    """Mistral on SGLang. Server flags:

    ``--tool-call-parser mistral --reasoning-parser mistral``.

    Set ``effort`` to high or none, on models that support reasoning.
    """
    # Reasoning-capable Mistral checkpoints use ``reasoning_effort`` (``high``
    # or ``none``) via ``CompatModel`` instead of a template thinking switch.
