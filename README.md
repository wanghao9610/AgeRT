<div align="center">
  <p>
    <img src="docs/srcs/agert-icon.svg" alt="AgeRT" width="84" height="84">
  </p>
  <h1>AgeRT</h1>
  <p><strong>Minimal-Core, Pluggable, Modular Python Agent Runtime</strong></p>
  <p>
    <img src="https://img.shields.io/badge/python-3.11%2B-blue" alt="Python 3.11+">
    <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green" alt="MIT License"></a>
  </p>
</div>

**Language:** English | [简体中文](README.zh-CN.md)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/srcs/agert-showcase-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/srcs/agert-showcase-light.svg">
  <img alt="Animated AgeRT overview: a minimal stateless core, built-in plugins attaching from lazy registries, one config driving CLI, Web UI, MCP, and SDK, and model backends switching between cloud APIs and local SGLang / vLLM servers" src="docs/srcs/agert-showcase-light.svg">
</picture>

**AgeRT** (`agert`) is a minimal-core Python agent runtime where everything is a plugin. The core handles stateless agent specs, isolated sessions, and pluggable execution primitives (`Loop`, `Context`, `Hooks`). Agent capabilities (tools, sandboxes, permissions and slash commands, subagents, MCP clients, skills, memory, search, media, tool-call parsing, and replay) attach as `Plugin` entries in configuration. All components resolve through lazy registries, so one configuration runs behind multiple front ends (**CLI**, **Web UI**, **MCP**, **SDK**) and targets cloud APIs or local **SGLang** / **vLLM** servers on NVIDIA CUDA or Ascend NPU hosts.

## Contents

