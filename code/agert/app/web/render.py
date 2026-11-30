"""HTML rendering helpers for the AgeRT web interface.

Converts conversation entries, Markdown prose, syntax-highlighted code, ANSI
command output, unified file diffs, approval prompts, context charts, and live
streaming state into escaped HTML fragments consumed by ``app.js``. Every
untrusted or user/model-supplied string is HTML-escaped here because the client
inserts finished entries via ``innerHTML`` under a strict CSP.
"""

from __future__ import annotations

import io
import json
from pathlib import Path
import time
from html import escape
from typing import TYPE_CHECKING, Any

from markdown_it import MarkdownIt
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name
from pygments.util import ClassNotFound
from rich.text import Text

from agert.app.cli import theme
from agert.app.cli.render import (
    DIFF_LINES,
    OUTPUT_LINES,
    TOOLS,
    new_console,
    title,
    tokens,
)
from agert.core.message import MediaBlock
from agert.plugins.cli import EDITS
from agert.plugins.media.store import parse_media_uri
from agert.utils.media.mime import SAFE_INLINE_IMAGE_MIMES
from agert.utils.process.output import COMMAND_RESULT, clip_output
from agert.utils.text.diff import diff_lines
from agert.utils.text.formatting import count, duration, visible_controls as visible

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

    from markdown_it.renderer import RendererHTML
    from markdown_it.token import Token
    from markdown_it.utils import EnvType, OptionsDict
    from rich.console import Console

    from agert.app.schema import Change, Live
    from agert.core.message import ToolResultBlock
    from agert.core.model.schema import Usage
    from agert.plugins.cli.schema import Share
    from agert.plugins.media.schema import IngestedAttachment
    from agert.plugins.tool.schema import ToolResult

# Character limits for truncated tool results, Pygments highlighting, and live thought previews.
RESULT_CHARS: int = 50000
CODE_CHARS: int = 100000
# Maximum trailing characters shown in the transient live thinking card.
THOUGHT_CHARS: int = 600

_FORMATTER: HtmlFormatter = HtmlFormatter(nowrap=True)
_CONSOLE: Console = new_console(file=io.StringIO())


def code(text: str, language: str = "") -> str:
    """Render a code block with optional Pygments syntax highlighting.

    Falls back to HTML-escaped plain text when ``text`` exceeds ``CODE_CHARS``
    or when ``language`` has no matching Pygments lexer.

    Args:
        text: Source text to display inside the code container.
        language: Optional language name or alias for Pygments lexing.

    Returns:
        HTML ``<div class="code">`` element containing a focusable ``<pre><code>``.
    """
    body = escape(text)
    if len(text) <= CODE_CHARS:
        try:
            body = highlight(text, get_lexer_by_name(language or "text", stripnl=False), _FORMATTER)
        except ClassNotFound:
            pass
    return (
        f'<div class="code" data-language="{escape(language)}">'
        f'<pre tabindex="0"><code>{body.rstrip()}</code></pre></div>'
    )


def _fence(
    self: RendererHTML, tokens: Sequence[Token], index: int, options: OptionsDict, env: EnvType
) -> str:
    """Render a Markdown fenced or indented code block via ``code``.

    Args:
        self: Active ``markdown_it`` HTML renderer instance.
        tokens: Parsed token sequence for the document.
        index: Position of the code block token in ``tokens``.
        options: Parser/renderer configuration dictionary.
        env: Mutable rendering environment dictionary.

    Returns:
        Highlighted HTML code block string.
    """
    token = tokens[index]
    return code(token.content.rstrip("\n"), (token.info.split() or [""])[0])


def _link(
    self: RendererHTML, tokens: Sequence[Token], index: int, options: OptionsDict, env: EnvType
) -> str:
    """Render an opening Markdown link tag hardened to open in a new tab.

    Args:
        self: Active ``markdown_it`` HTML renderer instance.
        tokens: Parsed token sequence for the document.
        index: Position of the ``link_open`` token in ``tokens``.
        options: Parser/renderer configuration dictionary.
        env: Mutable rendering environment dictionary.

    Returns:
        Rendered opening ``<a>`` tag with ``target="_blank"`` and ``noopener noreferrer``.
    """
    tokens[index].attrSet("target", "_blank")
    tokens[index].attrSet("rel", "noopener noreferrer")
    return self.renderToken(tokens, index, options, env)


