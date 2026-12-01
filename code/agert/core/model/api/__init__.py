"""Cloud provider and offline mock ``Model`` implementations.

This subpackage re-exports all API-backed ``Model`` adapters registered under
``agert.core.registry.MODELS`` along with ``ResponsesModel`` from the parent
``agert.core.model`` package. Provider client SDKs (such as ``openai`` and
``anthropic``) are imported lazily inside each backend's ``generate`` method so
importing this package never requires unused third-party client libraries to be
installed.
"""

from agert.core.model.responses import ResponsesModel

from .claude import ClaudeModel
from .deepseek import DeepSeekModel
from .doubao import DoubaoModel
from .gemini import GeminiModel
from .glm import GLMModel
from .grok import GrokModel
from .hunyuan import HunyuanModel
from .kimi import KimiModel
from .minimax import MiniMaxModel
from .mistral import MistralModel
from .mock import MockModel
from .openai import OpenAIModel
from .qwen import QwenModel

# Explicit public API surface exposed by ``agert.core.model.api``.
__all__ = [
    "ClaudeModel",
    "DeepSeekModel",
    "DoubaoModel",
    "GLMModel",
    "GeminiModel",
    "GrokModel",
    "HunyuanModel",
    "KimiModel",
    "MiniMaxModel",
    "MistralModel",
    "MockModel",
    "OpenAIModel",
    "QwenModel",
    "ResponsesModel",
]
