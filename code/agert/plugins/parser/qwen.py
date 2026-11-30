"""Qwen tool-call parser: XML function/parameter tags or JSON in ``<tool_call>``."""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING, Any

from agert.core.registry import PARSERS
from agert.plugins.tool import ToolCall
from agert.utils.serialization.json import json_or_text, tagged_json

from .base import Parser
from .hermes import call_id, json_call
from .schema import ParseResult

if TYPE_CHECKING:
    from collections.abc import Sequence

    from agert.core.message import ToolCallBlock

# Patterns matching Qwen's XML <function=...> and <parameter=...> blocks.
_FUNCTION: re.Pattern[str] = re.compile(
    r"<function=([^>\s]+)>\s*(.*?)\s*</function>", re.DOTALL
)
_FUNCTION_OPEN: re.Pattern[str] = re.compile(r"<function=([^>\s]+)>")
_FUNCTION_CLOSE: re.Pattern[str] = re.compile(r"\s*</function>\s*</tool_call>")
_PARAMETER: re.Pattern[str] = re.compile(
    r"<parameter=([^>\s]+)>(.*?)</parameter>", re.DOTALL
)
# Safe identifier pattern for unquoted XML attribute-like tag names.
_XML_NAME: re.Pattern[str] = re.compile(r"[^<>\s]+")


def _strip_outer_newline(value: str) -> str:
    """Strip at most one formatting newline from each end while keeping indentation."""
    if value.startswith("\r\n"):
        value = value[2:]
    elif value.startswith("\n"):
        value = value[1:]
    if value.endswith("\r\n"):
        value = value[:-2]
    elif value.endswith("\n"):
        value = value[:-1]
    return value


def _call(payload: str) -> ToolCall:
    """Parse one ``<tool_call>`` payload in either JSON or Qwen XML format.

    Args:
        payload: Inner text captured between ``<tool_call>`` and
            ``</tool_call>``.

    Returns:
        Parsed ``ToolCall`` instance.

    Raises:
        ValueError: If an XML payload does not match ``<function=...>`` or
            contains stray non-parameter content.
    """
    # Accept Hermes-style JSON payloads as a fallback when emitted by the model.
    if payload.startswith("{"):
        return json_call(payload)
    function = _FUNCTION.fullmatch(payload)
    # Reject payloads with trailing/unstructured text outside <parameter=...> tags.
    if function is None or _PARAMETER.sub("", function.group(2)).strip():
        raise ValueError("invalid Qwen tool call")
    args = {
        name: json_or_text(_strip_outer_newline(value))
        for name, value in _PARAMETER.findall(function.group(2))
    }
    return ToolCall(call_id(), function.group(1), args)


@PARSERS.register("qwen")
class QwenParser(Parser):
    """``Parser`` implementing Qwen's XML ``<function=...>`` tool-call syntax."""

    def render(self, tools: Sequence[dict[str, Any]]) -> str:
        """Render tool schemas and Qwen XML call instructions for ``system``.

        Args:
            tools: Sequence of OpenAI-format tool schema dictionaries.

        Returns:
            System-prompt instructions showing the ``<tools>`` block and Qwen
            XML ``<tool_call>`` format.
        """
        functions = "\n".join(json.dumps(t["function"], ensure_ascii=False) for t in tools)
        return (
            "You may call functions. Their signatures are inside <tools></tools>:\n"
            f"<tools>\n{functions}\n</tools>\n"
            "For each function call, use this format:\n"
            "<tool_call>\n<function=function-name>\n<parameter=parameter-name>\n"
            "value\n</parameter>\n</function>\n</tool_call>"
        )

    def parse(self, text: str) -> ParseResult:
        """Extract all Qwen or JSON ``<tool_call>`` blocks from ``text``.

        Args:
            text: Raw model output text.

        Returns:
            ``ParseResult`` containing cleaned prose text and parsed calls.

        Raises:
            ValueError: If a closed ``<tool_call>`` block contains malformed
                Qwen XML or an invalid JSON fallback payload.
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
            func_match = _FUNCTION_OPEN.match(text, i)
            if func_match is not None:
                cursor = func_match.end()
                args: dict[str, Any] = {}
                while True:
                    while cursor < len(text) and text[cursor].isspace():
                        cursor += 1
                    param = _PARAMETER.match(text, cursor)
                    if param is None:
                        break
                    args[param.group(1)] = json_or_text(_strip_outer_newline(param.group(2)))
                    cursor = param.end()
                tail = _FUNCTION_CLOSE.match(text, cursor)
                if tail is not None:
                    kept.append(text[pos:start])
                    calls.append(ToolCall(call_id(), func_match.group(1), args))
                    pos = tail.end()
                    continue
                if next_open != -1 and next_open < close:
                    kept.append(text[pos:next_open])
                    pos = next_open
                    continue
                raise ValueError("invalid Qwen tool call")
            if next_open != -1 and next_open < close:
                kept.append(text[pos:next_open])
                pos = next_open
                continue
            calls.append(_call(text[body:close].strip()))
            kept.append(text[pos:start])
            pos = close + len(close_tag)
        return ParseResult("".join(kept).strip(), tuple(calls))

    def format_call(self, block: ToolCallBlock) -> str:
        """Serialize a historical ``ToolCallBlock`` in Qwen XML format.

        Falls back to the base JSON format if the tool name or any parameter
        name contains whitespace or angle brackets that would break XML tags.

        Args:
            block: Recorded ``ToolCallBlock`` from conversation history.

        Returns:
            Formatted call string prefixed with its ``Tool call ID`` so paired
            ``<tool_response>`` blocks stay unambiguous.
        """
        if not all(_XML_NAME.fullmatch(name) for name in (block.name, *block.args)):
            return super().format_call(block)
        parameters = "".join(
            f"<parameter={name}>\n{tagged_json(value)}\n</parameter>\n"
            for name, value in block.args.items()
        )
        # The XML call has no id field. Keep the reference next to the tag so
        # result messages can identify the corresponding call.
        return (
            f"Tool call ID: {tagged_json(block.id)}\n<tool_call>\n"
            f"<function={block.name}>\n{parameters}</function>\n</tool_call>"
        )
