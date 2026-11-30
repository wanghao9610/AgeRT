"""Shared session-following logic for interactive AgeRT frontends.

Defines the abstract ``Interface`` base class (subclassed by ``CLI`` in
``agert.app.cli`` and ``Chat`` in ``agert.app.web``) along with helper
functions for computing edit diffs (``file_change``) and closing dangling tool
calls after interruption (``settle``).
"""

from __future__ import annotations

from abc import abstractmethod
import asyncio
import time
from typing import TYPE_CHECKING, Any, TypeVar

from agert.core import Agent
from agert.core.hook import Stop
from agert.core.message import Message, TextBlock, ThinkBlock, ToolResultBlock
from agert.core.model.schema import Usage
from agert.core.registry import MODELS
from agert.plugins.cli import EDITS, Answer, CLIPlugin, Terminal
from agert.plugins.media.ingest import ingest_attachment, resolve_at_attachments
from agert.plugins.tool.bash import command_result
from agert.plugins.tool.file import read_text
from agert.utils.process.execution import run_process
from agert.utils.text.markdown import split_stable

from .schema import SHELL, Change, Live

if TYPE_CHECKING:
    from collections.abc import Coroutine, Sequence

    from agert.app.schema import Pending
    from agert.configs.cli import CLIConfig
    from agert.configs.web import WebConfig
    from agert.core.loop.base import Loop
    from agert.core.message import ToolCallBlock
    from agert.core.model.schema import ModelResponse
    from agert.core.session.base import Session
    from agert.plugins.cli.base import Command
    from agert.plugins.cli.schema import Approval
    from agert.plugins.media.schema import IngestedAttachment
    from agert.plugins.tool.schema import ToolResult

_T = TypeVar("_T")

# Buffered reply lines retained in the live preview before flushing finished blocks.
SPILL_LINES: int = 12
# Maximum characters captured per stream from user-initiated shell commands.
SHELL_CHARS: int = 30000