def _image(
    self: RendererHTML, tokens: Sequence[Token], index: int, options: OptionsDict, env: EnvType
) -> str:
    """Render a Markdown image as a link so external hosts are never fetched automatically.

    Args:
        self: Active ``markdown_it`` HTML renderer instance.
        tokens: Parsed token sequence for the document.
        index: Position of the ``image`` token in ``tokens``.
        options: Parser/renderer configuration dictionary.
        env: Mutable rendering environment dictionary.

    Returns:
        Safe anchor element linking to the image source URL.
    """
    source = escape(str(tokens[index].attrGet("src")))
    label = escape(tokens[index].content) or source
    return f'<a href="{source}" target="_blank" rel="noopener noreferrer">{label}</a>'


def _cell(
    self: RendererHTML, tokens: Sequence[Token], index: int, options: OptionsDict, env: EnvType
) -> str:
    """Convert inline table alignment styles into CSS classes allowed by the CSP.

    Args:
        self: Active ``markdown_it`` HTML renderer instance.
        tokens: Parsed token sequence for the document.
        index: Position of the ``th_open`` or ``td_open`` token in ``tokens``.
        options: Parser/renderer configuration dictionary.
        env: Mutable rendering environment dictionary.

    Returns:
        Rendered ``<th>`` or ``<td>`` opening tag without inline ``style`` attributes.
    """
    # The page enforces style-src 'self' with no unsafe-inline, so alignment moves to class.
    align = tokens[index].attrs.pop("style", "").partition(":")[2]
    if align:
        tokens[index].attrSet("class", align)
    return self.renderToken(tokens, index, options, env)


# Configure MarkdownIt to escape raw HTML, preserve soft line breaks, and enable GFM tables/strikethrough.
_MARKDOWN: MarkdownIt = MarkdownIt("commonmark", {"html": False, "breaks": True})
_MARKDOWN.enable(["table", "strikethrough"])
_MARKDOWN.add_render_rule("fence", _fence)
_MARKDOWN.add_render_rule("code_block", _fence)
_MARKDOWN.add_render_rule("link_open", _link)
_MARKDOWN.add_render_rule("image", _image)
_MARKDOWN.add_render_rule("th_open", _cell)
_MARKDOWN.add_render_rule("td_open", _cell)
_MARKDOWN.add_render_rule("table_open", lambda *_: '<div class="scroll"><table>')
_MARKDOWN.add_render_rule("table_close", lambda *_: "</table></div>")


def prose(text: str) -> str:
    """Render Markdown assistant prose wrapped in a ``prose`` container.

    Args:
        text: Assistant Markdown text.

    Returns:
        Escaped HTML ``<div class="prose">`` fragment.
    """
    return f'<div class="prose">{_MARKDOWN.render(text)}</div>'


def user(
    text: str,
    attachments: Sequence[IngestedAttachment] = (),
    chat_id: str = "",
) -> str:
    """Render a submitted user prompt bubble with optional attachment previews.

    Args:
        text: Raw user input text.
        attachments: Optional staged ``IngestedAttachment`` items attached to
            this user turn.
        chat_id: Owning chat identifier used to build same-origin ``media/...``
            thumbnail URLs under the strict ``img-src 'self'`` CSP.

    Returns:
        HTML fragment containing the escaped prompt text and any attachment
        thumbnails or metadata chips.
    """
    parts: list[str] = []
    if attachments:
        cards: list[str] = []
        for item in attachments:
            label = escape(str(item.label))
            summary = escape(str(item.summary)) if item.summary else ""
            ref = item.ref
            # Render verified raster images as lazy same-origin thumbnails; other files use chips.
            if (
                chat_id
                and ref is not None
                and item.kind == "image"
                and ref.mime in SAFE_INLINE_IMAGE_MIMES
            ):
                src = escape(f"media/{chat_id}/{ref.id}")
                cards.append(
                    f'<figure class="thumb-card">'
                    f'<img class="thumb" src="{src}" alt="{label}" loading="lazy">'
                    f"<figcaption>{label}</figcaption></figure>"
                )
            else:
                badge = escape(str(item.kind).upper())
                meta = f' <span class="muted">{summary}</span>' if summary else ""
                cards.append(
                    f'<span class="att-chip"><b>{badge}</b> {label}{meta}</span>'
                )
        parts.append(f'<div class="att-list">{"".join(cards)}</div>')
    if text:
        parts.append(f'<div class="said">{escape(text)}</div>')
    return "".join(parts) or '<div class="said"></div>'


