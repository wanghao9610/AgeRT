# Applications & Recipes

**Language:** English | [简体中文](apps-and-recipes.zh-CN.md) · [Back to README](../../../README.md)

AgeRT ships multiple front ends under `agert.app` (`cli`, `web`, `mcp`, and `sdk`), exposed through the `agert` command and the recipe launcher `code/recipes/run.sh`.

## Contents

- [Choosing a Front End](#choosing-a-front-end)
- [Terminal CLI (`agert.app.cli`)](#terminal-cli-agertappcli)
- [Browser Web UI (`agert.app.web`)](#browser-web-ui-agertappweb)
- [MCP Stdio Server (`agert.app.mcp`)](#mcp-stdio-server-agertappmcp)
- [Python SDK (`agert.app.sdk`)](#python-sdk-agertappsdk)
- [Attaching Files, Images, and Videos](#attaching-files-images-and-videos)
- [Recipes & Launcher (`agert` / `code/recipes/run.sh`)](#recipes--launcher-agert--coderecipesrunsh)

## Choosing a Front End

All front ends share the same `AgentConfig` and plugin stack:

| Front end | Module | Extra needed | Best for |
| --- | --- | --- | --- |
| **CLI** | `agert.app.cli` | Core only | Local terminal coding, keyboard shortcuts, `!` shell commands |
| **Web UI** | `agert.app.web` | `code[web]` | Concurrent browser chats, approval cards with file diffs |
| **MCP Server** | `agert.app.mcp` | `code[mcp]` | Exposing an AgeRT agent as a tool to external MCP clients |
| **Python SDK** | `agert.app.sdk` | Core only | Embedding agents into pipelines, scripts, evaluations, or services |

## Terminal CLI (`agert.app.cli`)

Built on `prompt_toolkit` and `rich`, the CLI requires an interactive terminal on standard input and output:

```bash
agert api/deepseek-v4.1-flash
agert -C /path/to/project api/deepseek-v4.1-flash
# Direct module invocation (export required env vars first):
PYTHONPATH=code python -m agert.app.cli --config code/recipes/api/deepseek-v4.1-flash/cli.json -C /path/to/project
```

### Keyboard Shortcuts

| Key | Action |
| --- | --- |
| `enter` | Send the prompt; while the agent works, queue the next one |
| `!` | Run a shell command and pass its output to the agent |
| `@` | Complete a workspace path; images, videos, and PDF/Office documents are attached automatically |
| `ctrl+j`, `alt+enter`, `\` then `enter` | Insert a newline |
| `esc`, `ctrl+c` | Interrupt the current turn |
| `shift+tab` | Cycle permission mode: `ask` → `edits` → `auto` |
| `ctrl+o` | Show full details of a tool approval, or the conversation transcript |
| `ctrl+d` | Exit |

All built-in slash commands (`/help`, `/model`, `/plan`, `/compact`, `/permissions`, `/diff`, ...) are grouped by task in [Plugins & Extension Guide](plugins-and-extension.md#slash-commands-commands).

## Browser Web UI (`agert.app.web`)

Requires the `web` extra (`aiohttp>=3.10`):

```bash
agert web api/gemini-3.5-flash --host 127.0.0.1 --port 8765
agert -C /path/to/project web api/gemini-3.5-flash --host 127.0.0.1 --port 8765
# Direct module invocation:
PYTHONPATH=code python -m agert.app.web \
  --config code/recipes/api/gemini-3.5-flash/web.json \
  -C /path/to/project \
  --host 127.0.0.1 \
  --port 8765
```

- Serves a single-page app from `agert/app/web/static/` with a strict Content-Security-Policy and pushes updates over a WebSocket at `/ws`.
- Prints a startup URL containing a random access token (`#token=...`); `/ws` accepts only connections presenting that token. Anyone who has the URL and can reach the host has full access over plain HTTP, so keep the default `127.0.0.1` unless the network is trusted.
- Runs multiple chats concurrently. Each chat uses its own deep copy of the config, so `/model` or `/permissions` changes stay local to that chat.
- Tool approvals appear as cards with a diff of the file change, and the same slash commands work as in the CLI.
- Supports attaching images, videos, and PDF/Office files via the composer `+` button, drag-and-drop, clipboard paste (`Ctrl+V` / `Cmd+V`), or `@path` mentions. Raster images preview inline under the strict CSP, and attachments can be submitted with or without text.
- Shortcuts: `enter`, `!`, `@`, `shift+enter` / `ctrl+j` / `\` then `enter` for a newline, `up` / `down` for earlier prompts, `esc`, `shift+tab`, `ctrl+o`.

## MCP Stdio Server (`agert.app.mcp`)

Requires the `mcp` extra (`mcp>=2.0,<3`). Exposes an AgeRT agent to an MCP client over standard input and output:

```bash
agert mcp api/deepseek-v4.1-flash
agert -C /path/to/project mcp api/deepseek-v4.1-flash
# Direct module invocation:
PYTHONPATH=code python -m agert.app.mcp --config code/recipes/api/deepseek-v4.1-flash/mcp.json -C /path/to/project
```

Exposed MCP tools:

- `agert(prompt, attachments=None)`: starts a new session and returns a `Reply` containing `session_id` and the reply text.
- `agert_reply(session_id, prompt, attachments=None)`: continues an existing session.

`attachments` accepts an optional list of workspace file paths (images, videos, PDF, or Office documents), read through the session sandbox when configured.

Session and approval behavior:

- Sessions stay open between calls. When opening a new session would exceed `MCPConfig.sessions` (default `8`), the least recently used idle session closes first; a session running a request is never closed.
- An MCP client cannot answer interactive approval prompts. The agent's `plugins` must include `cli`, and any tool call not auto-approved by its permission policy is refused.

## Python SDK (`agert.app.sdk`)

### Programmatic API

SDK symbols are lazily exported from the top-level `agert` package:

```python
import asyncio
from agert import Client, EventKind, load_config, run, stream, tool


@tool
def word_count(text: str) -> int:
    """Count whitespace-separated words in text."""
    return len(text.split())


async def main() -> None:
    cfg = load_config("code/recipes/api/deepseek-v4.1-flash/sdk.json")

    # 1. Single-shot run
    result = await run("Count words in 'hello agert world'", cfg, tools=[word_count])
    print(result.message.text, result.usage.total)

    # 2. Single-shot run, streamed as events
    async for event in stream("Say hello", cfg):
        if event.kind is EventKind.TEXT:
            print(event.data, end="", flush=True)

    # 3. Multi-turn session
    async with Client(cfg, tools=[word_count]) as client:
        await client.send("Remember my project name is AgeRT.")
        async for event in client.send("What is my project name?"):
            if event.kind is EventKind.END:
                print(f"\nTurns: {event.data.turns}, Tokens: {event.data.usage.total}")


asyncio.run(main())
```

`client.send()` returns a `Run`: `await` it for `RunResult`, or iterate it for events (`EventKind`: `TEXT`, `THOUGHT`, `TOOL_CALL`, `CHILD_CALL`, `TOOL_RESULT`, `END`). `run()`, `stream()`, `client.send()`, and `Agent.run()` also accept a `Sequence[Block]` prompt and a keyword argument `attachments=[...]` (see [Attaching Files, Images, and Videos](#attaching-files-images-and-videos)).

`Client` keyword arguments:

| Argument | Meaning |
| --- | --- |
| `tools` | Extra `Tool` objects or plain callables (wrapped with `@tool`) |
| `hooks` | Extra `Hook` objects, added after the agent's own |
| `approve` | Sync or async callback receiving an `Approval` and returning `True` or an `Answer` (`YES`, `ALWAYS`, `NO`); any other value declines |
| `resume`, `turn` | `TraceHook` JSONL file to resume from and the turn to resume after (defaults to the last recorded turn) |

How `approve` interacts with `cli`: with a `cli` plugin, only calls left open by its permission policy reach `approve` (and are refused when `approve` is `None`). Without a `cli` plugin, every call reaches `approve` when provided, and every call runs directly when `approve` is `None`.

### Command-Line Runner

Run one or more prompts sequentially in one session from the shell. The runner prints streamed replies, registers a `now` clock tool, and prompts `[y/N]` for tool calls that require approval:

```bash
agert sdk api/deepseek-v4.1-flash "Inspect code/pyproject.toml" "Summarize the runtime dependencies"
agert -C /path/to/project sdk api/deepseek-v4.1-flash "Summarize the project"
# Direct module invocation:
PYTHONPATH=code python -m agert.app.sdk \
  --config code/recipes/api/deepseek-v4.1-flash/sdk.json \
  -C /path/to/project \
  "Inspect code/pyproject.toml" \
  "Summarize the runtime dependencies"
```

## Attaching Files, Images, and Videos

Multimodal and document QA requires the `media` plugin and the `read_document`, `read_image`, and `read_video` tools (all bundled recipes enable them by default). Install optional parsers and decoders as needed:

```bash
python -m pip install -e 'code[media,docs]'
```

### Supported Formats

- **Images**: `.png`, `.jpg`, `.jpeg`, `.webp`, `.gif`, `.bmp`, `.tif`, `.tiff`
- **Videos**: `.mp4`, `.mov`, `.webm`, `.mkv`, `.avi`, `.m4v`
- **Rich documents**: `.pdf`, `.docx`, `.pptx`, `.xlsx`
- **Plain text / source code**: in CLI and Web UI, `@path` mentions stay path references for `read_file`; in Python SDK, any file can also be passed explicitly via `attachments=`.

### How to Attach Across Front Ends

- **Terminal CLI**: reference workspace files inline with `@path` (use `@"path with spaces"` when needed, press `Tab` after `@` for path completion). Mentioning an image, video, or rich document attaches it automatically; you can also ask the agent in plain language to inspect a path via `read_image`, `read_video`, or `read_document`.
- **Browser Web UI**: click `+` next to the prompt box (multi-file selection), drag and drop files onto the composer, paste images or files from the clipboard (`Ctrl+V` / `Cmd+V`), or type `@path` for workspace files.
- **MCP Server**: pass optional workspace paths in `attachments`:
  ```json
  {"prompt": "Compare the report figures with the chart", "attachments": ["docs/report.pdf", "charts/metrics.png"]}
  ```
- **Python SDK / `Agent.run`**: pass `attachments=[...]` to `run()`, `stream()`, `client.send()`, or `Agent.run()`. Each entry may be a local path (`str` / `Path`), a `media://<id>` URI, an `Attachment(data, mime, name)` from `agert`, a `(bytes, mime)` or `(bytes, mime, name)` tuple, or a `MediaBlock` (to forward external `https://` or pre-encoded `data:` URLs):
  ```python
  from agert import Attachment, load_config, run

  cfg = load_config("code/recipes/api/gpt-4o/sdk.json")
  result = await run(
      "Summarize the report and verify the plotted values.",
      cfg,
      attachments=[
          "docs/report.pdf",
          "charts/metrics.png",
          "clips/demo.mp4",
          Attachment(png_bytes, "image/png", name="snapshot.png"),
      ],
  )
  ```

### Staged Delivery & On-Demand Inspection

Originals are stored in `session.resources["media"]` (`MediaStore`, using a session-scoped temporary directory unless `MediaPluginConfig.root` is set) so conversation history stays compact and full-resolution sources remain available to tools:

- **Images**: downscaled ephemerally to `max_image_edge` on outgoing model requests; `read_image(..., crop=[x1, y1, x2, y2])` crops directly from the lossless original.
- **Videos**: short clips within `inline_video_seconds` and `max_video_bytes` are sent natively on models that declare video support; longer/larger clips or non-video models receive uniformly sampled timestamped JPEG frames (`video_frames`), and `read_video` can inspect metadata or arbitrary `start`..`end` time windows.
- **Documents**: small documents (within `inline_doc_pages` and `inline_doc_chars`) expand inline; larger documents inject metadata, outline/TOC, and an opening excerpt so the agent can paginate via `read_document(mode="text" | "outline" | "images")`. Scanned/image-only PDFs automatically render preview pages as images.

## Recipes & Launcher (`agert` / `code/recipes/run.sh`)

Each recipe directory under `code/recipes/` holds per-front-end JSON configs (`cli.json`, `web.json`, `mcp.json`, `sdk.json`) for one model. The agent works in the directory from which you start it unless `-C` / `--cwd DIR` is passed (an existing directory is required; `--config` paths are resolved against the caller directory before switching):

```bash
agert [-C DIR] [cli|web|mcp|sdk|serve] [RECIPE] [ARGS...]
agert [-C DIR] [cli|web|mcp|sdk] --config PATH [ARGS...]
bash code/recipes/run.sh [-C DIR] {cli|web|mcp|sdk|serve} [RECIPE] [ARGS...]
```

Common examples:

```bash
agert api/deepseek-v4.1-flash
agert -C /path/to/project api/deepseek-v4.1-flash
agert web api/gemini-3.5-flash --host 127.0.0.1 --port 8765
agert -C /path/to/project sdk -- "Summarize README.md"
agert serve sglang/torch213_cu129_sglang0519/qwen3vl-8b-thinking
```

<details>
<summary>Launcher environment rules (<code>.env</code>, default recipe, SGLang env isolation, endpoint overrides, weights, device checks)</summary>

- **`.env` loading**: `run.sh` (and recipe invocations through `agert`) sources `.env` from the repository root and exits if missing. Sets `PYTHONPATH` to `${ROOT_DIR}/${CODE_NAME}` and runs under `PYTHON_HOME`, or `${CONDA_HOME}/envs/${ENV_NAME}` when `PYTHON_HOME` is empty. Direct `--config` or `AGERT_CONFIG` invocations via `agert` run purely in Python without reading `.env`.
- **Default recipe / config**: when `RECIPE` is omitted, `AGERT_RECIPE` (or `AGERT_CONFIG` for `cli` / `web` / `mcp` / `sdk`) from the shell environment or `.env` is used. For `sdk` with a default recipe, pass `--` before prompts that start with a dash or look like a recipe path; pass `-C` / `--cwd` before `sdk` or the recipe name so trailing prompts stay literal.
- **Separate SGLang environment**: for `cli` and `serve` on an `sglang` recipe, switches to `${CONDA_HOME}/envs/agert_<stack>` when `CONDA_HOME` is set (on GPU stacks only when `PYTHON_HOME` is empty; on NPU stacks always), keeping default native-library variables out of that process.
- **Endpoint overrides**: `SGLANG_BASE_URL` and `SGLANG_MODEL` (default `http://127.0.0.1:30000/v1`), or `VLLM_BASE_URL` and `VLLM_MODEL` (default `http://127.0.0.1:8000/v1`), point a local recipe at an already-running server.
- **Weights for `serve`**: `MODEL_PATH` overrides the weights path or model ID; otherwise uses `inits/<ModelName>` if that directory exists, falling back to the Hugging Face model ID.
- **Device check for `serve`**: when `DEVICE_RESOLVED` is set, it must match the recipe stack (`gpu` for `torch213_cu129_*`, `npu` for `torch210_ca901_*`).
- **Extra arguments**: trailing arguments go to the front end (for `serve`, to the inference server; for `sdk`, as literal prompts).

</details>

<details>
<summary>Full list of included recipes (cloud APIs &amp; local GPU/NPU stacks)</summary>

- **Cloud APIs** (`code/recipes/api/<model>/`): `claude-opus-5-5`, `deepseek-v4-pro`, `deepseek-v4.1-flash`, `doubao-seed-2.1-pro`, `gemini-3.5-flash`, `glm-5.3`, `gpt-4o`, `gpt-5-mini`, `gpt-6.2-sol`, `grok-4.7`, `kimi-k3.1-pro`, `minimax-m3.1-flash`, `mistral-large-4`, `qwen4-max`.
- **Local SGLang** (`code/recipes/sglang/<stack>/<model>/`): stacks `torch213_cu129_sglang0519` and `torch210_ca901_sglang0519`.
- **Local vLLM** (`code/recipes/vllm/<stack>/<model>/`): stacks `torch213_cu129_vllm032` and `torch210_ca901_vllm023`.

Every local stack includes the same local models: `qwen3vl-8b-instruct`, `qwen3vl-8b-thinking`, `qwen3.5-27b`, and `qwen3.5-35b-a3b`.

</details>

---

**Previous:** [Plugins & Extension Guide](plugins-and-extension.md) · **Next:** [Models & Local Serving](models-and-serving.md)