- [Contents](#contents)
- [Core Design \& Features](#core-design--features)
- [Architecture](#architecture)
- [Quick Start](#quick-start)
  - [1. Install and Configure](#1-install-and-configure)
  - [2. Run in the Terminal](#2-run-in-the-terminal)
  - [3. Use the Python SDK](#3-use-the-python-sdk)
- [Documentation](#documentation)
- [Project Layout](#project-layout)
- [Acknowledgements](#acknowledgements)
- [License](#license)

## Core Design & Features

- **Everything is a plugin**: built-in plugins (`tool`, `sandbox`, `cli`, `subagent`, `mcp`, `skill`, `memory`, `search`, `media`, `parser`, `replay`) attach tools (including shell, Python, file, and multimodal `read_document` / `read_image` / `read_video` tools), hooks, system-prompt contributors, and runtime resources during `session.setup()` and close in reverse order on exit. Built-in lifecycle hooks (`BudgetHook`, `TraceHook`, `MediaHook`) enforce budgets, record traces, and stage `media://` attachments before model calls. See [Plugins & Extension Guide](docs/mds/agert-project/plugins-and-extension.md).
- **Minimal, stateless core**: an `Agent` holds an immutable `Spec`, so one instance serves concurrent sessions. Each `Session` works on shallow copies of the plugins with isolated conversation state, driven by pluggable `Loop` (`react`, `plan`) and `Context` (`full`, `window`, `compact`) policies.
- **Lazy registry mechanism**: registries in `agert.core.registry` resolve components by `{"type": ...}` key or dotted Python path (`"pkg.mod.Cls"`). Modules import on first lookup, optional packages (`anthropic`, `mcp`, `aiohttp`, `Pillow`, `av`, `pypdf`) load only on the code paths that use them, and deferred import failures are reported in lookup errors.
- **One config, multiple front ends**: the same agent configuration runs in an interactive terminal (`agert.app.cli`), in a browser (`agert.app.web`), as an MCP stdio server (`agert.app.mcp`), or from Python code (`agert.app.sdk`), with unified image, video, and PDF/Office document attachments across all four front ends. See [Applications & Recipes](docs/mds/agert-project/apps-and-recipes.md).
- **Cloud APIs and local serving**: built-in cloud API backends (with image input and automatic video frame-sampling fallback, plus offline `mock`) alongside HTTP clients for **SGLang** and **vLLM** servers with model-family variants, `image` / `video` / `audio` input, and serving stacks for NVIDIA CUDA 12.9 and Ascend CANN 9.0.1. See [Models & Local Serving](docs/mds/agert-project/models-and-serving.md).

## Architecture

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/srcs/agert-architecture-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/srcs/agert-architecture-light.svg">
  <img alt="AgeRT four-layer microkernel architecture: Front Ends, Minimal Core Runtime, Lazy Registry Bus, and Pluggable Ecosystem (Plugins and Model Backends)" src="docs/srcs/agert-architecture-light.svg">
</picture>

For turn execution order, core primitives, and registry details, see [Architecture & Core Runtime](docs/mds/agert-project/architecture.md).

## Quick Start

AgeRT requires **Python 3.11+**. For optional extras (`[web,mcp]`, `[media,docs]`, `[claude]`), all front ends, local inference serving, and writing a plugin config from scratch, see [Getting Started](docs/mds/agert-project/getting-started.md).

### 1. Install and Configure

```bash
python -m pip install -e code
cp .env.example .env
```

Edit `.env` to set your Python environment (`PYTHON_HOME`, or `CONDA_HOME` with `ENV_NAME`) and the API key for your provider (such as `DEEPSEEK_API_KEY`).

### 2. Run in the Terminal

```bash
agert api/deepseek-v4.1-flash
# Or switch to another project directory at launch:
agert -C /path/to/project api/deepseek-v4.1-flash
```

Set `AGERT_RECIPE=api/deepseek-v4.1-flash` in `.env` to run bare `agert` from any directory; symlink the installed `agert` binary into `~/.local/bin/agert` to use it across Conda environments. Replace the implicit `cli` subcommand with `web`, `mcp`, or `sdk` to start another front end with the same recipe, use `serve` with a local vLLM / SGLang recipe, or invoke `bash code/recipes/run.sh` directly.

### 3. Use the Python SDK

```python
import asyncio
from agert import Client, EventKind, load_config, run, tool


@tool
def add(a: int, b: int) -> int:
    """Add two integers."""
    return a + b


async def main() -> None:
    cfg = load_config("code/recipes/api/deepseek-v4.1-flash/sdk.json")

    # Single-shot run
    result = await run("Compute 19 + 23 using add.", cfg, tools=[add])
    print(result.message.text)

    # Multi-turn streaming session
    async with Client(cfg, tools=[add]) as client:
        async for event in client.send("Now add 100 to the previous result."):
            if event.kind is EventKind.TEXT:
                print(event.data, end="", flush=True)


asyncio.run(main())
```

## Documentation

Listed in recommended reading order:

| Topic | Covers | English | 简体中文 |
| --- | --- | --- | --- |
| Getting Started | Installing extras, configuring `.env`, running all front ends, and writing a minimal plugin config | [getting-started.md](docs/mds/agert-project/getting-started.md) | [getting-started.zh-CN.md](docs/mds/agert-project/getting-started.zh-CN.md) |
| Architecture & Core Runtime | Minimal-core design, single-turn flow, execution primitives, and lazy registries | [architecture.md](docs/mds/agert-project/architecture.md) | [architecture.zh-CN.md](docs/mds/agert-project/architecture.zh-CN.md) |
| Plugins & Extension Guide | Plugin lifecycle, built-in plugins & multimodal tools, slash commands, and custom extensions | [plugins-and-extension.md](docs/mds/agert-project/plugins-and-extension.md) | [plugins-and-extension.zh-CN.md](docs/mds/agert-project/plugins-and-extension.zh-CN.md) |
| Applications & Recipes | Comparing CLI, Web UI, MCP, and SDK, file/image/video attachments, shortcuts, and `run.sh` recipes | [apps-and-recipes.md](docs/mds/agert-project/apps-and-recipes.md) | [apps-and-recipes.zh-CN.md](docs/mds/agert-project/apps-and-recipes.zh-CN.md) |
| Models & Local Serving | Switching model backends, cloud APIs, and SGLang / vLLM on CUDA & Ascend NPU | [models-and-serving.md](docs/mds/agert-project/models-and-serving.md) | [models-and-serving.zh-CN.md](docs/mds/agert-project/models-and-serving.zh-CN.md) |
| Configuration Reference | Matching JSON / Python config examples, `${VAR}` rules, and full field reference | [configuration.md](docs/mds/agert-project/configuration.md) | [configuration.zh-CN.md](docs/mds/agert-project/configuration.zh-CN.md) |
| Runtime Dependencies | Local serving dependency manifests for CUDA 12.9 and Ascend CANN 9.0.1 | [README.md](code/requirements/README.md) | [README.zh-CN.md](code/requirements/README.zh-CN.md) |
| SGLang on Ascend CANN 9.0.1 | Setup guide for SGLang on Ascend NPU hosts | [README.md](code/requirements/torch210_ca901_sglang0519/README.md) | [README.zh-CN.md](code/requirements/torch210_ca901_sglang0519/README.zh-CN.md) |

## Project Layout

```text
.
├── .env.example                 # Template for environment settings and API keys
├── LICENSE                      # MIT License
├── README.md / README.zh-CN.md  # Project overview (EN / ZH)
├── code/
│   ├── pyproject.toml           # Package metadata and optional extras
│   ├── agert/
│   │   ├── __init__.py          # Lazily exported public API
│   │   ├── app/                 # Front ends: cli, web, mcp, sdk
│   │   ├── configs/             # Typed configuration dataclasses
│   │   ├── core/                # Minimal core: Agent, Session, Registry, loop, context, hook, message, model
│   │   ├── plugins/             # Built-in plugins and slash commands
│   │   └── utils/               # Async subprocess, JSONL & atomic I/O, media/document processing, schema & conversion helpers
│   ├── recipes/                 # run.sh launcher and API / SGLang / vLLM recipes
│   └── requirements/            # CUDA 12.9 and Ascend CANN 9.0.1 dependency manifests
├── docs/
│   ├── htmls/                   # Interactive project overview (agert.html / agert_zh.html)
│   ├── mds/agert-project/       # Project guides (EN / ZH)
│   └── srcs/                    # Project icon, architecture diagrams, and animated overview (SVG)
└── inits/                       # Local model weights; `run.sh serve` checks here first
```

The other top-level directories (`datas/`, `execs/`, `metds/`, `tasks/`, `wkdrs/`) belong to the STAR research workflow used to develop the project. Running AgeRT does not need them; if you want to enable STAR for repository development, see the optional setup note under [Getting Started: Configure `.env`](docs/mds/agert-project/getting-started.md#2-configure-env).

## Acknowledgements

AgeRT draws inspiration and workflow support from the following open-source projects:

- [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness): plugin-first agent harness architecture.
- [HelloAgents](https://github.com/datawhalechina/hello-agents): lightweight agent framework design and practical agent engineering patterns.
- [MMEngine](https://github.com/open-mmlab/mmengine): the `Registry` pattern and config-driven component construction used in `agert.core.registry`.
- [STAR](https://github.com/wanghao9610/STAR): the structured AI research workflow used to plan, implement, and verify this repository.

Thanks as well to **Claude Code**, **Codex**, and **Antigravity** for vibe-coding assistance throughout the implementation.

## License

Released under the [MIT License](LICENSE).