def thought(text: str, seconds: float) -> str:
    """Render a collapsible model reasoning summary block.

    Args:
        text: Accumulated model thinking text.
        seconds: Time spent reasoning before the first visible output or completion.

    Returns:
        Collapsible HTML ``<details>`` block containing escaped thinking text.
    """
    return (
        f"<details><summary>Thought for {duration(seconds)}</summary>"
        f"<p>{escape(text.strip())}</p></details>"
    )


def notice(text: str, style: str = "muted") -> str:
    """Render an indented single-line status or diagnostic notice.

    Args:
        text: Plain notice message.
        style: CSS tone modifier class (for example ``"muted"``, ``"warn"``, or ``"bad"``).

    Returns:
        HTML ``<div class="branch ...">`` fragment with escaped text.
    """
    return f'<div class="branch {style}">{escape(text)}</div>'


def tool_call(name: str, args: Mapping[str, Any]) -> str:
    """Render the one-line header describing a tool invocation.

    Args:
        name: Registered tool name.
        args: JSON argument mapping passed to the tool.

    Returns:
        HTML ``<div class="title">`` containing the tool label and sanitized detail.
    """
    label, detail = title(name, args)
    shown = f'<span class="detail">{escape(visible(detail))}</span>' if detail else ""
    return f'<div class="title"><b>{escape(label)}</b>{shown}</div>'


def _media_strip(result: ToolResultBlock | ToolResult, chat_id: str) -> str:
    """Render same-origin ``<img>`` thumbnails for stored raster images in a tool result.

    Args:
        result: Completed ``ToolResultBlock`` or ``ToolResult`` to scan for
            ``MediaBlock`` entries.
        chat_id: Owning chat identifier used to build authenticated
            ``media/<chat_id>/<media_id>`` preview URLs.

    Returns:
        HTML ``<div class="media-strip">`` fragment containing thumbnail cards,
        or ``""`` when no previewable raster media blocks are present.
    """
    if not chat_id:
        return ""
    cards: list[str] = []
    for block in result.blocks:
        if not isinstance(block, MediaBlock):
            continue
        if block.mime not in SAFE_INLINE_IMAGE_MIMES:
            continue
        media_id = parse_media_uri(block.uri)
        if not media_id:
            continue
        caption = str(block.meta.get("caption") or block.meta.get("name") or block.mime)
        src = escape(f"media/{chat_id}/{media_id}")
        alt = escape(caption)
        cards.append(
            f'<figure class="thumb-card">'
            f'<img class="thumb" src="{src}" alt="{alt}" loading="lazy">'
            f"<figcaption>{alt}</figcaption></figure>"
        )
    return f'<div class="media-strip">{"".join(cards)}</div>' if cards else ""


def tool_result(
    name: str,
    args: Mapping[str, Any],
    result: ToolResultBlock | ToolResult,
    change: Change | None = None,
    chat_id: str = "",
) -> str:
    """Render the outcome body of a finished tool execution or shell command.

    Formats bash/shell structured outputs with ANSI color spans, read-file
    outputs as collapsible syntax-highlighted code, file edits as unified diffs,
    returned raster media blocks as same-origin thumbnails, and errors/generic
    outputs as folded preformatted blocks.

    Args:
        name: Tool name associated with the result.
        args: Original tool call arguments (used to infer language for ``read_file``).
        result: Completed ``ToolResultBlock`` or ``ToolResult`` returned by the tool.
        change: Optional before/after file snapshot for edit/write operations.
        chat_id: Optional chat ID enabling same-origin ``media/...`` previews.

    Returns:
        HTML ``<div class="branch">`` wrapping the formatted tool output.
    """
    text = "".join(
        block.text for block in result.blocks if hasattr(block, "text")
    )
    media = _media_strip(result, chat_id)
    if not text and not media:
        text = "".join(getattr(block, "text", f"[{block.kind}]") for block in result.blocks)
    # Match structured command output before clipping so the trailing exit code
    # line is preserved even when combined stdout + stderr exceeds RESULT_CHARS.
    command = COMMAND_RESULT.fullmatch(text)
    if command:
        stdout, stderr, status = command.groups()
        head = f'<div class="bad">Exit code {status}</div>' if status != "0" else ""
        output = "\n".join(part.rstrip() for part in (stdout, stderr) if part.strip())
        body = _output(_ansi(clip_output(output, RESULT_CHARS))) if output else ""
        body = head + body or '<div class="muted">(no output)</div>'
    else:
        text = clip_output(text, RESULT_CHARS)
        if result.is_error:
            body = f'<div class="bad">{_output(escape(text))}</div>'
        elif name == "read_file":
            lines = text.splitlines()
            label = f"Read {len(lines)} line{'s' * (len(lines) != 1)}"
            body = f"<details><summary>{label}</summary>{code(text, _language(args))}</details>"
        elif change is not None:
            body = diff(change, DIFF_LINES)
        elif text.strip():
            body = _output(escape(text.strip("\n")))
        elif not media:
            body = '<div class="muted">(no output)</div>'
        else:
            body = ""
    return f'<div class="branch">{body}{media}</div>'