class Interface(Terminal):
    """Shared interactive ``Terminal`` controller for CLI and Web frontends.

    Handles slash-command routing, ``!`` shell escapes, queued user inputs,
    interruptible prompt execution, streaming Markdown spilling, tool-call diff
    previews, and user-approval prompts while delegating concrete rendering and
    task scheduling to subclasses.

    Attributes:
        config: Active ``CLIConfig`` or ``WebConfig`` powering this interface.
        agent: Assembled ``Agent`` instance for the current session.
        plugin: Attached ``CLIPlugin`` managing permissions and slash commands.
        working: Whether an occupying prompt, shell command, or idle slash
            command is currently running.
        work: Currently executing interruptible ``asyncio.Task``, or ``None``
            when idle.
        live: Mutable ``Live`` progress snapshot for the active run, or ``None``.
        pending: Active ``Pending`` question or tool-approval prompt awaiting
            user input, or ``None``.
        queue: Pending user inputs submitted while ``working`` is ``True``.
        attachments: Queued attachment URI tuples paired with ``queue``.
        shell: Captured user shell-command outputs prepended to the next prompt.
        declined: Whether the active or most recent run ended because the user
            declined a tool call.
    """

    plugin: CLIPlugin

    def __init__(self, cfg: CLIConfig | WebConfig) -> None:
        """Build the configured agent, verify its ``cli`` plugin, and attach self.

        Args:
            cfg: Frontend configuration whose ``agent`` plugins must include
                ``cli``.

        Raises:
            ValueError: If the built agent does not include a ``CLIPlugin``.
        """
        self.config: CLIConfig | WebConfig = cfg
        self.agent: Agent = Agent.build(cfg.agent)
        plugin = next(
            (p for p in self.agent.plugins if isinstance(p, CLIPlugin)), None
        )
        if plugin is None:
            raise ValueError("the agent's plugins must include cli")
        self.plugin: CLIPlugin = plugin
        self.plugin.attach(self)
        # Tracks whether an occupying prompt, shell run, or idle command is active.
        self.working: bool = False
        self.work: asyncio.Task[Any] | None = None
        self.live: Live | None = None
        self.pending: Pending | None = None
        # Inputs queued while ``working`` is True, replayed FIFO when idle.
        self.queue: list[str] = []
        # Attachment URI tuples paired 1:1 with queued inputs in ``self.queue``.
        self.attachments: list[tuple[str, ...]] = []
        # User shell command outputs attached to the next submitted prompt.
        self.shell: list[TextBlock] = []
        self.declined: bool = False

    # Frontend rendering and scheduling hooks implemented by subclasses.

    @abstractmethod
    def refresh(self) -> None:
        """Re-render or push the current interface state to the frontend."""

    @abstractmethod
    def _spawn(self, work: Coroutine[Any, Any, Any]) -> None:
        """Schedule ``work`` as a background task owned by the frontend.

        Args:
            work: Coroutine to execute asynchronously.
        """

    @abstractmethod
    def _show_input(
        self,
        text: str,
        shell: bool = False,
        attachments: Sequence[IngestedAttachment] = (),
    ) -> None:
        """Display a submitted user prompt or ``!`` shell command.

        Args:
            text: Submitted input text (including ``!`` when ``shell`` is True).
            shell: Whether ``text`` represents a user shell escape rather than
                an agent prompt.
            attachments: Optional staged ``IngestedAttachment`` items accompanying
                the prompt.
        """

    @abstractmethod
    def _show_output(self, result: ToolResult) -> None:
        """Display the formatted output of a user-initiated shell command.

        Args:
            result: ``ToolResult`` produced by ``command_result``.
        """

    @abstractmethod
    def _show_thought(self, text: str, seconds: float) -> None:
        """Display a completed model thinking block or duration summary.

        Args:
            text: Accumulated reasoning trace text.
            seconds: Elapsed seconds spent thinking before visible reply text.
        """
        ...

    @abstractmethod
    def _show_reply(self, text: str, first: bool = True) -> None:
        """Display finished Markdown blocks of an assistant reply.

        Args:
            text: Markdown text ready to render into the transcript.
            first: Whether this chunk begins a new assistant reply rather than
                continuing a previously spilled reply.
        """

    @abstractmethod
    def _show_call(
        self,
        call: ToolCallBlock,
        result: ToolResultBlock | None = None,
        change: Change | None = None,
        children: Sequence[tuple[str, dict[str, Any]]] = (),
    ) -> None:
        """Display a tool call and, when completed, its result and diff.

        Args:
            call: Tool invocation block emitted by the assistant.
            result: Completed tool result block, or ``None`` if the run stopped
                before the tool finished.
            change: File diff snapshot for plain file edits, or ``None``.
            children: Tool calls executed by nested subagents during ``call``.
        """

    @abstractmethod
    def _show_notice(self, text: str, style: str) -> None:
        """Display a styled status notice (for example interruption or error).

        Args:
            text: Notice message text.
            style: Semantic style name (such as ``"warn"``, ``"bad"``, or
                ``"muted"``).
        """
        ...

    @abstractmethod
    def _show_end(self, seconds: float, usage: Usage) -> None:
        """Display the elapsed duration and token usage footer for a finished run.

        Args:
            seconds: Total wall-clock duration of the prompt run in seconds.
            usage: Token ``Usage`` consumed by the completed prompt run.
        """
        ...

    @abstractmethod
    def _give_back(self, text: str) -> None:
        """Restore an unstarted prompt back to the input buffer for editing.

        Args:
            text: Prompt text to return to the user after an early abort.
        """

    @abstractmethod
    def _question(self, title: str, options: Sequence[str]) -> Pending:
        """Construct a frontend-specific ``Pending`` object for ``choose``.

        Args:
            title: Prompt heading shown above the options.
            options: Ordered option labels presented to the user.

        Returns:
            ``Pending`` instance whose ``answer`` future resolves to the choice.
        """

    @abstractmethod
    def _request(
        self, name: str, args: dict[str, Any], change: Change | None
    ) -> Pending:
        """Construct a frontend-specific ``Pending`` object for tool approval.

        Args:
            name: Registered tool name awaiting approval.
            args: Parsed argument mapping for the pending tool call.
            change: Optional file diff preview for edit tools.

        Returns:
            ``Pending`` instance whose options correspond to ``Answer`` values.
        """

    # User input dispatch and cancellation handling.

    def submit(self, text: str, attachments: Sequence[str] = ()) -> None:
        """Route submitted user input to commands, shell escapes, queue, or prompts.

        Non-idle slash commands run immediately even while ``working`` is True;
        unknown single-token ``/`` commands emit an error; other inputs queue
        while busy or start an occupying task when idle.

        Args:
            text: Raw input line or multi-line text submitted by the user.
            attachments: Optional sequence of pre-uploaded ``media://`` URIs or
                paths submitted alongside ``text``.
        """
        attached = tuple(attachments)
        name, _, args = text[1:].partition(" ")
        command = (
            self.plugin.commands.get(name)
            if (text.startswith("/") and not attached)
            else None
        )
        if command is not None and not command.idle:
            self._spawn(self._attempt(self._command(command, args.strip())))
        elif (
            command is None
            and not attached
            and text.startswith("/")
            and not args
            and "/" not in name
        ):
            self.say(f"unknown command: {text}", error=True)
        elif self.working:
            self.queue.append(text)
            self.attachments.append(attached)
        elif text != SHELL or attached:
            if command is not None:
                work = self._command(command, args.strip())
            elif text.startswith(SHELL) and not attached:
                if not text[1:].strip():
                    self.refresh()
                    return
                work = self._run_shell(text[1:].strip())
            elif not text.strip() and not attached:
                self.refresh()
                return
            else:
                work = self.prompt(text, attachments=attached)
            self.working = True
            self._spawn(self._occupy(work))
        self.refresh()

    async def _attempt(self, work: Coroutine[Any, Any, Any]) -> None:
        """Execute ``work``, surfacing unexpected exceptions via ``say``.

        Args:
            work: Coroutine for a command, shell run, or prompt execution.
        """
        try:
            await work
        except Exception as error:
            self.say(f"{type(error).__name__}: {error}", error=True)
        self.refresh()

    async def _occupy(self, work: Coroutine[Any, Any, Any]) -> None:
        """Run occupying ``work`` and drain the next queued input on completion.

        Args:
            work: Occupying prompt, shell command, or idle slash command.
        """
        try:
            await self._attempt(work)
        finally:
            self.working = False
        if self.queue:
            text = self.queue.pop(0)
            files = self.attachments.pop(0) if self.attachments else ()
            self.submit(text, attachments=files)
        self.refresh()

    async def _command(self, command: Command, args: str) -> None:
        """Run a resolved slash ``command`` with stripped ``args``.

        Args:
            command: Registered ``Command`` handler to invoke.
            args: Argument text following the command name.
        """
        await command.run(self.plugin, args)

    def interrupt(self) -> None:
        """Cancel active work and restore any queued inputs back to the editor."""
        if self.queue:
            restored = "\n".join(item for item in self.queue if item)
            if restored:
                self.fill(restored)
            self.queue.clear()
            self.attachments.clear()
        if self.work is not None:
            self.work.cancel()
        self.refresh()

    async def _run_shell(self, command: str) -> None:
        """Execute a user ``!`` shell command and stash its output for the next prompt.

        Args:
            command: Shell command string with the leading ``!`` stripped.
        """
        self._show_input(f"{SHELL}{command}", shell=True)
        work = run_process(["bash", "-c", command], max_chars=SHELL_CHARS)
        task, _ = await self._follow("Running", work)
        if task.cancelled():
            self._show_notice("Interrupted", "warn")
            return
        result = command_result(*task.result())
        self._show_output(result)
        text = f"I ran `{command}` in the shell:\n{result.blocks[0].text}\n\n"
        self.shell.append(TextBlock(text, meta={"shell": command}))

    # Interactive primitives exposed to slash commands via Terminal.

    async def choose(self, title: str, options: Sequence[str]) -> int | None:
        """Present ``options`` under ``title`` and await the user's selection.

        Args:
            title: Prompt heading displayed above the options.
            options: Ordered choice labels presented to the user.

        Returns:
            Zero-based selected option index, or ``None`` if dismissed.
        """
        return await self._pick(self._question(title, options))

    async def follow(self, phase: str, work: Coroutine[Any, Any, _T]) -> _T | None:
        """Run ``work`` with an active status indicator and allow interruption.

        Args:
            phase: Live status label shown while ``work`` is running.
            work: Coroutine to execute as an interruptible task.

        Returns:
            Result of ``work``, or ``None`` if interrupted by the user.
        """
        task, _ = await self._follow(phase, work)
        if task.cancelled():
            self._show_notice("Interrupted", "warn")
            return None
        return task.result()

    def use_model(self, **fields: Any) -> None:
        """Rebuild the agent with updated model configuration fields.

        Preserves existing plugin instances so per-session state (permissions,
        MCP connections, sandboxes) remains intact across model switches.

        Args:
            **fields: Model configuration keys merged over ``config.agent.model``.
        """
        model = {**self.config.agent.model, **fields}
        agent = self.agent
        # Reuse existing plugins so session-scoped state is preserved across switches.
        self.agent = Agent(
            MODELS.build(model),
            agent.loop,
            agent.context,
            agent.hooks,
            agent.plugins,
            agent.system,
        )
        self.session.agent = self.agent
        self.config.agent.model = model

    # Prompt execution and live session tracking.

    async def prompt(
        self,
        text: str,
        loop: Loop | None = None,
        attachments: Sequence[str] = (),
    ) -> None:
        """Submit ``text`` and staged attachments to the active session and stream execution.

        Prepends any accumulated user shell outputs and staged attachments (from
        explicit uploads plus multimodal/rich-document ``@path`` mentions),
        drives the loop as an interruptible task, flushes partial live state on
        interruption/error, settles unanswered tool calls, and rolls back
        unstarted prompts.

        Args:
            text: User prompt string to append and process.
            loop: Optional override ``Loop`` (for example from ``/plan``), or
                ``None`` to use ``self.agent.loop``.
            attachments: Optional explicit attachment URIs/paths submitted with
                ``text``.
        """
        session, before = self.session, self.session.usage
        # Preserve shell blocks separately so an unstarted rollback restores only shell output.
        shell = tuple(self.shell)
        self.shell.clear()
        self.declined = False
        holder: list[Message] = []
        aborted_empty = False

        async def _turn() -> None:
            nonlocal aborted_empty
            ingested: list[IngestedAttachment] = []
            seen: set[str] = set()
            warnings: list[str] = []

            # Stage explicit attachments first, deduplicating identical media:// URIs.
            for item in attachments:
                try:
                    staged = await ingest_attachment(item, session, sandbox_check=True)
                    if staged.ref is not None:
                        if staged.ref.uri in seen:
                            continue
                        seen.add(staged.ref.uri)
                    ingested.append(staged)
                except Exception as error:
                    warnings.append(f"could not attach {item}: {error}")

            # Auto-attach rich @path mentions from the prompt text without duplicating uploads.
            mentions, notes = await resolve_at_attachments(text, session)
            warnings.extend(notes)
            for staged in mentions:
                if staged.ref is not None and staged.ref.uri in seen:
                    continue
                if staged.ref is not None:
                    seen.add(staged.ref.uri)
                ingested.append(staged)

            attached = tuple(block for item in ingested for block in item.blocks)
            if not text.strip() and not attached:
                aborted_empty = True
                self.shell[:0] = shell
                for warning in warnings:
                    self._show_notice(warning, "warn")
                return

            tail = (TextBlock(text),) if (text or not attached) else ()
            msg = Message("user", (*shell, *attached, *tail))
            self._show_input(text, attachments=ingested)
            for warning in warnings:
                self._show_notice(warning, "warn")
            holder.append(msg)
            session.add(msg)
            await (loop or self.agent.loop).run(session)

        task, live = await self._follow("Thinking", _turn())
        if aborted_empty:
            return
        message = holder[0] if holder else None
        shown = live.spilled or live.text.strip() or live.call
        if live.text.strip():
            self._show_reply(live.text, first=not live.spilled)
        if live.call is not None:
            self._show_call(live.call)
        note = None
        if task.cancelled():
            fallback = "Declined" if self.declined else "Interrupted"
            try:
                task.result()
            except asyncio.CancelledError as error:
                note = (str(error) or fallback, "warn")
        elif error := task.exception():
            if isinstance(error, Stop):
                note = (f"Stopped: {error.reason}", "warn")
            else:
                note = (f"{type(error).__name__}: {error}", "bad")
        settle(session.messages, self.declined)
        if note:
            self._show_notice(*note)
            if message is None or (
                session.messages and session.messages[-1] is message and not shown
            ):
                # Nothing was emitted before aborting; restore prompt and shell blocks.
                if message is not None:
                    session.messages.pop()
                self.shell[:0] = shell
                if text:
                    self._give_back(text)
        else:
            spent = Usage(
                session.usage.input - before.input, session.usage.output - before.output
            )
            self._show_end(time.monotonic() - live.started, spent)

    async def _follow(
        self, phase: str, work: Coroutine[Any, Any, _T]
    ) -> tuple[asyncio.Task[_T], Live]:
        """Run ``work`` as an interruptible task while periodically refreshing the UI.

        Args:
            phase: Initial ``Live.phase`` label displayed while running.
            work: Coroutine executed inside a tracked ``asyncio.Task``.

        Returns:
            Tuple of the completed ``asyncio.Task`` and its final ``Live`` state.
        """
        live = self.live = Live(phase=phase)
        task = self.work = asyncio.create_task(work)
        while not task.done():
            await asyncio.wait({task}, timeout=0.1)
            self.refresh()
        self.work = self.live = None
        return task, live

    async def _pick(self, pending: Pending) -> int | None:
        """Display ``pending``, pause the live phase label, and await its answer.

        Args:
            pending: Interactive question or approval prompt to resolve.

        Returns:
            Resolved option index or ``pending.escape``.
        """
        self._set_pending(pending)
        phase = self.live.phase if self.live else ""
        if self.live:
            self.live.phase = "Waiting for you"
        self.refresh()
        try:
            return await pending.answer
        finally:
            if self.live:
                self.live.phase = phase
            self._set_pending(None)
            self.refresh()

    def _set_pending(self, pending: Pending | None) -> None:
        """Update ``self.pending`` (overridden by frontends needing focus updates).

        Args:
            pending: Active ``Pending`` prompt, or ``None`` when resolved.
        """
        self.pending = pending

    # Follower callbacks driven by TerminalHook during execution.

    def model_called(self) -> None:
        """Reset live model-call buffers when a new inference request begins."""
        live = self.live
        live.phase, live.called, live.first = "Thinking", time.monotonic(), None
        live.thought, live.text, live.spilled = "", "", False

    def model_thought(self, text: str) -> None:
        """Append streamed reasoning ``text`` to the live thinking buffer.

        Args:
            text: Incremental reasoning fragment from the model.
        """
        live = self.live
        if live is not None:
            live.phase = "Thinking"
            live.thought += text

    def model_wrote(self, text: str) -> None:
        """Buffer streamed reply text and spill finished Markdown blocks early.

        Args:
            text: Incremental visible text fragment from the model.
        """
        live = self.live
        if live is None:
            return
        if live.first is None:
            live.first = time.monotonic()
        live.phase = "Writing"
        live.text += text
        if "\n" in text and live.text.count("\n") > SPILL_LINES:
            stable, rest = split_stable(live.text)
            if stable.strip():
                first = not live.spilled
                live.text, live.spilled = rest, True
                if first and live.thought.strip():
                    self._show_thought(live.thought, self._thought_seconds())
                self._show_reply(stable, first)

    def model_replied(self, response: ModelResponse) -> None:
        """Flush any remaining thought/reply text when a model call finishes.

        Args:
            response: Completed ``ModelResponse`` with message and token usage.
        """
        live, message = self.live, response.message
        self.context = response.usage.input
        thinks = "\n\n".join(
            b.text for b in message.blocks if isinstance(b, ThinkBlock) and b.text.strip()
        )
        # If blocks already spilled during streaming, keep the buffered tail rather than
        # re-reading message.text; otherwise use message.text in case hooks edited it.
        spilled, text = live.spilled, live.text if live.spilled else message.text
        # Clear buffers before rendering so UI refreshes never duplicate finalized text.
        live.thought, live.text, live.spilled = "", "", False
        if thinks and not spilled:
            self._show_thought(thinks, self._thought_seconds())
        if text.strip():
            self._show_reply(text, first=not spilled)

    def _thought_seconds(self) -> float:
        """Return elapsed thinking seconds for the current model call.

        Returns:
            Duration from ``live.called`` to first visible text or now.
        """
        return (self.live.first or time.monotonic()) - self.live.called

    async def tool_called(self, call: ToolCallBlock, session: Session) -> None:
        """Record a running main-session tool call and compute its diff preview.

        Args:
            call: Tool invocation block emitted by the assistant.
            session: Active main ``Session`` executing the tool.
        """
        live = self.live
        live.phase, live.call, live.children = "Running", call, []
        live.change = await file_change(call.name, call.args, session)

    def tool_returned(self, result: ToolResultBlock) -> None:
        """Emit the completed tool call, result, diff, and child calls to the UI.

        Args:
            result: Final tool result block after hooks.
        """
        live = self.live
        call, change, live.call, live.change = live.call, live.change, None, None
        self._show_call(call, result, change, live.children)

    def child_called(self, call: ToolCallBlock) -> None:
        """Record a nested subagent tool invocation under the active main call.

        Args:
            call: Tool invocation block emitted inside a subagent session.
        """
        self.live.children.append((call.name, call.args))

    async def ask(self, approval: Approval) -> Answer:
        """Prompt the user to approve or decline a guarded tool call.

        Args:
            approval: Tool name, arguments, and session context requiring consent.

        Returns:
            Selected ``Answer`` decision (defaults to ``Answer.NO`` on escape).
        """
        name, args = approval.name, approval.args
        change = await file_change(name, args, approval.session)
        # _request sets escape=Answer.NO.value, so _pick always resolves to a valid Answer value.
        answer = Answer(await self._pick(self._request(name, args, change)))
        self.declined = answer is Answer.NO
        return answer


