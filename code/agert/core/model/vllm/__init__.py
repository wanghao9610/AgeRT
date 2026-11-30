"""vLLM served model backend and family-specific adapters.

Importing this package loads :class:`VLLMModel` together with every
model-family subclass so their ``@MODELS.register("vllm/...")`` decorators
execute when ``agert.core.model`` is lazily imported by the ``MODELS``
registry. Re-exports the base vLLM model class and all family adapters via
``__all__``.
"""

from __future__ import annotations

from .base import VLLMModel
from .deepseek import VLLMDeepSeekModel
from .gemma import VLLMGemmaModel
from .glm import VLLMGLMModel
from .gpt_oss import VLLMGptOssModel
from .kimi import VLLMKimiModel
from .llama import VLLMLlamaModel
from .minimax import VLLMMiniMaxModel
from .mistral import VLLMMistralModel
from .qwen import VLLMQwenModel

# Keep exports sorted alphabetically to match the public package surface.
__all__ = [
    "VLLMDeepSeekModel",
    "VLLMGLMModel",
    "VLLMGemmaModel",
    "VLLMGptOssModel",
    "VLLMKimiModel",
    "VLLMLlamaModel",
    "VLLMMiniMaxModel",
    "VLLMMistralModel",
    "VLLMModel",
    "VLLMQwenModel",
]
