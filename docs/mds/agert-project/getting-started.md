# Getting Started

**Language:** English | [简体中文](getting-started.zh-CN.md) · [Back to README](../../../README.md)

This guide covers installing AgeRT and its optional extras, configuring `.env`, running the built-in recipes across all front ends, and writing a minimal plugin-based agent config.

## Contents

- [1. Install](#1-install)
- [2. Configure `.env`](#2-configure-env)
- [3. Run a Ready-Made Recipe](#3-run-a-ready-made-recipe)
- [4. Assemble Your First Plugin-Based Agent](#4-assemble-your-first-plugin-based-agent)
- [5. Run Without `run.sh` (`agert --config` / `python -m`)](#5-run-without-runsh-agert---config--python--m)

## 1. Install

AgeRT requires **Python 3.11+**. From the repository root, install the package in editable mode:

```bash
python -m pip install -e code
```

Installing the package registers the `agert` command in your environment's `bin/` directory. To run `agert` from any project directory even when another Conda environment is active, symlink it onto your `PATH`:

```bash
ln -sf "$(dirname "$(which python)")/agert" ~/.local/bin/agert
```

Lazy registries import optional SDKs only on code paths that use them, so install only the extras you need:

```bash
# Browser Web UI (aiohttp, Pygments) and MCP client/server (mcp, pydantic)
python -m pip install -e 'code[web,mcp]'

# Image/video processing (Pillow, PyAV) and PDF/Office parsing (pypdf, pypdfium2, python-docx, python-pptx, openpyxl)
python -m pip install -e 'code[media,docs]'

# Anthropic Claude backend
python -m pip install -e 'code[claude]'

# Every extra, including pytest
python -m pip install -e 'code[claude,dev,docs,mcp,media,web]'
```

To serve models locally with **vLLM** or **SGLang** on NVIDIA CUDA 12.9 or Ascend CANN 9.0.1, set up a device-specific environment from `code/requirements/`:

- **Cloud APIs or an already-running remote server**: `pip install -e code` (plus needed extras) in any Python 3.11+ venv or Conda environment is enough.
- **Local vLLM**: install the matching GPU or NPU stack (`torch213_cu129_vllm032` or `torch210_ca901_vllm023`) into the environment configured in `.env`.
- **Local SGLang**: create a dedicated Conda environment named `agert_<stack>` (`agert_torch213_cu129_sglang0519` or `agert_torch210_ca901_sglang0519`); `code/recipes/run.sh` selects it automatically when running `sglang` recipes.

See [Models & Local Serving](models-and-serving.md#server-environments-cuda-129--ascend-cann-901), [Runtime Dependencies](../../../code/requirements/README.md), and [SGLang on Ascend CANN 9.0.1](../../../code/requirements/torch210_ca901_sglang0519/README.md) for stack details and install commands.

## 2. Configure `.env`

Copy the template in the repository root:

```bash
cp .env.example .env
```

Edit `.env` to set:

1. **Python runtime**: `PYTHON_HOME`, or `CONDA_HOME` with `ENV_NAME` (used when `PYTHON_HOME` is empty).
2. **API credentials**: the key environment variable for your chosen provider (for example `OPENAI_API_KEY`, `DEEPSEEK_API_KEY`, or `GEMINI_API_KEY`).
3. **Optional default recipe**: set `AGERT_RECIPE` (for example `AGERT_RECIPE=api/deepseek-v4.1-flash`) so bare `agert` or `agert -C /path/to/project` launches without repeating the recipe path.

`code/recipes/run.sh` sources `.env` before starting any front end or local server. Recipe JSON files substitute variables via `${VAR}` (required) and `${VAR:-}` (empty string if unset).

<details>
<summary>Optional: configure the STAR research workflow</summary>

Running AgeRT does not require STAR. If you also want to develop this repository with the STAR workflow after editing the `STAR_*` keys in `.env` (`STAR_HARNESSES`, `STAR_LANG`, `INVOLVE`, `STAR_PLAN_MODEL`, `STAR_EXEC_MODEL`, `STAR_READ_MODEL`):

```bash
# Apply tier models and thinking depths from .env offline (no upstream fetch)
bash execs/configure.sh

# Install missing harness trees listed in STAR_HARNESSES or pull upstream updates
# (keeps local AGENTS.md and hook registration files intact)
bash execs/update.sh
```

Start a new agent session after `configure.sh` so updated agent definitions take effect. To reset STAR-managed instructions (`AGENTS.md`) and hook registration configs to upstream defaults, preview first with `bash execs/update.sh --diff --force` before running `bash execs/update.sh --force` (note that `--force` overwrites local edits under STAR-managed paths).

</details>

## 3. Run a Ready-Made Recipe

Both `agert` and `code/recipes/run.sh` work in the directory you launch them from, or in the directory passed to `-C` / `--cwd`:

```bash
# Terminal CLI (default subcommand is cli)
agert api/deepseek-v4.1-flash
agert -C /path/to/project api/deepseek-v4.1-flash

# With AGERT_RECIPE set in .env, launch directly from any project directory:
cd /path/to/project && agert

# Browser Web UI (default 127.0.0.1:8765)
agert web api/gemini-3.5-flash --host 127.0.0.1 --port 8765

# MCP stdio server
agert mcp api/deepseek-v4.1-flash

# SDK runner: one session, one or more prompts
agert -C /path/to/project sdk api/deepseek-v4.1-flash "Summarize the architecture"

# Equivalent direct launcher invocation:
bash code/recipes/run.sh -C /path/to/project cli api/deepseek-v4.1-flash
```

With a local **vLLM** or **SGLang** server, start `serve` in one shell and connect any front end in another:

```bash
# Shell 1: start local vLLM server
agert serve vllm/torch213_cu129_vllm032/qwen3vl-8b-thinking

# Shell 2: connect the CLI (or web / mcp / sdk; add -C DIR to target another project)
agert vllm/torch213_cu129_vllm032/qwen3vl-8b-thinking
```

## 4. Assemble Your First Plugin-Based Agent

Without plugins, an AgeRT agent is only a model, a turn loop, and a context policy. Every capability comes from entries in `plugins`.

### Write a Minimal Config

Save the following as `my_agent.json`. It pairs DeepSeek with a local sandbox, three built-in tools, and interactive tool approvals:

```json
{
  "model": {
    "type": "deepseek",
    "model": "deepseek-v4.1-flash",
    "base_url": "${DEEPSEEK_BASE_URL:-}"
  },
  "loop": {"type": "react"},
  "context": {"type": "compact", "max_tokens": 100000, "keep": 20},
  "hooks": [{"type": "budget", "max_turns": 20}],
  "plugins": [
    {"type": "sandbox", "sandbox": {"type": "local", "workdir": "."}},
    {
      "type": "tool",
      "tools": [
        {"type": "bash", "timeout": 120},
        {"type": "read_file"},
        {"type": "edit_file"}
      ]
    },
    {"type": "cli", "mode": "ask", "allow": ["read_file"]}
  ],
  "system": "You are a concise coding assistant."
}
```

Run it through the SDK command-line runner (export `DEEPSEEK_API_KEY` first; the runner prompts `[y/N]` before running tools outside `allow`):

```bash
PYTHONPATH=code python -m agert.app.sdk --config my_agent.json "Inspect README.md"
```

### Load the Same Config from Python

You can load `my_agent.json` in Python and attach extra `@tool` functions for that session without editing the file:

```python
import asyncio
from pathlib import Path
from agert import Client, EventKind, load_config, tool


@tool
def line_count(path: str) -> int:
    """Count lines in a UTF-8 text file."""
    return len(Path(path).read_text(encoding="utf-8").splitlines())


async def main() -> None:
    cfg = load_config("my_agent.json")
    async with Client(cfg, tools=[line_count]) as client:
        async for event in client.send("Use line_count on README.md."):
            if event.kind is EventKind.TEXT:
                print(event.data, end="", flush=True)


asyncio.run(main())
```

To add memory, skills, subagents, media handling, or external MCP servers, append their entries to `plugins`.

## 5. Run Without `run.sh` (`agert --config` / `python -m`)

Each front end is also a Python module, and `agert --config PATH` invokes the matching module directly in Python. Running with `--config` or `python -m` does not read `AgeRT/.env`, so export the variables your config needs first. Pass `-C` / `--cwd DIR` to switch to another project directory after resolving `--config`:

```bash
agert --config my_agent.json -C /path/to/project
PYTHONPATH=code python -m agert.app.cli --config code/recipes/api/deepseek-v4.1-flash/cli.json -C /path/to/project
PYTHONPATH=code python -m agert.app.web --config code/recipes/api/gemini-3.5-flash/web.json -C /path/to/project
PYTHONPATH=code python -m agert.app.mcp --config code/recipes/api/deepseek-v4.1-flash/mcp.json -C /path/to/project
PYTHONPATH=code python -m agert.app.sdk --config code/recipes/api/deepseek-v4.1-flash/sdk.json -C /path/to/project "Hello"
```

---

**Next:** [Architecture & Core Runtime](architecture.md)
