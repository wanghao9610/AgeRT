"""Hermes tool-call parser: JSON payloads enclosed in ``<tool_call>`` tags."""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from agert.core.registry import PARSERS
from agert.plugins.tool import ToolCall

from .base import Parser
from .schema import ParseResult

if TYPE_CHECKING:
    from collections.abc import Sequence

# Pattern matching one innermost <tool_call>...</tool_call> block across multiple lines.
TOOL_CALL: re.Pattern[str] = re.compile(
    r"<tool_call>\s*((?:(?!<tool_call>).)*?)\s*</tool_call>", re.DOTALL
)


def json_call(payload: str) -> ToolCall:
    """Decode a JSON tool-call payload into a validated ``ToolCall``.

    Args:
        payload: JSON object string containing ``"name"``, optional ``"id"``,
            and optional ``"arguments"`` mapping.

    Returns:
        Validated ``ToolCall`` with a generated ID if ``"id"`` was omitted or
        empty.

    Raises:
        json.JSONDecodeError: If ``payload`` is not valid JSON.
        ValueError: If ``payload`` is not a JSON object, ``"name"`` is
            missing/non-string, ``"arguments"`` is not a JSON object, or
            ``"id"`` is neither ``None`` nor a string.
    """
    call = json.loads(payload)
    if not isinstance(call, dict):
        raise ValueError("a tool call must be a JSON object")
    name, args = call.get("name"), call.get("arguments", {})
    if not isinstance(name, str) or not name or not isinstance(args, dict):
        raise ValueError("a tool call requires a name and an argument object")
    raw_id = call.get("id")
    if raw_id is not None and not isinstance(raw_id, str):
        raise ValueError("a tool call id must be a string")
    return ToolCall(raw_id or call_id(), name, args)


def call_id() -> str:
    """Generate a synthetic tool-call identifier for plain-text parsers.

    Returns:
        Unique identifier formatted as ``"call_<24_hex_chars>"``.
    """
    return f"call_{uuid4().hex[:24]}"


@PARSERS.register("hermes")
class HermesParser(Parser):
    """``Parser`` implementing the NousResearch Hermes ``<tool_call>`` format."""

    def render(self, tools: Sequence[dict[str, Any]]) -> str:
        """Render tool schemas as newline-delimited JSON inside ``<tools>`` tags.

        Args:
            tools: Sequence of OpenAI-format tool schema dictionaries.

        Returns:
            System-prompt instructions describing available functions and the
            Hermes ``<tool_call>`` JSON format.
        """
        functions = "\n".join(json.dumps(t["function"], ensure_ascii=False) for t in tools)
        return (
            "You may call functions. Their signatures are inside <tools></tools>:\n"
            f"<tools>\n{functions}\n</tools>\n"
            "For each function call, return a JSON object with the function name and "
            "arguments inside <tool_call></tool_call> tags:\n"
            '<tool_call>\n{"name": "<function-name>", "arguments": {"<arg>": "<value>"}}\n</tool_call>'
        )

    def parse(self, text: str) -> ParseResult:
        """Parse all ``<tool_call>`` JSON blocks out of ``text``.

        Args:
            text: Raw model output text.

        Returns:
            ``ParseResult`` with all ``<tool_call>`` tags removed from ``text``
            and parsed ``ToolCall`` entries in order of appearance.

        Raises:
            json.JSONDecodeError: If a closed ``<tool_call>`` block contains
                malformed JSON.
            ValueError: If a ``<tool_call>`` payload fails validation or lacks
                a matching closing tag after its JSON object.
        """
        decoder = json.JSONDecoder()
        calls: list[ToolCall] = []
        kept: list[str] = []
        pos = 0
        open_tag, close_tag = "<tool_call>", "</tool_call>"
        while True:
            start = text.find(open_tag, pos)
            if start == -1:
                kept.append(text[pos:])
                break
            body = start + len(open_tag)
            close = text.find(close_tag, body)
            if close == -1:
                kept.append(text[pos:])
                break
            next_open = text.find(open_tag, body)
            i = body
            while i < len(text) and text[i].isspace():
                i += 1
            if i < len(text) and text[i] == "{":
                try:
                    _, end = decoder.raw_decode(text, i)
                except json.JSONDecodeError:
                    if next_open != -1 and next_open < close:
                        kept.append(text[pos:next_open])
                        pos = next_open
                        continue
                    raise
                j = end
                while j < len(text) and text[j].isspace():
                    j += 1
                if text.startswith(close_tag, j):
                    kept.append(text[pos:start])
                    calls.append(json_call(text[i:end]))
                    pos = j + len(close_tag)
                    continue
                if next_open != -1 and next_open < close:
                    kept.append(text[pos:next_open])
                    pos = next_open
                    continue
                raise ValueError("unclosed <tool_call> payload")
            if next_open != -1 and next_open < close:
                kept.append(text[pos:next_open])
                pos = next_open
                continue
            calls.append(json_call(text[body:close].strip()))
            kept.append(text[pos:start])
            pos = close + len(close_tag)
        return ParseResult("".join(kept).strip(), tuple(calls))