def call(
    name: str,
    args: Mapping[str, Any],
    result: ToolResultBlock,
    change: Change | None,
    children: Sequence[tuple[str, dict[str, Any]]],
    chat_id: str = "",
) -> str:
    """Render a completed tool call together with any subagent child calls and result.

    Args:
        name: Invoked tool name.
        args: Tool call arguments.
        result: Final ``ToolResultBlock`` produced by the tool.
        change: Optional file diff captured before and after the call.
        children: Sequence of ``(tool_name, args)`` pairs invoked by nested subagents.
        chat_id: Optional chat ID enabling same-origin ``media/...`` previews.

    Returns:
        Concatenated HTML fragment for the call header, optional full arguments,
        nested child calls, and tool result branch.
    """
    parts = [tool_call(name, args)]
    # When the one-line summary truncated multi-line or long args, expose full args in a fold.
    if title(name, args)[1].endswith("…"):
        parts.append(f'<div class="branch">{_arguments(name, args)}</div>')
    if children:
        label = f"{len(children)} tool call{'s' * (len(children) != 1)}"
        rows = "".join(tool_call(*child) for child in children)
        parts.append(f'<div class="branch"><details><summary>{label}</summary>{rows}</details></div>')
    parts.append(tool_result(name, args, result, change, chat_id=chat_id))
    return "".join(parts)


def _language(args: Mapping[str, Any]) -> str:
    """Extract the file extension from ``args["path"]`` for Pygments lexer lookup.

    Args:
        args: Tool call arguments dictionary.

    Returns:
        Substring after the final ``"."`` in ``path``, or ``""`` when absent.
    """
    return Path(str(args.get("path", ""))).suffix.lstrip(".")


def _arguments(name: str, args: Mapping[str, Any]) -> str:
    """Render full tool arguments inside a collapsible ``<details>`` element.

    Args:
        name: Registered tool name.
        args: Tool call argument mapping.

    Returns:
        HTML ``<details>`` element highlighting shell/Python code or JSON args.
    """
    if name in ("bash", "python"):
        body = code(visible(str(args.get(TOOLS[name][1], ""))), name)
    else:
        body = _json(args)
    return f"<details><summary>Arguments</summary>{body}</details>"


def _json(value: Any) -> str:
    """Serialize ``value`` as pretty-printed, control-escaped JSON code HTML.

    Args:
        value: JSON-serializable object to format.

    Returns:
        Syntax-highlighted JSON HTML block.
    """
    return code(visible(json.dumps(value, indent=2, ensure_ascii=False)), "json")


def _ansi(text: str) -> str:
    """Convert ANSI-escaped terminal output into line-scoped HTML spans.

    Maps the 16 standard ANSI palette indices and bold flags to CSS classes
    (``ansi0``..``ansi15`` and ``strong``) without ever spanning ``<span>``
    elements across newline boundaries so line folding remains valid.

    Args:
        text: Raw terminal output potentially containing ANSI escape sequences.

    Returns:
        HTML-escaped lines containing ``<span>`` elements for ANSI styles.
    """
    lines = []
    for line in Text.from_ansi(text, end="").split("\n"):
        parts = []
        for segment in line.render(_CONSOLE):
            style, names = segment.style, []
            if style and style.color and style.color.number is not None and style.color.number < 16:
                names.append(f"ansi{style.color.number}")
            if style and style.bold:
                names.append("strong")
            body = escape(segment.text)
            parts.append(f'<span class="{" ".join(names)}">{body}</span>' if names else body)
        lines.append("".join(parts))
    return "\n".join(lines)


