"""SGLang served model backend and family-specific adapters.

Importing this package loads :class:`SGLangModel` together with every
model-family subclass so their ``@MODELS.register("sglang/...")`` decorators
execute when ``agert.core.model`` is lazily imported by the ``MODELS``
registry. Re-exports the base SGLang model class and all family adapters via
``__all__``.
"""

from __future__ import annotations

from .base import SGLangModel
from .deepseek import SGLangDeepSeekModel
from .gemma import SGLangGemmaModel
from .glm import SGLangGLMModel
from .gpt_oss import SGLangGptOssModel
from .kimi import SGLangKimiModel
from .llama import SGLangLlamaModel
from .minimax import SGLangMiniMaxModel
from .mistral import SGLangMistralModel
from .qwen import SGLangQwenModel

# Keep exports sorted alphabetically to match the public package surface.
__all__ = [
    "SGLangDeepSeekModel",
    "SGLangGLMModel",
    "SGLangGemmaModel",
    "SGLangGptOssModel",
    "SGLangKimiModel",
    "SGLangLlamaModel",
    "SGLangMiniMaxModel",
    "SGLangMistralModel",
    "SGLangModel",
    "SGLangQwenModel",
]