async def file_change(
    name: str, args: dict[str, Any], session: Session
) -> Change | None:
    """Compute a before/after ``Change`` snapshot for ``write_file`` or ``edit_file``.

    Args:
        name: Registered tool name being invoked.
        args: Parsed tool arguments dictionary.
        session: Active ``Session`` used to resolve file encoding and sandboxed
            reads via ``read_text``.

    Returns:
        ``Change`` preview when ``name`` is a valid plain edit/write, or
        ``None`` for non-edit tools or malformed/unresolvable arguments.
    """
    if name not in EDITS:
        return None
    tool = session.tools.get(name)
    # Unwrap GuardedTool if already wrapped so we can inspect its encoding.
    tool = getattr(tool, "tool", tool)
    encoding = getattr(tool, "encoding", "utf-8")
    try:
        before = await read_text(session, args["path"], encoding)
    except FileNotFoundError:
        if name == "edit_file":
            return None
        before = ""
    except (LookupError, OSError, TypeError, ValueError):
        # Defer reporting invalid paths or encodings to actual tool execution.
        return None
    if name == "write_file":
        content = args.get("content")
        return Change(before, content) if isinstance(content, str) else None
    old, new = args.get("old"), args.get("new")
    if isinstance(old, str) and old and isinstance(new, str) and before.count(old) == 1:
        return Change(before, before.replace(old, new, 1))
    return None


def settle(messages: list[Message], declined: bool) -> None:
    """Append synthetic error tool results for calls left open by an interrupted run.

    Model APIs reject conversation histories where an assistant ``tool_call``
    lacks a matching ``tool`` result message on subsequent turns.

    Args:
        messages: Mutable session message list updated in place.
        declined: Whether the run stopped due to user refusal rather than
            general interruption.
    """
    answered = set()
    for message in reversed(messages):
        if message.role != "tool":
            break
        answered.update(b.id for b in message.blocks if isinstance(b, ToolResultBlock))
    else:
        return
    if message.role != "assistant":
        return
    text = (
        "The user declined this call."
        if declined
        else "The user interrupted this call."
    )
    for call in message.calls:
        if call.id in answered:
            continue
        block = ToolResultBlock(call.id, (TextBlock(text),), True, call.name)
        messages.append(Message("tool", (block,)))
