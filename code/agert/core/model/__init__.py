"""Model abstraction, request/response schemas, and top-level backend exports.

Re-exports the abstract ``Model`` contract, ``ModelRequest``/``ModelResponse``/
``Usage`` value objects, and representative model implementations from the
``api``, ``sglang``, and ``vllm`` subpackages. Importing this package also
triggers registration of built-in backends in ``agert.core.registry.MODELS``.
"""

from .api import DeepSeekModel, MockModel, OpenAIModel
from .base import Model
from .schema import ModelRequest, ModelResponse, Usage
from .sglang import SGLangModel
from .vllm import VLLMModel

__all__ = [
    "DeepSeekModel",
    "MockModel",
    "Model",
    "ModelRequest",
    "ModelResponse",
    "OpenAIModel",
    "SGLangModel",
    "Usage",
    "VLLMModel",
]
