"""Programmatic Python SDK for multi-turn, single-shot, and streaming agent runs.

Provides ``Client`` (an async context manager implementing ``Follower`` for
multi-turn conversations), ``Run`` (an awaitable and async-iterable handle for a
single prompt execution), ``FollowPlugin`` (lightweight observer plugin when
the agent does not configure ``cli``), ``load_config``, ``run``, and
``stream``.
"""

from __future__ import annotations

import asyncio
import copy
from typing import TYPE_CHECKING, Any, TypeVar

from agert.app.base import settle
from agert.core import Agent
from agert.core.agent.base import _prompt_message
from agert.core.config import AgentConfig
from agert.core.hook import Stop
from agert.core.message import Block, Message, ThinkBlock
from agert.core.model.schema import Usage
from agert.core.session import Event, RunResult
from agert.plugins.cli import Answer, CLIPlugin, Follower, Permission, TerminalHook
from agert.plugins.media.ingest import build_user_message
from agert.plugins.replay import ReplayPlugin, Tape
from agert.plugins.subagent import DEPTH
from agert.plugins.tool import Tool, ToolPlugin, tool
from agert.utils.files.persistence import read_config
from agert.utils.process.callbacks import resolve

from .schema import EventKind, RunError

if TYPE_CHECKING:
    from collections.abc import (
        AsyncIterator,
        Awaitable,
        Callable,
        Coroutine,
        Generator,
        Iterable,
        Sequence,
    )
    import os
    from types import TracebackType

    from agert.core.hook import Hook
    from agert.core.message import ToolCallBlock, ToolResultBlock
    from agert.core.model.schema import ModelResponse
    from agert.core.plugin import Plugin
    from agert.core.session import Session
    from agert.plugins.cli import Approval, Mode
    from agert.plugins.media.ingest import AttachmentInput

_T = TypeVar("_T")


def load_config(path: str | os.PathLike[str]) -> AgentConfig:
    """Read an ``AgentConfig`` from an agent or interface JSON config file.

    Supports ``${NAME}`` and ``${NAME:-}`` environment variable interpolation via
    ``read_config``. If the JSON top-level object wraps an ``"agent"`` section
    (such as a CLI, Web, or MCP config), that nested section is extracted.

    Args:
        path: Filesystem path to the JSON configuration file.

    Returns:
        Parsed ``AgentConfig`` instance ready for ``Agent.build`` or
        ``Client``.
    """
    data = read_config(path)
    return AgentConfig.from_dict(data.get("agent", data))


