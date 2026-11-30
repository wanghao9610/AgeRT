# Plugins & Extension Guide

**Language:** English | [简体中文](plugins-and-extension.zh-CN.md) · [Back to README](../../../README.md)

AgeRT ships built-in plugins in `agert.core.registry.PLUGINS` and slash commands in `COMMANDS`. Custom tools, plugins, hooks, and models extend `Tool`, `Plugin`, `Hook`, and `Model`.

## Contents

- [How Plugins Work](#how-plugins-work)
- [Built-in Plugins (`PLUGINS`)](#built-in-plugins-plugins)
  - [Execution & Isolation](#execution--isolation)
  - [Interaction & Orchestration](#interaction--orchestration)
  - [Knowledge & Retrieval](#knowledge--retrieval)
  - [Runtime & Multimodality](#runtime--multimodality)
- [Slash Commands (`COMMANDS`)](#slash-commands-commands)
- [Extending AgeRT](#extending-agert)
  - [1. Custom Tool (`@tool`)](#1-custom-tool-tool)
  - [2. Custom `Plugin`](#2-custom-plugin)
  - [3. Custom `Hook`](#3-custom-hook)
  - [4. Custom `Model`](#4-custom-model)

## How Plugins Work

Every feature outside the core turn loop implements `agert.core.plugin.Plugin`. When a session opens via `async with agent.session() as session:`:

1. Each plugin in `AgentConfig.plugins` is **shallow-copied** so concurrent sessions do not share per-run state.
2. `plugin.close()` is registered on the session's `AsyncExitStack` before `setup` runs, guaranteeing reverse-order (LIFO) cleanup even if initialization fails partway.
3. `await plugin.setup(session)` runs in list order and attaches any combination of:
   - **Tools** (`session.add_tool(...)`)
   - **Lifecycle hooks** (`session.hooks.add(...)`)
   - **System-prompt contributors** (`session.add_contributor(...)`)
   - **Shared runtime resources** (`session.resources[...]`, such as a sandbox or media store)

## Built-in Plugins (`PLUGINS`)

Built-in plugins are grouped below by role. Full field lists are in [Configuration Reference](configuration.md#plugin-configs).

### Execution & Isolation

| `type` | Config class | Backends | What it does |
| --- | --- | --- | --- |
| `"sandbox"` | `SandboxPluginConfig` | `SANDBOXES`: `local`, `docker` | Provisions `session.resources["sandbox"]`: host subprocesses (`LocalSandbox`) or one detached container per session (`DockerSandbox`). |
| `"tool"` | `ToolPluginConfig` | `TOOLS`: `bash`, `python`, `read_file`, `write_file`, `edit_file`, `read_document`, `read_image`, `read_video` | Registers built-in shell, Python, file, and multimodal inspection tools (document outline/paginated text/PDF page rendering, lossless image cropping, video metadata and frame sampling), as well as custom `@tool` callables, on the session. |

- **Sandbox behavior**: `LocalSandbox` confines file tools to `workdir` and runs shell and Python commands with host user permissions. `DockerSandbox` starts one container per session; when a command is interrupted, it terminates the command's process group first and restarts the container only if the command does not stop. Tools read `session.resources["sandbox"]` when executed.

### Interaction & Orchestration

| `type` | Config class | Backends | What it does |
| --- | --- | --- | --- |
| `"cli"` | `CLIPluginConfig` | `COMMANDS`: built-in slash commands | Applies the tool approval policy (`ask`, `edits`, `auto`), adds working directory, OS, and date to the system prompt, and enables slash commands. |
| `"subagent"` | `SubagentPluginConfig` | — | Adds `task(prompt)` to run a prompt in a separate child session (sharing the parent's `MediaStore` and rolling token usage back to the parent), up to `max_depth` levels deep. |
| `"mcp"` | `MCPPluginConfig` | `MCPServer`: stdio or streamable HTTP | Connects to external MCP servers and exposes their tools as `<server>__<tool>`. Requires `pip install -e 'code[mcp]'`. |

### Knowledge & Retrieval

| `type` | Config class | Backends | What it does |
| --- | --- | --- | --- |
| `"skill"` | `SkillPluginConfig` | `*/SKILL.md` under `paths` | Lists each skill's `name` and `description` in the system prompt and adds `skill(name)` to load full instructions on demand. |
| `"memory"` | `MemoryPluginConfig` | `MEMORIES`: `dict`, `vector` | Adds `remember(text)` and `recall(query)` and injects up to `k` recalled entries into the system prompt before each model call. |
| `"search"` | `SearchPluginConfig` | `SEARCHES`: `local` | Adds `search(query)` over local text files (`.txt`, `.md`, and `.jsonl` by default; supports `.pdf`/`.docx`/`.pptx`/`.xlsx` when added to `suffixes` with `code[docs]`). |

### Runtime & Multimodality

| `type` | Config class | Backends | What it does |
| --- | --- | --- | --- |
| `"media"` | `MediaPluginConfig` | `MediaStore`, `MediaPolicy`, `HOOKS["media"]` | Stores attachments as compact `media://` references (in a session temp dir by default, or persisted under `root`) and attaches `MediaHook` to downscale images on send and adapt videos between native `video_url` and timestamped frames per model capability. See [Attaching Files, Images, and Videos](apps-and-recipes.md#attaching-files-images-and-videos). |
| `"parser"` | `ParserPluginConfig` | `PARSERS`: `hermes`, `qwen` | Extracts tool calls from text output for models that do not return structured tool calls. |
| `"replay"` | `ReplayPluginConfig` | `TraceHook` JSONL file | Restores the main session conversation from `path` up to `turn`. |

## Slash Commands (`COMMANDS`)

When the `cli` plugin is enabled, the built-in slash commands work in both the terminal CLI and the browser Web UI:

### Session & Export

| Command | Usage | Description |
| --- | --- | --- |
| `/help` | `/help` | Show available commands and keyboard shortcuts |
| `/status` | `/status` | Show model, endpoint, working directory, permissions, and token usage |
| `/config` | `/config` | Show active configuration with secrets redacted |
| `/clear` | `/clear` | Start a new session |
| `/export` | `/export [path]` | Write the conversation to a Markdown file |
| `/exit` | `/exit` | Leave the session |

### Context & History

| Command | Usage | Description |
| --- | --- | --- |
| `/context` | `/context` | Show an estimated token breakdown for the next model call |
| `/compact` | `/compact [what to dwell on]` | Summarize history now (requires the `compact` context policy) |
| `/rewind` | `/rewind` | Rewind conversation state to before an earlier prompt |

### Model, Reasoning & Planning

| Command | Usage | Description |
| --- | --- | --- |
| `/model` | `/model [name]` | Show the active model, or switch to another model on the same endpoint |
| `/effort` | `/effort [level]` | Show or set reasoning effort |
| `/think` | `/think [on\|off]` | Show or toggle reasoning mode |
| `/plan` | `/plan <task>` | Draft a plan for a task and run it once approved |

### Tools, Plugins & Workspace

| Command | Usage | Description |
| --- | --- | --- |
| `/tools` | `/tools` | List tools registered on the session |
| `/permissions` | `/permissions [allow <tool> \| ask <tool> \| mode <ask\|edits\|auto>]` | Show or change tool approval rules |
| `/skills` | `/skills` | List available skills |
| `/mcp` | `/mcp` | List MCP servers and their exposed tools |
| `/memory` | `/memory [remove <number>]` | List stored memories, or remove one by number |
| `/diff` | `/diff` | Show uncommitted git changes and untracked files in the working directory |

## Extending AgeRT

A registered class can be referenced by key in any JSON or dataclass config once its module is imported. Without registration, `"type"` also accepts a dotted path such as `"my_pkg.my_module.MyPlugin"`, which the registry imports on lookup.

Pick the extension point that matches the scope: `@tool` for one function, `Plugin` for bundled tools/hooks/prompts/resources, `Hook` for cross-turn lifecycle checks, and `Model` for a new model backend.

### 1. Custom Tool (`@tool`)

`@tool` derives the JSON Schema from type annotations and the docstring. A parameter annotated `session: Session` receives the active session and is omitted from the schema shown to the model:

```python
import asyncio

from agert import load_config, run, tool
from agert.core.session import Session


@tool
async def session_turns(session: Session) -> str:
    """Return the current turn count of the active session."""
    return f"Current turn: {session.turn}"


async def main() -> None:
    cfg = load_config("code/recipes/api/deepseek-v4.1-flash/sdk.json")
    result = await run("How many turns so far?", cfg, tools=[session_turns])
    print(result.message.text)


asyncio.run(main())
```

`Client(..., tools=[...])` and `ToolPluginConfig(tools=[...])` accept the same tool objects.

### 2. Custom `Plugin`

Implement `setup(session)` and, when holding external resources, `close()`. This example adds a system-prompt fragment through a contributor, an async function taking the session and returning text:

```python
from agert.core.plugin import Plugin
from agert.core.registry import PLUGINS
from agert.core.session import Session


@PLUGINS.register("greeting")
class GreetingPlugin(Plugin):
    def __init__(self, tag: str = "AgeRT") -> None:
        self.tag = tag

    async def setup(self, session: Session) -> None:
        async def contribute(session: Session) -> str:
            return f"Runtime tag: {self.tag}"

        session.add_contributor(contribute)
```

Once imported, `{"type": "greeting", "tag": "dev"}` is valid in `AgentConfig.plugins`. Because each session works on a shallow copy of the plugin, attributes assigned during `setup` stay scoped to that session.

### 3. Custom `Hook`

List subscribed hook points in `points` and handle them in `on`. Returning `None` leaves the payload unchanged; raising `Stop(reason)` ends the run normally with that reason:

```python
from typing import Any

from agert import Hook, HookPoint, Stop
from agert.core.registry import HOOKS
from agert.core.session import Session


@HOOKS.register("tool_limit")
class ToolLimitHook(Hook):
    points = (HookPoint.BEFORE_TOOL,)

    def __init__(self, limit: int = 10) -> None:
        self.limit = limit

    async def on(self, point: HookPoint, session: Session, data: Any) -> Any:
        if session.tool_calls >= self.limit:
            raise Stop("tool_limit")
        return None
```

Use `{"type": "tool_limit", "limit": 5}` in `AgentConfig.hooks`, or pass an instance to `Client(..., hooks=[...])`. All lifecycle hook points are listed in [Architecture & Core Runtime](architecture.md#lifecycle-hooks-agertcorehook).

### 4. Custom `Model`

Subclass `agert.core.model.Model` (or `CompatModel` for OpenAI-compatible HTTP endpoints) and register it with `@MODELS.register("my_model")`. Setting `{"type": "my_model", ...}` in `AgentConfig.model` selects it.

---

**Previous:** [Architecture & Core Runtime](architecture.md) · **Next:** [Applications & Recipes](apps-and-recipes.md)
