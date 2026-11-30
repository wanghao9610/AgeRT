"""Kimi model-family adapter for SGLang-served endpoints.

Registers the ``"sglang/kimi"`` model type in ``MODELS`` on top of
:class:`SGLangModel` and configures Kimi's chat-template thinking switch.
"""

from __future__ import annotations

from typing import ClassVar

from agert.core.registry import MODELS

from .base import SGLangModel


@MODELS.register("sglang/kimi")
class SGLangKimiModel(SGLangModel):
    """Kimi on SGLang. Server flags:

    K2: ``--tool-call-parser kimi_k2 --reasoning-parser kimi_k2``; K3: ``kimi_k3``
    for both.

    Leave ``thinking`` unset for K2-Thinking, which always reasons.

    Attributes:
        thinking_key: Chat-template keyword argument toggling Kimi thinking
            mode on checkpoints that support switching.
    """

    # Kimi templates that support a toggle read ``thinking`` from
    # ``chat_template_kwargs``; always-thinking models omit ``thinking``.
    thinking_key: ClassVar[str] = "thinking"
