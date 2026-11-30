"""Runtime state and single-step execution loop for a single agent session.

This module defines ``Session``, the mutable execution container created for
one run of an ``Agent``. It owns conversation history, token usage counters,
registered tools, lifecycle hooks, system-prompt contributors, plugin-owned
resources, and the async context-manager lifecycle that prepares and tears down
plugins around a run.
"""

from __future__ import annotations

import copy
from contextlib import AsyncExitStack
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from agert.core.hook.base import Hooks
from agert.core.hook.schema import HookPoint, Stop
from agert.core.loop.schema import StepResult
from agert.core.message import Message, TextBlock, ToolCallBlock, ToolResultBlock
from agert.core.model.schema import ModelRequest, Usage
from agert.core.plugin.schema import Contributor, SessionTool

if TYPE_CHECKING:
    from types import TracebackType

    from agert.core.agent.base import Agent
    from agert.core.context.base import Context
    from agert.core.model.base import Model


class Session:
    """Mutable runtime state and execution driver for one agent run.

    A ``Session`` binds an immutable ``Agent`` specification to per-run mutable
    state (messages, turn count, usage totals, session-scoped plugin copies,
    tools, hooks, and arbitrary plugin resources). Entering the session as an
    async context manager initializes per-session plugin copies and emits
    ``HookPoint.START``; exiting emits ``HookPoint.ERROR`` (on non-``Stop``
    exceptions) and ``HookPoint.END`` before closing plugins in reverse setup
    order.

    Attributes:
        id: Unique hexadecimal identifier generated for this session instance.
        agent: Assembled ``Agent`` specification backing this session.
        messages: Chronological list of ``Message`` objects recorded so far.
        turn: Number of completed ``step`` invocations in this session.
        usage: Cumulative token ``Usage`` across all model calls in the session.
        tool_calls: Total count of tool invocations dispatched by ``_call``.
        tools: Mapping from tool name to registered ``SessionTool`` instances.
        hooks: Session-local ``Hooks`` dispatcher populated from ``agent.hooks``
            and any hooks added by plugins during ``setup``.
        contributors: Async callables returning extra text appended to the
            compiled system prompt.
        resources: Shared scratchpad dictionary keyed by plugin/feature name for
            cross-component state within the session.
    """

    def __init__(self, agent: Agent) -> None:
        """Initialize an unopened session for the given agent specification.

        Args:
            agent: Assembled ``Agent`` whose model, context, hooks, and plugins
                configure this session.
        """
        self.id: str = uuid4().hex
        self.agent: Agent = agent
        self.messages: list[Message] = []
        self.turn: int = 0
        self.usage: Usage = Usage()
        self.tool_calls: int = 0
        self.tools: dict[str, SessionTool] = {}
        self.hooks: Hooks = Hooks()
        self.contributors: list[Contributor] = []
        self.resources: dict[str, Any] = {}
        # Tracks per-session plugin close callbacks in LIFO order.
        self._closers: AsyncExitStack = AsyncExitStack()
        self._entered: bool = False

    @property
    def model(self) -> Model:
        """Return the model instance configured on the parent agent."""
        return self.agent.model

    @property
    def context(self) -> Context:
        """Return the context compiler configured on the parent agent."""
        return self.agent.context

    async def __aenter__(self) -> Session:
        """Register hooks, shallow-copy and initialize plugins, and emit START.

        Each plugin is shallow-copied before ``setup`` so concurrent sessions of
        the same ``Agent`` never share mutable per-session plugin state. If any
        hook or plugin raises during setup, ``__aexit__`` is invoked manually to
        unwind already-registered closers before re-raising.

        Returns:
            The initialized ``Session`` instance itself.

        Raises:
            RuntimeError: If this session has already been entered.
            BaseException: Any exception raised while setting up plugins or
                emitting ``HookPoint.START`` after cleanup has run.
        """
        if self._entered:
            raise RuntimeError("session has already been entered")
        self._entered = True
        try:
            for hook in self.agent.hooks:
                self.hooks.add(hook)
            for plugin in self.agent.plugins:
                # Sessions of one agent may run concurrently, so each session
                # works on its own shallow copy of the plugin.
                plugin = copy.copy(plugin)
                # Push close before setup so cleanup still runs on partial setup.
                self._closers.push_async_callback(plugin.close)
                await plugin.setup(self)
            await self.hooks.emit(HookPoint.START, self)
        except BaseException as error:
            # __aexit__ is not called automatically when __aenter__ fails.
            await self.__aexit__(type(error), error, error.__traceback__)
            raise
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Emit session teardown hooks and close all initialized plugins.

        ``Stop`` signals represent hook-requested normal termination and are
        therefore excluded from ``HookPoint.ERROR``. Plugin closers always run
        in reverse registration order inside the ``finally`` block.

        Args:
            exc_type: Exception class if the ``async with`` block exited due to
                an exception, otherwise ``None``.
            error: Exception instance raised inside the block, if any.
            traceback: Traceback associated with ``error``, if any.
        """
        try:
            try:
                if isinstance(error, Exception) and not isinstance(error, Stop):
                    await self.hooks.emit(HookPoint.ERROR, self, error)
            finally:
                await self.hooks.emit(HookPoint.END, self)
        finally:
            await self._closers.aclose()

    def add_tool(self, tool: SessionTool) -> None:
        """Register a tool on this session by unique name.

        Args:
            tool: ``SessionTool`` implementation exposed to the model and
                invoked when matching tool calls arrive.

        Raises:
            ValueError: If a tool with the same ``tool.name`` is already
                registered on this session.
        """
        if tool.name in self.tools:
            raise ValueError(f"duplicate tool: {tool.name!r}")
        self.tools[tool.name] = tool

    def add_contributor(self, fn: Contributor) -> None:
        """Register an async contributor whose output joins the system prompt.

        Args:
            fn: Async callable accepting this ``Session`` and returning a
                system-prompt fragment string.
        """
        self.contributors.append(fn)

    def add(self, message: Message) -> None:
        """Append a ``Message`` to the session's conversation history.

        Args:
            message: Immutable ``Message`` to record in chronological order.
        """
        self.messages.append(message)

    async def step(
        self, *, instruction: str | None = None, tools: bool = True
    ) -> StepResult:
        """Execute one model-and-tools turn against the current session state.

        Compiles the context view, optionally appends an ephemeral per-step user
        instruction, emits ``BEFORE_MODEL`` / calls ``model.generate`` / emits
        ``AFTER_MODEL``, records assistant output (stripping tool calls when
        ``tools=False``), dispatches each tool call sequentially, increments
        ``turn``, and emits ``TURN_END``.

        Args:
            instruction: Optional transient user instruction appended only to
                this model request without mutating ``self.messages``.
            tools: Whether registered tool schemas are advertised to the model
                and returned tool calls are retained and executed.

        Returns:
            ``StepResult`` containing the final assistant ``Message`` for this
            step and ``done=True`` when the message contains no tool calls.
        """
        view = await self.context.compile(self)
        messages = view.messages
        if instruction:
            messages = (*messages, Message.of("user", instruction))
        request = ModelRequest(view.system, messages, view.tools if tools else ())
        request = await self.hooks.emit(HookPoint.BEFORE_MODEL, self, request)
        response = await self.model.generate(request)
        try:
            response = await self.hooks.emit(HookPoint.AFTER_MODEL, self, response)
        finally:
            # Always account for tokens spent even if an AFTER_MODEL hook raises.
            self.usage += response.usage
        message = response.message
        if tools or not message.calls:
            self.add(message)
        else:
            # Strip unexpected tool calls when tools were disabled for this step.
            message = Message(
                message.role, [b for b in message.blocks if not isinstance(b, ToolCallBlock)]
            )
            # A tool-only reply leaves no visible text to send back later.
            if message.text:
                self.add(message)
        for block in message.calls:
            await self._call(block)
        self.turn += 1
        await self.hooks.emit(HookPoint.TURN_END, self, message)
        return StepResult(message, not message.calls)

    async def _call(self, block: ToolCallBlock) -> None:
        """Dispatch a single tool call block and record its tool-result message.

        Emits ``BEFORE_TOOL`` (allowing hooks to inspect or rewrite the call),
        executes the registered tool, converts unexpected exceptions into error
        ``TextBlock`` payloads rather than aborting the step, emits
        ``AFTER_TOOL``, and appends a ``"tool"`` role ``Message`` linked to
        ``block.id``.

        Args:
            block: ``ToolCallBlock`` produced by the assistant message.
        """
        call = await self.hooks.emit(HookPoint.BEFORE_TOOL, self, block)
        self.tool_calls += 1
        try:
            if call.name not in self.tools:
                raise ValueError(f"unknown tool: {call.name!r}")
            result = await self.tools[call.name].execute(call.args, self)
            blocks, is_error = result.blocks, result.is_error
        except Exception as error:
            # Surface tool failures back to the model as structured error output.
            blocks = (TextBlock(f"{type(error).__name__}: {error}"),)
            is_error = True
        result = ToolResultBlock(block.id, blocks, is_error, block.name)
        result = await self.hooks.emit(HookPoint.AFTER_TOOL, self, result)
        # Keep the recorded result anchored to the original tool call id/name,
        # preserving whatever blocks or error status AFTER_TOOL hooks produced.
        self.add(
            Message(
                "tool",
                (ToolResultBlock(block.id, result.blocks, result.is_error, block.name),),
            )
        )