def _output(html: str) -> str:
    """Wrap preformatted output HTML in a foldable ``<pre class="output">`` block.

    Args:
        html: Already HTML-escaped (and optionally ANSI-styled) output text.

    Returns:
        HTML ``<pre class="output">`` element folded past ``OUTPUT_LINES``.
    """
    return f'<pre class="output">{_fold(html.splitlines(keepends=True), OUTPUT_LINES)}</pre>'


def _fold(lines: Sequence[str], limit: int | None) -> str:
    """Collapse trailing ``lines`` beyond ``limit`` behind an expandable button.

    Avoids folding when only a single extra line would be hidden (``limit + 1``)
    so the expand button never occupies more space than the line it hides.

    Args:
        lines: Sequence of pre-rendered HTML lines or row spans.
        limit: Maximum number of leading lines to show initially, or ``None`` to
            show all lines.

    Returns:
        Combined HTML string with an optional hidden ``<span class="rest">`` and
        ``<button class="more">`` toggle.
    """
    if limit is None or len(lines) <= limit + 1:
        return "".join(lines)
    return (
        f'{"".join(lines[:limit])}<span class="rest" hidden>{"".join(lines[limit:])}</span>'
        f'<button type="button" class="more">+{len(lines) - limit} lines</button>'
    )


def diff(change: Change, limit: int | None = None) -> str:
    """Render a unified context diff with line numbers and insertion/deletion counts.

    Args:
        change: Before/after file text pair to compare.
        limit: Optional maximum number of diff rows shown before folding.

    Returns:
        HTML fragment containing ``.counts`` badges and a ``.diff`` container.
    """
    lines, added, removed = diff_lines(change.before, change.after)
    kinds = {" ": "same", "-": "del", "+": "add"}
    rows = [
        _row("gap", "", "", line + "\n")
        if number is None else _row(kinds[sign], number, sign, line)
        for number, sign, line in lines
    ]
    return (
        f'<div class="counts"><span class="good">+{added}</span>'
        f'<span class="bad">-{removed}</span></div>'
        f'<div class="diff">{_fold(rows, limit)}</div>'
    )


def _row(kind: str, number: int | str, sign: str, line: str) -> str:
    """Format a single diff row span with line number, change sign, and content.

    Args:
        kind: CSS row class (``"same"``, ``"add"``, ``"del"``, or ``"gap"``).
        number: One-based line number or empty string for hunk gaps.
        sign: Single-character gutter indicator (``" "``, ``"+"``, ``"-"``, or ``""``).
        line: Raw source line text (with trailing newline if present).

    Returns:
        HTML ``<span>`` element representing one row of a diff grid.
    """
    if not line.endswith("\n"):
        line += " [no newline]"
    line = escape(visible(line.removesuffix("\n")).expandtabs(4))
    return f'<span class="{kind}"><i>{number}</i><u>{sign}</u><s>{line}</s></span>'


def request(name: str, args: Mapping[str, Any], change: Change | None) -> str:
    """Render the full preview body for a tool call awaiting user approval.

    Args:
        name: Registered tool name requesting approval.
        args: Tool call argument mapping.
        change: Precomputed file diff when the call is a plain file edit/write,
            or ``None`` otherwise.

    Returns:
        Escaped HTML preview showing the file diff, command source, or JSON args.
    """
    if change is not None:
        path = escape(visible(str(args.get("path", ""))))
        return f'<div class="path">{path}</div>{diff(change)}{_details(args)}'
    if name in ("bash", "python"):
        return code(visible(str(args.get(TOOLS[name][1], ""))), name) + _details(args)
    return _json(args)


def _details(args: Mapping[str, Any]) -> str:
    """Render a collapsible ``Arguments`` drawer containing formatted JSON ``args``.

    Args:
        args: Tool call argument mapping.

    Returns:
        HTML ``<details>`` element wrapping ``_json(args)``.
    """
    return f"<details><summary>Arguments</summary>{_json(args)}</details>"


