# Configuration Reference

**Language:** English | [简体中文](configuration.zh-CN.md) · [Back to README](../../../README.md)

An agent or front end can be configured with either a JSON file (loaded by `read_config` / `load_config`) or typed dataclasses from `agert.configs`. Every component config carries a `type` key that selects the class through its registry; the remaining fields are passed to the constructor.

## Contents

- [Anatomy of a Config](#anatomy-of-a-config)
  - [Complete Minimal JSON Example](#complete-minimal-json-example)
  - [Equivalent Python Dataclass Composition](#equivalent-python-dataclass-composition)
  - [Environment Variables in JSON](#environment-variables-in-json)
- [Core `AgentConfig`](#core-agentconfig)
- [Loops, Contexts, and Hooks](#loops-contexts-and-hooks)
- [Plugin Configs](#plugin-configs)
  - [Execution & Isolation (`sandbox`, `tool`)](#execution--isolation-sandbox-tool)
  - [Interaction & Orchestration (`cli`, `subagent`, `mcp`)](#interaction--orchestration-cli-subagent-mcp)
  - [Knowledge & Retrieval (`skill`, `memory`, `search`)](#knowledge--retrieval-skill-memory-search)
  - [Runtime & Multimodality (`media`, `parser`, `replay`)](#runtime--multimodality-media-parser-replay)
- [Front-End Wrapper Configs (`cli`, `web`, `mcp`)](#front-end-wrapper-configs-cli-web-mcp)

## Anatomy of a Config

Every dataclass in `agert.configs` inherits `agert.core.config.Config` and converts with `.to_dict()` and `.from_dict()`. `Agent.build()`, `Client()`, `run()`, and `stream()` accept either an `AgentConfig` or the matching `dict`.

### Complete Minimal JSON Example

```json
{
  "model": {
    "type": "deepseek",
    "model": "deepseek-v4.1-flash",
    "thinking": true,
    "effort": "high"
  },
  "loop": {"type": "react"},
  "context": {"type": "compact", "max_tokens": 80000, "keep": 16},
  "hooks": [{"type": "budget", "max_turns": 20}],
  "plugins": [
    {"type": "sandbox", "sandbox": {"type": "local", "workdir": "."}},
    {"type": "tool", "tools": [{"type": "bash", "timeout": 120}, {"type": "read_file"}]},
    {"type": "cli", "mode": "ask", "allow": ["read_file"]}
  ],
  "system": "You are a helpful coding assistant."
}
```

### Equivalent Python Dataclass Composition

Nested config fields hold plain dicts, so call `.to_dict()` on each nested dataclass. The snippet below builds the exact same agent as the JSON above:

```python
from agert import Agent
from agert.configs import (
    AgentConfig,
    BashToolConfig,
    BudgetHookConfig,
    CLIPluginConfig,
    CompactContextConfig,
    DeepSeekModelConfig,
    LocalSandboxConfig,
    ReadFileToolConfig,
    SandboxPluginConfig,
    ToolPluginConfig,
)

cfg = AgentConfig(
    model=DeepSeekModelConfig(
        model="deepseek-v4.1-flash", thinking=True, effort="high"
    ).to_dict(),
    context=CompactContextConfig(max_tokens=80000, keep=16).to_dict(),
    hooks=[BudgetHookConfig(max_turns=20).to_dict()],
    plugins=[
        SandboxPluginConfig(sandbox=LocalSandboxConfig(workdir=".").to_dict()).to_dict(),
        ToolPluginConfig(
            tools=[BashToolConfig(timeout=120).to_dict(), ReadFileToolConfig().to_dict()]
        ).to_dict(),
        CLIPluginConfig(mode="ask", allow=("read_file",)).to_dict(),
    ],
    system="You are a helpful coding assistant.",
)

agent = Agent.build(cfg)
```

### Environment Variables in JSON

`read_config(path)` substitutes two placeholder forms before parsing JSON (values are JSON-escaped automatically):

| Placeholder | Result |
| --- | --- |
| `${VAR}` | Value of `VAR`; raises `LookupError` if unset (`cli`, `web`, and `mcp` print the message and exit without a traceback). |
| `${VAR:-}` | Value of `VAR`, or `""` if unset. |

No other form is supported; `${VAR:-fallback}` is left untouched in the text. For example, setting `"base_url": "${DEEPSEEK_BASE_URL:-}"` in a recipe leaves `base_url` empty when unset, causing the model to fall back to its built-in default URL.

## Core `AgentConfig`

`AgentConfig` (`type = "agent"`):

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `model` | `dict[str, Any]` | Required | Model config built via `MODELS`. See [Models & Local Serving](models-and-serving.md). |
| `loop` | `dict[str, Any]` | `{"type": "react"}` | Loop config: `react` or `plan`. |
| `context` | `dict[str, Any]` | `{"type": "full"}` | Context policy config: `full`, `window`, or `compact`. |
| `hooks` | `list[dict[str, Any]]` | `[]` | Hook configs: `budget`, `trace`. |
| `plugins` | `list[dict[str, Any]]` | `[]` | Plugin configs, initialized in list order and closed in reverse. |
| `system` | `str` | `""` | Base system prompt; plugin-contributed fragments follow it. |

## Loops, Contexts, and Hooks

### Loops (`LOOPS`)

| Class | `type` | Fields |
| --- | --- | --- |
| `ReactLoopConfig` | `"react"` | None |
| `PlanLoopConfig` | `"plan"` | `instruction: str` (required): prompt for the first, tool-free planning step |

### Contexts (`CONTEXTS`)

| Class | `type` | Fields |
| --- | --- | --- |
| `FullContextConfig` | `"full"` | None |
| `WindowContextConfig` | `"window"` | `max_messages: int` (required) |
| `CompactContextConfig` | `"compact"` | `max_tokens: int` and `keep: int` (required); `instruction: str \| None = None`; `bytes_per_token: float = 3.0` |

`max_tokens` counts estimated history tokens only (not the system prompt or tool definitions), charging text/tool payloads via `bytes_per_token` and `MediaBlock` items by modality; leave headroom below the model's context limit.

### Hooks (`HOOKS`)

| Class | `type` | Fields |
| --- | --- | --- |
| `BudgetHookConfig` | `"budget"` | `max_turns`, `max_tokens`, `max_tool_calls`: each `int \| None = None` (`None` = no limit) |
| `TraceHookConfig` | `"trace"` | `path: str` (required): JSONL file to append events and snapshots to |

The `media` hook has no config class; the `media` plugin attaches it.

## Plugin Configs

Each entry in `AgentConfig.plugins` is one of the built-in plugin configs below, grouped by capability. Several nest a sub-config belonging to another registry (`sandbox`, `tools`, `store`, `search`, `parser`).

### Execution & Isolation (`sandbox`, `tool`)

#### `SandboxPluginConfig` (`type = "sandbox"`)

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `sandbox` | `dict[str, Any]` | Required | Sandbox config built via `SANDBOXES` (`local` or `docker`). |

- **`LocalSandboxConfig` (`type = "local"`)**: runs on the host (`workdir` confines file tools; shell and Python run with host user permissions):

  | Field | Type | Default | Description |
  | --- | --- | --- | --- |
  | `workdir` | `str` | Required | Working directory for commands; created if missing. |
  | `env` | `dict[str, str] \| None` | `None` | Extra environment variables for commands. |

- **`DockerSandboxConfig` (`type = "docker"`)**: starts one container per session and removes it on exit (`image` is required; `workdir` defaults to `"/workspace"`).

<details>
<summary>All <code>DockerSandboxConfig</code> fields</summary>

A field left at `None` omits the corresponding `docker run` flag:

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `image` | `str` | Required | Image; must provide `bash`, `timeout`, `base64`, and `python3` for the `python` tool. |
| `workdir` | `str` | `"/workspace"` | Working directory inside the container. |
| `docker` | `str` | `"docker"` | Name or path of the Docker CLI. |
| `cpus` | `float \| None` | `None` | `--cpus` |
| `memory` | `str \| None` | `None` | `--memory`, for example `"4g"`. |
| `shm_size` | `str \| None` | `None` | `--shm-size` |
| `pids_limit` | `int \| None` | `None` | `--pids-limit` |
| `gpus` | `str \| None` | `None` | `--gpus`, for example `"all"`. |
| `network` | `str \| None` | `None` | Network mode; `"none"` disables networking. |
| `user` | `str \| None` | `None` | Container user, for example `"1000:1000"`. |
| `read_only` | `bool` | `False` | Mount root filesystem read-only; pair with a writable volume at `workdir`. |
| `platform` | `str \| None` | `None` | `--platform` |
| `pull` | `str \| None` | `None` | `--pull`: `"always"`, `"missing"`, or `"never"`. |
| `env` | `dict[str, str] \| None` | `None` | Environment variables for the container. |
| `volumes` | `tuple[str, ...]` | `()` | Bind mounts as `"host:container[:ro]"`. |
| `run_args` | `tuple[str, ...]` | `()` | Extra flags passed verbatim to `docker run`. |

</details>

#### `ToolPluginConfig` (`type = "tool"`)

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `tools` | `list[Any]` | Required | Tool configs built via `TOOLS`, or `Tool` objects such as `@tool` functions (names must be unique). |

Built-in tool configs (`TOOLS`):

| Class | `type` | Fields |
| --- | --- | --- |
| `BashToolConfig` | `"bash"` | `timeout: float = 60.0` s; `max_chars: int = 30000` (applied to stdout and stderr separately) |
| `PythonToolConfig` | `"python"` | `timeout: float = 60.0`; `max_chars: int = 30000`; `executable: str \| None = None` (`None` = agent interpreter locally, `python3` in Docker) |
| `ReadFileToolConfig` | `"read_file"` | `encoding: str = "utf-8"` |
| `WriteFileToolConfig` | `"write_file"` | `encoding: str = "utf-8"` |
| `EditFileToolConfig` | `"edit_file"` | `encoding: str = "utf-8"` |
| `ReadDocumentToolConfig` | `"read_document"` | `max_chars: int = 24000`; `max_render_pages: int = 5`; `encoding: str = "utf-8"` |
| `ReadImageToolConfig` | `"read_image"` | None |
| `ReadVideoToolConfig` | `"read_video"` | `max_frames: int = 24` |

### Interaction & Orchestration (`cli`, `subagent`, `mcp`)

#### `CLIPluginConfig` (`type = "cli"`)

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `mode` | `str` | `"ask"` | Approval policy: `"ask"` (only `allow` runs without asking), `"edits"` (`allow` and file edits run without asking), or `"auto"` (all run without asking). |
| `allow` | `tuple[str, ...]` | `("read_file", "read_document", "read_image", "read_video")` | Tool names that never ask for approval. |

Calls requiring approval prompt interactively in `cli` and `web`, invoke `approve` in the SDK, and are refused in `mcp`.

#### `SubagentPluginConfig` (`type = "subagent"`)

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `max_depth` | `int` | `1` | Deepest allowed child session (main session is depth `0`; `0` refuses every task). |

#### `MCPPluginConfig` (`type = "mcp"`)

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `servers` | `list[MCPServer]` | Required | External MCP servers to connect to (`url` selects streamable HTTP; otherwise stdio subprocess). |

<details>
<summary>All <code>MCPServer</code> fields (stdio &amp; streamable HTTP)</summary>

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `name` | `str` | Required | Prefix for exposed tool names: `<name>__<tool>`. |
| `command` | `str` | `""` | Executable for stdio transport. |
| `args` | `tuple[str, ...]` | `()` | Arguments passed to `command`. |
| `env` | `dict[str, str] \| None` | `None` | Environment of the subprocess. |
| `cwd` | `str \| None` | `None` | Working directory of the subprocess. |
| `encoding` | `str` | `"utf-8"` | Encoding of stdio streams. |
| `encoding_errors` | `str` | `"strict"` | `"strict"`, `"ignore"`, or `"replace"`. |
| `url` | `str` | `""` | Endpoint for streamable HTTP transport. |
| `headers` | `dict[str, str] \| None` | `None` | Headers sent with every HTTP request. |
| `timeout` | `float \| None` | `None` | Read timeout in seconds (`None` keeps the MCP library default). |

</details>

### Knowledge & Retrieval (`skill`, `memory`, `search`)

#### `SkillPluginConfig` (`type = "skill"`)

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `paths` | `list[str]` | Required | Root directories; each subdirectory holds a `SKILL.md` with `name` and `description` YAML frontmatter. |

#### `MemoryPluginConfig` (`type = "memory"`)

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `store` | `dict[str, Any]` | Required | Store config built via `MEMORIES`. |
| `k` | `int` | `5` | Maximum entries returned by `recall` and added to the system prompt per model call. |

Store configs (`MEMORIES`): `DictMemoryConfig` (`"dict"`, no fields, in-process keyword search) and `VectorMemoryConfig` (`"vector"`, required `embed` sync or async callable; Python-only, cannot be written in JSON).

#### `SearchPluginConfig` (`type = "search"`)

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `search` | `dict[str, Any]` | Required | Search backend config built via `SEARCHES`. |
| `k` | `int` | `5` | Maximum hits returned per query. |

`LocalSearchConfig` (`type = "local"`) indexes text files at session start:

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `paths` | `list[str]` | Required | Files, or directories scanned recursively. |
| `suffixes` | `tuple[str, ...]` | `(".txt", ".md", ".jsonl")` | File suffixes included when scanning directories (explicit file paths are always indexed). Adding `.pdf`, `.docx`, `.pptx`, or `.xlsx` extracts document text when `code[docs]` is installed. |
| `separator` | `str` | `"\n\n"` | Chunk delimiter for splitting files. |
| `encoding` | `str` | `"utf-8"` | Text encoding of indexed files. |

### Runtime & Multimodality (`media`, `parser`, `replay`)

#### `MediaPluginConfig` (`type = "media"`)

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `root` | `str \| None` | `None` | Persistent directory storing content-hashed media files; `None` creates a session-scoped temporary directory removed on close. |
| `max_image_edge` | `int` | `2048` | Longest-side pixel cap for images sent to models (stored originals stay full-resolution for `read_image` crops). |
| `max_frame_edge` | `int` | `1280` | Longest-side pixel cap for extracted video frames. |
| `max_video_bytes` | `int` | `20971520` | Maximum raw video byte size (`20 MiB`) for native `video_url` delivery before falling back to frames. |
| `inline_video_seconds` | `float` | `30.0` | Maximum video duration in seconds for direct native injection on video-capable models; longer videos inject overview frames plus a `media://` reference. |
| `video_frames` | `int` | `8` | Default number of evenly sampled overview/fallback frames extracted from a video. |
| `inline_doc_pages` | `int` | `5` | Maximum page/slide/section count for full direct text expansion of attached documents. |
| `inline_doc_chars` | `int` | `12000` | Maximum character count for full direct text expansion before switching to outline and preview. |
| `max_attachment_bytes` | `int` | `104857600` | Maximum accepted byte size (`100 MiB`) for a single uploaded or attached file. |

#### `ParserPluginConfig` (`type = "parser"`)

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `parser` | `dict[str, Any]` | Required | Parser config built via `PARSERS`: `HermesParserConfig` (`"hermes"`, JSON inside `<tool_call>`) or `QwenParserConfig` (`"qwen"`, XML or JSON inside `<tool_call>`), neither with extra fields. |

#### `ReplayPluginConfig` (`type = "replay"`)

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `path` | `str` | Required | `TraceHook` JSONL file (reads the first recorded session). |
| `turn` | `int` | Required | Turn to resume after (`0` restores state just before the first model call). |

Replay restores conversation history only; sandboxes and other runtime resources are not recreated.

## Front-End Wrapper Configs (`cli`, `web`, `mcp`)

`cli`, `web`, and `mcp` each wrap an `AgentConfig` inside a front-end config (`sdk` takes `AgentConfig` directly, and `load_config()` extracts `agent` automatically if given a front-end file). In each wrapper, `agent.plugins` must include `{"type": "cli", ...}`.

| Wrapper class | `type` | Fields |
| --- | --- | --- |
| `CLIConfig` | `"cli"` | `agent: AgentConfig` (required); `history: str \| None = None` (prompt history file persisted across runs) |
| `WebConfig` | `"web"` | `agent: AgentConfig` (required); `host: str = "127.0.0.1"` (`--host` overrides); `port: int = 8765` (`0` lets the OS pick a free port; `--port` overrides) |
| `MCPConfig` | `"mcp"` | `agent: AgentConfig` (required); `sessions: int = 8` (max open idle sessions before LRU eviction) |

---

**Previous:** [Models & Local Serving](models-and-serving.md) · [Back to README](../../../README.md)
