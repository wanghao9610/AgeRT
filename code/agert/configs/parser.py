"""Tool-call parser configurations for models without native tool calling.

Defines parser backend schemas (``HermesParserConfig``, ``QwenParserConfig``)
and ``ParserPluginConfig``, which injects tool schemas into the system prompt
and extracts structured tool calls from plain-text model output.
"""

from __future__ import annotations

from dataclasses import dataclass
# Keep Any at runtime because agert.utils.serialization.convert.from_dict evaluates dataclass
# field hints via typing.get_type_hints(cls).
from typing import Any

from agert.core.config import Config


@dataclass(kw_only=True)
class HermesParserConfig(Config):
    """Parser configuration expecting JSON tool calls inside ``<tool_call>`` tags.

    Attributes:
        type: Registry key identifying the Hermes parser (``"hermes"``).
    """

    type: str = "hermes"


@dataclass(kw_only=True)
class QwenParserConfig(Config):
    """Parser configuration expecting XML or JSON inside ``<tool_call>`` tags.

    Attributes:
        type: Registry key identifying the Qwen parser (``"qwen"``).
    """

    type: str = "qwen"


@dataclass(kw_only=True)
class ParserPluginConfig(Config):
    """Plugin configuration bridging text-only models to structured tool calls.

    Attributes:
        type: Registry key identifying the parser plugin (``"parser"``).
        parser: Parser backend configuration dictionary resolved through
            ``PARSERS``.
    """

    type: str = "parser"
    # Parser configuration dictionary resolved via the PARSERS registry.
    parser: dict[str, Any]
