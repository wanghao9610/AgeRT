"""Plain-text tool-call prompt rendering and response parsing package.

Provides ``ParserPlugin`` and concrete ``Parser`` hook implementations
(``HermesParser`` and ``QwenParser``) for models that lack native tool-calling
APIs, converting tool schemas into system-prompt instructions and extracting
``ToolCallBlock`` objects from generated text.

Re-exports ``HermesParser``, ``ParseResult``, ``Parser``, ``ParserPlugin``, and
``QwenParser``.
"""

from .base import Parser
from .hermes import HermesParser
from .plugin import ParserPlugin
from .qwen import QwenParser
from .schema import ParseResult

__all__ = ["HermesParser", "ParseResult", "Parser", "ParserPlugin", "QwenParser"]