def options(name: str) -> tuple[str, str, str]:
    """Build the three approval option labels ordered to match ``Answer``.

    Args:
        name: Registered tool name awaiting approval.

    Returns:
        Three-tuple of labels for ``Answer.YES``, ``Answer.ALWAYS``, and ``Answer.NO``.
    """
    if name in EDITS:
        always = "Yes, and accept all edits this session"
    else:
        always = f"Yes, and don't ask again for {title(name, {})[0]} this session"
    return ("Yes", always, "No, and tell AgeRT what to do differently")


def source(text: str, language: str, limit: int = 300) -> str:
    """Render syntax-highlighted source text clipped to ``limit`` lines.

    Args:
        text: Source or diff text to display.
        language: Language identifier for Pygments highlighting.
        limit: Maximum number of lines to render before appending an overflow notice.

    Returns:
        HTML code block, plus a muted remainder note if truncated.
    """
    lines = text.split("\n")
    if len(lines) <= limit + 1:
        return code(text, language)
    rest = f'<div class="muted">… +{len(lines) - limit} lines</div>'
    return code("\n".join(lines[:limit]), language) + rest


def rows(items: Iterable[tuple[Any, Any]]) -> str:
    """Render key-value pairs as an HTML definition list.

    Args:
        items: Iterable of ``(term, description)`` pairs.

    Returns:
        HTML ``<dl>`` string with escaped terms and definitions.
    """
    body = "".join(f"<dt>{escape(str(a))}</dt><dd>{escape(str(b))}</dd>" for a, b in items)
    return f"<dl>{body}</dl>"


def chart(shares: Sequence[Share], free: int | None) -> str:
    """Render a proportional context-usage bar and breakdown table.

    Args:
        shares: Ordered context category ``Share`` segments.
        free: Estimated remaining free token capacity, or ``None`` when unbounded.

    Returns:
        HTML fragment containing a ``<div class="bar">`` and a ``<table>`` of counts.
    """
    total = sum(share.tokens for share in shares) + (free or 0)
    # Assign CSS series classes by index position so each category keeps a consistent color.
    parts = [
        (share.name, share.tokens, f"series{index}")
        for index, share in enumerate(shares[: len(theme.SERIES)])
        if share.tokens
    ]
    if free:
        parts.append(("free", free, "free"))
    bar, table = [], []
    for name, size, style in parts:
        percent = f"{size / total:.0%}" if size * 100 >= total else "<1%"
        label, number, percent = escape(name), f"~{count(size)}", escape(percent)
        hint = f"{label} {number}, {percent}"
        bar.append(f'<span class="{style}" data-grow="{size}" title="{hint}"></span>')
        table.append(
            f'<tr><td><i class="{style}"></i>{label}</td><td>{number}</td><td>{percent}</td></tr>'
        )
    return f'<div class="bar">{"".join(bar)}</div><table>{"".join(table)}</table>'


def end(seconds: float, usage: Usage) -> str:
    """Render the turn-completion summary footer with elapsed time, token usage, and copy button.

    Args:
        seconds: Total turn wall-clock duration in seconds.
        usage: Token usage accumulated during the turn.

    Returns:
        HTML fragment with formatted stats and a ``Copy reply`` trigger button.
    """
    return (
        f"<span>{duration(seconds)} · {tokens(usage)}</span>"
        '<button type="button" class="copy">Copy reply</button>'
    )


def live(state: Live) -> dict[str, Any]:
    """Build the JSON-serializable live progress payload for an active run.

    Args:
        state: Current ``Live`` execution state tracked by ``Interface``.

    Returns:
        Dictionary containing ``phase``, ``elapsed`` seconds, rendered ``text``
        HTML, ``first`` chunk flag, trailing ``thought`` text, and ``call`` HTML.
    """
    thinking = state.phase == "Thinking" and state.thought.strip()
    call = ""
    if state.call is not None:
        call = tool_call(state.call.name, state.call.args)
        # Cap live subagent call previews to the three most recent child calls.
        for name, args in state.children[-3:]:
            call += f'<div class="branch">{tool_call(name, args)}</div>'
    return {
        "phase": state.phase,
        "elapsed": int(time.monotonic() - state.started),
        "text": prose(state.text) if state.text.strip() else "",
        "first": not state.spilled,
        "thought": state.thought.strip()[-THOUGHT_CHARS:] if thinking else "",
        "call": call,
    }
