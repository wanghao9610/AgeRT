# Architecture & Core Runtime

**Language:** English | [简体中文](architecture.zh-CN.md) · [Back to README](../../../README.md)

AgeRT is organized by role into packages: `agert.app` holds the front ends, `agert.core` is the runtime kernel, `agert.plugins` holds the built-in extensions, and `agert.configs` holds typed configuration dataclasses.

## Contents

- [Mental Model](#mental-model)
- [How One Turn Runs](#how-one-turn-runs)
- [Core Execution Primitives](#core-execution-primitives)
  - [`Agent` and `Session`](#agent-and-session)
  - [Message Model (`agert.core.message`)](#message-model-agertcoremessage)
  - [Loops (`agert.core.loop`)](#loops-agertcoreloop)
  - [Context Policies (`agert.core.context`)](#context-policies-agertcorecontext)
  - [Lifecycle Hooks (`agert.core.hook`)](#lifecycle-hooks-agertcorehook)
- [Lazy Registry Mechanism (`agert.core.registry`)](#lazy-registry-mechanism-agertcoreregistry)
- [Architectural Invariants](#architectural-invariants)

## Mental Model

`agert.core` handles only turn orchestration, context compilation, lifecycle hooks, and component lookup. Everything else (tools, sandboxes, permissions, slash commands, subagents, MCP clients, skills, memory, search, media, tool-call parsers, and replay) lives outside the core as a `Plugin`.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../../srcs/agert-architecture-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="../../srcs/agert-architecture-light.svg">
  <img alt="AgeRT four-layer microkernel architecture: Front Ends, Minimal Core Runtime, Lazy Registry Bus, and Pluggable Ecosystem" src="../../srcs/agert-architecture-light.svg">
</picture>

## How One Turn Runs

From configuration load to session teardown, a run follows four stages:

```text
1. Agent.build(cfg)
   └─ Resolves model, loop, context, hooks, and plugins through lazy registries -> immutable Spec

2. async with agent.session() as session:
   ├─ Copies agent.hooks onto the session
   ├─ For each Plugin in config order:
   │    shallow-copies the plugin -> registers plugin.close() on AsyncExitStack -> awaits plugin.setup(session)
   └─ Emits HookPoint.START

3. Loop repeats Session.step() until the model returns no tool calls (or a hook raises Stop):
   ├─ Context.compile(session) prepares the request (CompactContext may emit HookPoint.BEFORE_SUMMARY)
   ├─ HookPoint.BEFORE_MODEL  ──▶  Model.generate()  ──▶  HookPoint.AFTER_MODEL  (records usage)
   ├─ For each ToolCallBlock:
   │    HookPoint.BEFORE_TOOL ──▶  tool.execute()    ──▶  HookPoint.AFTER_TOOL   (appends ToolResultBlock)
   └─ Increments session.turn and emits HookPoint.TURN_END

4. Session exit
   ├─ Emits HookPoint.ERROR if an exception other than Stop escapes
   ├─ Emits HookPoint.END
   └─ Runs registered plugin.close() callbacks in reverse setup order (LIFO)
```

## Core Execution Primitives

### `Agent` and `Session`

- `Agent.build(cfg)` accepts an `AgentConfig` or plain `dict`, builds `model`, `loop`, `context`, `hooks`, and `plugins` through their registries, and freezes them in `Spec`.
- `await agent.run(prompt, session=None, *, attachments=())` runs one prompt (with optional file, image, video, or document attachments) and returns a `RunResult(message, messages, usage, turns, stop)`.
- `Session` holds per-run state: `id`, `messages`, `turn`, `usage`, `tool_calls`, `tools`, `hooks`, `contributors`, and `resources`. Because `Agent` holds no conversation state, one instance can serve concurrent sessions.

### Message Model (`agert.core.message`)

A conversation is a list of `Message` objects, each with a `role` and a tuple of immutable `Block` items:

| Block | Purpose |
| --- | --- |
| `TextBlock` | Plain text of a prompt or reply |
| `ThinkBlock` | Reasoning text; `meta` carries opaque provider data (such as thought signatures) back on later turns |
| `ToolCallBlock` | Tool call requested by the model (`id`, `name`, `args`, `meta`) |
| `ToolResultBlock` | Tool output blocks linked to a call by `id`, with an `is_error` flag |
| `MediaBlock` | Reference to an `image`, `video`, or `audio` item; a `media://` URI stays a reference in history and is expanded by `MediaHook` only when a request is sent |

### Loops (`agert.core.loop`)

- `ReactLoop` (`"react"`): repeats `Session.step` until an assistant reply contains no tool calls. One step compiles the request via `Context`, calls `Model.generate()`, and runs returned tool calls sequentially.
- `PlanLoop` (`"plan"`): runs a first step with tools disabled and `instruction` appended, then hands over to `ReactLoop`. The plan stays in history; the temporary `instruction` does not.

### Context Policies (`agert.core.context`)

- `FullContext` (`"full"`): sends the whole history.
- `WindowContext` (`"window"`): keeps the first user message and the most recent messages, up to `max_messages`. The latest tool call and its result are never split, even if keeping the pair exceeds the limit.
- `CompactContext` (`"compact"`): estimates text and tool payloads from UTF-8 JSON byte length (`bytes_per_token`, default `3.0`) and charges `MediaBlock` items by modality instead of URI or base64 length. Above `max_tokens`, it emits `HookPoint.BEFORE_SUMMARY` and asks the model to summarize older turns, keeping the latest `keep` messages, media blocks, and tool call/result pairs intact.

### Lifecycle Hooks (`agert.core.hook`)

`Hooks.emit(point, session, data)` calls subscribed hooks in ascending `priority` order (default `100`). At replaceable points, returning a non-`None` value replaces `data`. Raising `Stop(reason)` ends the run normally and records `reason` in `RunResult.stop`.

| `HookPoint` | Value | Replaceable | When it fires |
| --- | --- | --- | --- |
| `START` | `"start"` | No | After all plugins finish `setup` |
| `BEFORE_SUMMARY` | `"before_summary"` | Yes | Before `CompactContext` sends a summarization request |
| `BEFORE_MODEL` | `"before_model"` | Yes | Before each `Model.generate()` call |
| `AFTER_MODEL` | `"after_model"` | Yes | After `Model.generate()` returns |
| `BEFORE_TOOL` | `"before_tool"` | Yes | Before each tool call runs |
| `AFTER_TOOL` | `"after_tool"` | Yes | After a tool call completes or raises |
| `TURN_END` | `"turn_end"` | No | At the end of each `Session.step` |
| `ERROR` | `"error"` | No | When an exception other than `Stop` leaves the session |
| `END` | `"end"` | No | On every session exit, before plugins close |

Built-in hooks:

- `BudgetHook` (`"budget"`): enforces `max_turns`, `max_tokens`, and `max_tool_calls`, raising `Stop(reason)` when a limit is hit.
- `TraceHook` (`"trace"`): appends events and `TURN_END` snapshots to a JSONL file under a file lock; `ReplayPlugin` (`"replay"`) resumes a session from that file.
- `MediaHook` (`"media"`): attached by `MediaPlugin` to expand `media://` references before outgoing model or summary calls, downscaling images and adapting videos to native `video_url` or sampled JPEG frames per model capability.

## Lazy Registry Mechanism (`agert.core.registry`)

All pluggable component families use a `Registry`:

- **Lazy imports**: each registry imports the modules in `locations` on first lookup, so optional packages (`anthropic`, `mcp`, `aiohttp`, `Pillow`, `av`, `pypdf`) stay unloaded unless selected.
- **Dotted-path lookup**: a `type` value may be a registered key (such as `"deepseek"` or `"sandbox"`) or a dotted Python path (`"my_pkg.my_module.MyPlugin"`), imported dynamically on lookup.
- **Import diagnostics**: failed lazy imports are recorded and included in lookup errors alongside the list of registered keys.

<details>
<summary>Built-in registries and build modes (<code>build_from_cfg</code> vs. <code>build_flat</code>)</summary>

| Registry | Built-in keys | Lazy import locations |
| --- | --- | --- |
| `MODELS` | Cloud API backends (plus `mock`), `sglang` + family variants, `vllm` + family variants | `agert.core.model` |
| `LOOPS` | `react`, `plan` | `agert.core.loop` |
| `CONTEXTS` | `full`, `window`, `compact` | `agert.core.context` |
| `HOOKS` | `budget`, `trace`, `media` | `agert.core.hook`, `agert.plugins.media` |
| `PLUGINS` | `cli`, `mcp`, `media`, `memory`, `parser`, `replay`, `sandbox`, `search`, `skill`, `subagent`, `tool` | `agert.plugins.*` |
| `TOOLS` | `bash`, `python`, `read_file`, `write_file`, `edit_file`, `read_document`, `read_image`, `read_video` | `agert.plugins.tool` |
| `SANDBOXES` | `local`, `docker` | `agert.plugins.sandbox` |
| `PARSERS` | `hermes`, `qwen` | `agert.plugins.parser` |
| `SEARCHES` | `local` | `agert.plugins.search` |
| `MEMORIES` | `dict`, `vector` | `agert.plugins.memory` |
| `COMMANDS` | Slash commands (`help`, `clear`, `compact`, `model`, ...) | `agert.plugins.cli` |
| `SKILLS`, `MEDIAS`, `MCPS` | None; reserved for custom registrations | `agert.plugins.skill`, `agert.plugins.media`, `agert.plugins.mcp` |
| `AGENTS`, `MESSAGES` | None; reserved for custom registrations | — |

Registries build instances with one of two functions:

- `build_from_cfg` (default): recursively builds nested `{"type": ...}` dicts, lists, and tuples through the same registry.
- `build_flat` (`MODELS`, `PLUGINS`): passes nested dicts through unchanged, because a plugin's nested configs (`sandbox`, `tools`, `store`) belong to other registries and a model's nested dicts (`response_format`) are plain data.

</details>

## Architectural Invariants

- **Partial-setup cleanup**: `Session.__aenter__` pushes `plugin.close` onto its `AsyncExitStack` before calling `plugin.setup(session)`, so an error mid-setup still closes every plugin already entered.
- **No import cycle through configuration**: `agert.configs` mirrors runtime constructors as dataclasses with `to_dict()` / `from_dict()` and imports `agert.plugins`; `agert.core` never imports `agert.configs`.
- **Tool exceptions return to the model**: an uncaught exception inside `tool.execute()` is turned into an error `ToolResultBlock` (`is_error=True`) rather than aborting the session.

---

**Previous:** [Getting Started](getting-started.md) · **Next:** [Plugins & Extension Guide](plugins-and-extension.md)