class Client(Follower):
    """Multi-turn programmatic conversation client managed with ``async with``.

    Implements ``Follower`` to capture model output, tool calls, and approval
    requests from the underlying ``Session`` and expose them as ``Event``
    streams on ``Run`` objects.

    Attributes:
        approve: Optional synchronous or asynchronous approval callback invoked
            for tool calls requiring confirmation.
        agent: Assembled ``Agent`` configured with cloned/attached follower
            plugins, extra tools, extra hooks, and optional replay plugin.
        session: Active ``Session`` entered by ``__aenter__``, or ``None``
            before the context manager is entered.
    """

    def __init__(
        self,
        agent: Agent | AgentConfig | dict[str, Any],
        *,
        approve: Callable[[Approval], Any] | None = None,
        tools: Iterable[Tool | Callable[..., Any]] = (),
        hooks: Iterable[Hook] = (),
        resume: str | os.PathLike[str] | None = None,
        turn: int | None = None,
    ) -> None:
        """Configure a conversation client around an agent or agent config.

        Args:
            agent: Pre-built ``Agent``, ``AgentConfig``, or equivalent config
                dictionary.
            approve: Optional callback receiving an ``Approval`` and returning
                ``True``, an ``Answer``, or any other value to decline (may be
                async). Exceptions raised here abort the run and re-raise via
                ``RunError``. When the agent has a ``cli`` plugin, only calls
                left open by its permissions invoke ``approve`` (defaulting to
                refusal if ``None``); otherwise all calls ask when ``approve``
                is provided and auto-run when ``None``.
            tools: Extra ``Tool`` objects or Python callables converted via
                ``@tool`` and appended to the agent's plugins.
            hooks: Additional lifecycle ``Hook`` objects appended after the
                agent's configured hooks.
            resume: Optional ``TraceHook`` JSONL file path; resumes from the
                first recorded session in that file.
            turn: Turn number within the traced session to resume from, or
                ``None`` to resume from its final checkpoint.
        """
        if not isinstance(agent, Agent):
            agent = Agent.build(agent)
        self.approve: Callable[[Approval], Any] | None = approve
        plugins = [self._follow(plugin) for plugin in agent.plugins]
        if not any(isinstance(plugin, CLIPlugin) for plugin in plugins):
            plugins.append(FollowPlugin(self, "ask" if approve else "auto"))
        if tools:
            plugins.append(ToolPlugin([t if isinstance(t, Tool) else tool(t) for t in tools]))
        if resume is not None:
            if turn is None:
                turn = Tape.load(resume).checkpoint().turn
            plugins.append(ReplayPlugin(resume, turn))
        self.agent: Agent = Agent(
            agent.model, agent.loop, agent.context, (*agent.hooks, *hooks), plugins, agent.system
        )
        self.session: Session | None = None
        self._open: bool = False
        self._run: Run | None = None
        self._declined: bool = False
        # Stores an exception raised by ``approve`` so _finish aborts the run.
        self._error: BaseException | None = None
        # Tracks whether streaming deltas already emitted text/thinking for this call.
        self._wrote: bool = False
        self._thought: bool = False

    def _follow(self, plugin: Plugin) -> Plugin:
        """Clone a ``CLIPlugin`` bound to this client so clients never share UI state.

        Args:
            plugin: Configured plugin from the source ``Agent``.

        Returns:
            Unchanged ``plugin`` if not a ``CLIPlugin``, otherwise a shallow
            copy with a fresh ``Permission`` and ``terminal = self``.
        """
        if not isinstance(plugin, CLIPlugin):
            return plugin
        permission, plugin = plugin.permission, copy.copy(plugin)
        plugin.permission = Permission(permission.mode, permission.initial)
        plugin.terminal = self
        return plugin

    async def __aenter__(self) -> Client:
        """Open and enter the backing agent ``Session``.

        Returns:
            This ``Client`` instance ready for ``send`` calls.
        """
        session = self.agent.session()
        await session.__aenter__()
        self.session, self._open = session, True
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Interrupt any active run and close the backing ``Session``.

        Unwraps ``RunError`` to its underlying ``__cause__`` before forwarding
        exit arguments to ``Session.__aexit__`` so session error hooks observe
        the original failure.

        Args:
            exc_type: Exception class if exiting due to an error, or ``None``.
            error: Exception instance if exiting due to an error, or ``None``.
            traceback: Exception traceback if exiting due to an error, or
                ``None``.
        """
        self._open = False
        if isinstance(error, RunError) and error.__cause__ is not None:
            error = error.__cause__
            exc_type, traceback = type(error), error.__traceback__
        try:
            await self.interrupt()
        finally:
            await self.session.__aexit__(exc_type, error, traceback)

    @property
    def messages(self) -> tuple[Message, ...]:
        """Return an immutable snapshot of all messages recorded in the session.

        Returns:
            Tuple of ``Message`` objects from the current ``Session``.
        """
        return tuple(self.session.messages)

    @property
    def usage(self) -> Usage:
        """Return cumulative token usage across the entire session.

        Returns:
            Aggregate ``Usage`` recorded on the current ``Session``.
        """
        return self.session.usage

    def send(
        self,
        prompt: str | Sequence[Block],
        *,
        attachments: Sequence[AttachmentInput] = (),
    ) -> Run:
        """Start an agent run for ``prompt`` and return its ``Run`` handle.

        Args:
            prompt: User prompt string or explicit ``Sequence[Block]`` appended
                to the session history.
            attachments: Optional sequence of attachments (local file paths,
                ``MediaBlock`` objects, ``Attachment`` payloads, or
                ``(bytes, mime[, name])`` tuples) staged through the shared
                media ingestion pipeline.

        Returns:
            ``Run`` object that can be streamed via ``async for`` and/or awaited
            for a ``RunResult``.

        Raises:
            RuntimeError: If the client has not been entered via ``async with``
                or another run is still in progress.
        """
        if not self._open:
            raise RuntimeError("the client is not open; use it in async with")
        if self._run is not None and not self._run.task.done():
            raise RuntimeError("the client is at work; await its run or interrupt it first")
        session = self.session
        self._declined, self._error, self._wrote = False, None, False
        if not attachments:
            message = _prompt_message(prompt)
            session.add(message)
            holder: list[Message] = [message]
            work = asyncio.create_task(self.agent.loop.run(session))
        else:
            # Record the built user message only after staging succeeds so _finish
            # knows whether to roll back session.messages on early abort.
            holder = []
            items = tuple(attachments)

            async def _run_attached() -> Message:
                """Stage attachments, append the user message, and run the loop."""
                msg = await build_user_message(prompt, session, items)
                holder.append(msg)
                session.add(msg)
                return await self.agent.loop.run(session)

            work = asyncio.create_task(_run_attached())
        self._run = Run(work, self._finish(work, holder, session.usage, session.turn))
        return self._run

    async def interrupt(self) -> None:
        """Cancel the currently active run, if any, leaving prior turns intact."""
        if self._run is not None:
            if not self._run.task.done():
                await self._run.stop()
            elif not self._run.task.cancelled():
                self._run.task.exception()

    async def _finish(
        self,
        work: asyncio.Task[Message],
        holder: list[Message],
        usage: Usage,
        turn: int,
    ) -> RunResult:
        """Await ``work``, reconcile incomplete history, and emit the final result.

        Args:
            work: Background task running ``agent.loop.run(session)``.
            holder: Single-element list receiving the initial user ``Message``
                once appended (empty if attachment ingestion failed before append).
            usage: Session ``Usage`` snapshot captured before the run began.
            turn: Session turn counter captured before the run began.

        Returns:
            ``RunResult`` summarizing the assistant reply, full transcript,
            delta token usage, completed turns, and stop reason.

        Raises:
            RunError: If the loop task or approval callback raised an exception
                other than ``Stop`` or cancellation.
        """
        await asyncio.wait({work})
        session, stop, error = self.session, "", self._error
        if work.cancelled():
            stop = "declined" if self._declined else "interrupted"
        elif isinstance(work.exception(), Stop):
            stop = work.exception().reason
        else:
            error = error or work.exception()
        settle(session.messages, self._declined)
        message = holder[0] if holder else None
        reply = None
        if message is not None:
            for last in reversed(session.messages):
                if last is message:
                    break
                if last.role == "assistant":
                    reply = last
                    break
            if (
                (stop or error)
                and session.messages
                and session.messages[-1] is message
                and not self._wrote
            ):
                # Roll back the user prompt when nothing was produced before stopping.
                session.messages.pop()
        result = RunResult(
            reply,
            self.messages,
            Usage(session.usage.input - usage.input, session.usage.output - usage.output),
            session.turn - turn,
            "error" if error else stop,
        )
        if error:
            raise RunError(error, result) from error
        self._tell(EventKind.END, result)
        return result

    def _tell(self, kind: EventKind, data: Any) -> None:
        """Enqueue a run ``Event`` onto the active ``Run`` event queue.

        Args:
            kind: Discriminator tag describing ``data``.
            data: Event payload corresponding to ``kind``.
        """
        self._run.events.put_nowait(Event(kind, self.session.turn, data))

    # Follower callbacks driven by TerminalHook during execution.

    def model_called(self) -> None:
        """Reset per-call streaming flags when a new model request begins."""
        self._wrote = self._thought = False

    def model_thought(self, text: str) -> None:
        """Emit a ``THOUGHT`` event for streamed or complete reasoning text.

        Args:
            text: Reasoning fragment or full thinking trace from the model.
        """
        self._thought = True
        self._tell(EventKind.THOUGHT, text)

    def model_wrote(self, text: str) -> None:
        """Emit a ``TEXT`` event for streamed or complete assistant reply text.

        Args:
            text: Visible reply fragment or full text from the model.
        """
        self._wrote = True
        self._tell(EventKind.TEXT, text)

    def model_replied(self, response: ModelResponse) -> None:
        """Backfill ``THOUGHT`` / ``TEXT`` events for non-streaming model backends.

        Args:
            response: Completed ``ModelResponse`` returned at the end of a call.
        """
        # Non-streaming models deliver complete blocks only in the final response.
        message = response.message
        thinks = [b.text for b in message.blocks if isinstance(b, ThinkBlock) and b.text.strip()]
        if thinks and not self._thought:
            self.model_thought("\n\n".join(thinks))
        if message.text and not self._wrote:
            self.model_wrote(message.text)

    async def tool_called(self, call: ToolCallBlock, session: Session) -> None:
        """Emit ``TOOL_CALL`` and yield once so stream consumers see it pre-approval.

        Args:
            call: Tool invocation block emitted by the assistant.
            session: Active main ``Session`` executing the tool.
        """
        self._tell(EventKind.TOOL_CALL, call)
        # Yield to the event loop so stream consumers receive TOOL_CALL before ask() runs.
        await asyncio.sleep(0)

    def tool_returned(self, result: ToolResultBlock) -> None:
        """Emit a ``TOOL_RESULT`` event after a main-session tool completes.

        Args:
            result: Completed tool output block.
        """
        self._tell(EventKind.TOOL_RESULT, result)

    def child_called(self, call: ToolCallBlock) -> None:
        """Emit a ``CHILD_CALL`` event when a nested subagent invokes a tool.

        Args:
            call: Tool invocation block emitted inside a subagent session.
        """
        self._tell(EventKind.CHILD_CALL, call)

    async def ask(self, approval: Approval) -> Answer:
        """Invoke the configured ``approve`` callback and translate its decision.

        Args:
            approval: Pending tool call metadata and active session context.

        Returns:
            ``Answer`` decision governing whether the tool executes, remembers
            permission, or cancels the run.
        """
        answer = Answer.NO
        try:
            if self.approve is not None:
                value = await resolve(self.approve(approval))
                if isinstance(value, Answer):
                    answer = value
                elif value is True:
                    # Require exact True so truthy strings like "no" never auto-approve.
                    answer = Answer.YES
        except Exception as error:
            # Surface callback errors to the caller rather than feeding them back to the model.
            self._error = error
        self._declined = answer is Answer.NO
        return answer


class FollowPlugin(CLIPlugin):
    """Minimal ``CLIPlugin`` installed automatically when an agent lacks ``cli``.

    Attaches ``TerminalHook`` for event forwarding and permission guarding
    without adding environment prompt contributors.
    """

    def __init__(self, client: Client, mode: Mode | str) -> None:
        """Initialize the internal follower plugin bound to ``client``.

        Args:
            client: ``Client`` instance acting as the session ``Follower``.
            mode: Permission policy mode (``"ask"`` when ``approve`` is set,
                ``"auto"`` otherwise).
        """
        super().__init__(mode, allow=())
        self.terminal = client

    async def setup(self, session: Session) -> None:
        """Install ``TerminalHook`` without adding CLI environment prompt text.

        Args:
            session: Newly entered root or subagent ``Session``.
        """
        if not session.resources.get(DEPTH):
            self.permission.reset()
        session.hooks.add(TerminalHook(self), priority=1000)


class Run:
    """Handle for an in-flight ``Client.send`` execution.

    Supports streaming ``Event`` objects via ``async for`` and retrieving the
    final ``RunResult`` via ``await`` (or both in sequence). Cancelling an
    ``await`` or ``__anext__`` stops the underlying work; breaking out of an
    ``async for`` loop early leaves the run executing until awaited or
    interrupted.

    Attributes:
        work: Background task executing ``agent.loop.run(session)``.
        events: Bounded-free FIFO queue carrying ``Event`` instances terminated
            by a ``None`` sentinel when ``task`` finishes.
        task: Wrapper task running ``Client._finish`` to produce ``RunResult``.
    """

    def __init__(
        self,
        work: asyncio.Task[Message],
        finish: Coroutine[Any, Any, RunResult],
    ) -> None:
        """Create the run coordinator from the loop task and finalizer coroutine.

        Args:
            work: Running task executing the agent loop.
            finish: Coroutine awaiting ``work``, settling history, and building
                ``RunResult``.
        """
        self.work: asyncio.Task[Message] = work
        self.events: asyncio.Queue[Event | None] = asyncio.Queue()
        self.task: asyncio.Task[RunResult] = asyncio.create_task(finish)
        # Push a None sentinel once _finish completes so iteration terminates cleanly.
        self.task.add_done_callback(lambda _: self.events.put_nowait(None))
        self._over: bool = False

    async def stop(self) -> None:
        """Cancel the loop task and wait for finalization to settle history."""
        self.work.cancel()
        waiter = asyncio.create_task(asyncio.wait({self.task}))
        interrupted = False
        # Shield waiting against repeated cancellations (such as anyio cancel
        # scopes) so finalization finishes settling history before returning.
        while not waiter.done():
            try:
                await asyncio.shield(waiter)
            except asyncio.CancelledError:
                interrupted = True
        if not self.task.cancelled():
            self.task.exception()
        if interrupted:
            raise asyncio.CancelledError

    def __await__(self) -> Generator[Any, None, RunResult]:
        """Await the completed ``RunResult`` (cancelling stops the run).

        Returns:
            Generator protocol object driving ``_result``.
        """
        return self._result().__await__()

    async def _result(self) -> RunResult:
        """Wait for ``task`` completion and return or raise its outcome.

        Returns:
            Completed ``RunResult`` from ``Client._finish``.
        """
        await self._wait(asyncio.wait({self.task}))
        return self.task.result()

    def __aiter__(self) -> Run:
        """Return ``self`` as an async iterator of ``Event`` items."""
        return self

    async def __anext__(self) -> Event:
        """Yield the next ``Event`` or raise ``StopAsyncIteration`` when done.

        Returns:
            Next ``Event`` emitted by the active run.

        Raises:
            StopAsyncIteration: After ``END`` is emitted or all events drain.
            RunError: If the run terminated with an error.
        """
        event = None if self._over else await self._wait(self.events.get())
        if event is not None:
            return event
        if not self._over:
            self._over = True
            # Propagate RunError (if any) once the None sentinel is reached.
            self.task.result()
        raise StopAsyncIteration

    async def _wait(self, awaitable: Awaitable[_T]) -> _T:
        """Await ``awaitable``, stopping the underlying run if cancelled.

        Args:
            awaitable: Queue read or task wait awaitable.

        Returns:
            Result produced by ``awaitable``.

        Raises:
            asyncio.CancelledError: Re-raised after ``stop()`` finishes cleanup.
        """
        try:
            return await awaitable
        except asyncio.CancelledError:
            await self.stop()
            raise


async def run(
    prompt: str | Sequence[Block],
    agent: Agent | AgentConfig | dict[str, Any],
    *,
    attachments: Sequence[AttachmentInput] = (),
    **options: Any,
) -> RunResult:
    """Run a single prompt in a temporary ``Client`` session and return its result.

    Args:
        prompt: User prompt string or ``Sequence[Block]`` to execute.
        agent: Pre-built ``Agent``, ``AgentConfig``, or config dictionary.
        attachments: Optional sequence of attachments staged for the prompt.
        **options: Keyword arguments forwarded to ``Client`` (such as
            ``approve``, ``tools``, ``hooks``, ``resume``, or ``turn``).

    Returns:
        Completed ``RunResult`` from the single-prompt session.
    """
    async with Client(agent, **options) as client:
        return await client.send(prompt, attachments=attachments)


async def stream(
    prompt: str | Sequence[Block],
    agent: Agent | AgentConfig | dict[str, Any],
    *,
    attachments: Sequence[AttachmentInput] = (),
    **options: Any,
) -> AsyncIterator[Event]:
    """Run a single prompt in a temporary ``Client`` session and yield events.

    Args:
        prompt: User prompt string or ``Sequence[Block]`` to execute.
        agent: Pre-built ``Agent``, ``AgentConfig``, or config dictionary.
        attachments: Optional sequence of attachments staged for the prompt.
        **options: Keyword arguments forwarded to ``Client`` (such as
            ``approve``, ``tools``, ``hooks``, ``resume``, or ``turn``).

    Yields:
        ``Event`` instances produced during the run up to and including
        ``EventKind.END``.
    """
    async with Client(agent, **options) as client:
        async for event in client.send(prompt, attachments=attachments):
            yield event
