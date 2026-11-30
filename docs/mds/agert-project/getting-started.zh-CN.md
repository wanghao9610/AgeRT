# 快速上手

**语言：** [English](getting-started.md) | 简体中文 · [返回 README](../../../README.zh-CN.md)

本文介绍如何安装 AgeRT 与可选依赖、配置 `.env`、通过内置配方运行各前端，以及手写一份最小插件化配置。

## 目录

- [1. 安装](#1-安装)
- [2. 配置 `.env`](#2-配置-env)
- [3. 运行内置配方](#3-运行内置配方)
- [4. 拼装你的第一份插件化智能体](#4-拼装你的第一份插件化智能体)
- [5. 不通过 `run.sh` 直接运行（`agert --config` / `python -m`）](#5-不通过-runsh-直接运行agert---config--python--m)

## 1. 安装

AgeRT 需要 **Python 3.11+**。在仓库根目录以可编辑模式安装：

```bash
python -m pip install -e code
```

安装后会在当前环境的 `bin/` 目录注册 `agert` 命令。如果希望在其他项目目录且激活了别的 Conda 环境时也能直接运行，可将其软链到 `PATH` 下：

```bash
ln -sf "$(dirname "$(which python)")/agert" ~/.local/bin/agert
```

延迟注册表只在用到可选 SDK 的代码路径上才导入它们，按需安装对应扩展即可：

```bash
# 浏览器 Web UI（aiohttp、Pygments）与 MCP 客户端/服务端（mcp、pydantic）
python -m pip install -e 'code[web,mcp]'

# 图像/视频处理（Pillow、PyAV）与 PDF/Office 文档解析（pypdf、pypdfium2、python-docx、python-pptx、openpyxl）
python -m pip install -e 'code[media,docs]'

# Anthropic Claude 后端
python -m pip install -e 'code[claude]'

# 全部可选依赖（含 pytest）
python -m pip install -e 'code[claude,dev,docs,mcp,media,web]'
```

如果要在 NVIDIA CUDA 12.9 或 Ascend CANN 9.0.1 上用 **vLLM** 或 **SGLang** 部署本地模型，按场景选用 `code/requirements/` 下对应的环境：

- **仅用云端 API 或连接远端推理服务**：在任意 Python 3.11+ venv 或 Conda 环境中执行 `pip install -e code`（加所需 extras）即可。
- **本地 vLLM**：将对应 GPU 或 NPU 清单（`torch213_cu129_vllm032` 或 `torch210_ca901_vllm023`）安装到 `.env` 指向的默认环境中。
- **本地 SGLang**：单独创建名为 `agert_<stack>` 的 Conda 环境（`agert_torch213_cu129_sglang0519` 或 `agert_torch210_ca901_sglang0519`）；执行 `sglang` 配方时，`code/recipes/run.sh` 会自动切换到该环境。

各栈版本与完整安装命令见[模型与本地推理](models-and-serving.zh-CN.md#推理服务环境cuda-129-与-ascend-cann-901)、[运行时依赖说明](../../../code/requirements/README.zh-CN.md)和 [Ascend CANN 9.0.1 上的 SGLang](../../../code/requirements/torch210_ca901_sglang0519/README.zh-CN.md)。

## 2. 配置 `.env`

在仓库根目录复制模板：

```bash
cp .env.example .env
```

编辑 `.env` 并按需设置：

1. **Python 环境**：填写 `PYTHON_HOME`，或留空它并填写 `CONDA_HOME` 与 `ENV_NAME`。
2. **API 密钥**：填写所用服务商的密钥变量（如 `OPENAI_API_KEY`、`DEEPSEEK_API_KEY` 或 `GEMINI_API_KEY`）。
3. **可选默认配方**：填写 `AGERT_RECIPE`（如 `AGERT_RECIPE=api/deepseek-v4.1-flash`），之后在任意项目目录直接运行 `agert` 或 `agert -C /path/to/project` 即可启动，无需每次重复配方名。

`code/recipes/run.sh` 在启动任何前端或本地服务前都会加载 `.env`。配方 JSON 用 `${VAR}`（必填，未设置时报错）和 `${VAR:-}`（未设置时为空字符串）读取这些变量。

<details>
<summary>可选：配置 STAR 科研工作流</summary>

运行 AgeRT 本身不需要 STAR。如果你还希望用 STAR 科研工作流继续开发本仓库，在 `.env` 中配置好 `STAR_*` 变量（`STAR_HARNESSES`、`STAR_LANG`、`INVOLVE`、`STAR_PLAN_MODEL`、`STAR_EXEC_MODEL`、`STAR_READ_MODEL`）后按需执行：

```bash
# 将 .env 中的分层模型与思考深度离线同步到已选 harness（不拉取上游文件）
bash execs/configure.sh

# 按 STAR_HARNESSES 补装缺失的 harness 目录，或从上游同步 STAR 更新
# （保留本地已有的 AGENTS.md 与 hook 注册配置）
bash execs/update.sh
```

执行 `configure.sh` 后需重开会话，使更新后的 agent 定义生效。若确需把 `AGENTS.md` 与各 hook 注册配置彻底重置为上游默认模板，建议先用 `bash execs/update.sh --diff --force` 预览差异，再运行 `bash execs/update.sh --force`（注意 `--force` 会覆盖 STAR 管理路径下的本地改动）。

</details>

## 3. 运行内置配方

`agert` 与 `code/recipes/run.sh` 默认以执行命令时的当前目录作为工作项目，也可通过 `-C` / `--cwd` 在启动时指定其他项目目录：

```bash
# 终端 CLI（省略子命令时默认走 cli）
agert api/deepseek-v4.1-flash
agert -C /path/to/project api/deepseek-v4.1-flash

# 在 .env 配置 AGERT_RECIPE 后，可在任意项目目录直接启动：
cd /path/to/project && agert

# 浏览器 Web UI（默认 127.0.0.1:8765）
agert web api/gemini-3.5-flash --host 127.0.0.1 --port 8765

# MCP stdio 服务端
agert mcp api/deepseek-v4.1-flash

# SDK 运行器：单个会话顺序执行一条或多条提示词
agert -C /path/to/project sdk api/deepseek-v4.1-flash "总结项目架构"

# 等价的直接脚本调用：
bash code/recipes/run.sh -C /path/to/project cli api/deepseek-v4.1-flash
```

使用本地 **vLLM** 或 **SGLang** 服务时，在一个终端启动 `serve`，在另一个终端用同一配方启动任意前端：

```bash
# 终端 1：启动本地 vLLM 推理服务
agert serve vllm/torch213_cu129_vllm032/qwen3vl-8b-thinking

# 终端 2：连接 CLI（也可换成 web / mcp / sdk；加 -C DIR 可指定其他项目目录）
agert vllm/torch213_cu129_vllm032/qwen3vl-8b-thinking
```

## 4. 拼装你的第一份插件化智能体

不加插件时，AgeRT 智能体只包含模型、执行循环和上下文策略，所有具体能力都来自 `plugins` 列表。

### 编写最小配置

将下面的内容保存为 `my_agent.json`，它为 DeepSeek 挂载了本地沙箱、三个内置工具以及交互式权限审批：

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

用 SDK 命令行运行器执行它（先导出 `DEEPSEEK_API_KEY`；调用 `allow` 之外的工具时运行器会提示 `[y/N]` 确认）：

```bash
PYTHONPATH=code python -m agert.app.sdk --config my_agent.json "Inspect README.md"
```

### 在 Python 中加载同一份配置

不需要改 JSON 文件，就可以在 Python 代码里加载 `my_agent.json` 并临时挂入额外的 `@tool` 函数：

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

需要记忆、技能、子智能体、媒体附件处理或外部 MCP 服务端时，往 `plugins` 中追加对应条目即可。

## 5. 不通过 `run.sh` 直接运行（`agert --config` / `python -m`）

每个前端同时也是 Python 模块，`agert --config PATH` 同样直接以纯 Python 启动对应模块。这两种方式不会读取 `AgeRT/.env`，需先在当前 shell 中导出配置用到的环境变量；传入 `-C` / `--cwd DIR` 会先按原目录解析 `--config`，校验目标目录存在后再切换工作目录：

```bash
agert --config my_agent.json -C /path/to/project
PYTHONPATH=code python -m agert.app.cli --config code/recipes/api/deepseek-v4.1-flash/cli.json -C /path/to/project
PYTHONPATH=code python -m agert.app.web --config code/recipes/api/gemini-3.5-flash/web.json -C /path/to/project
PYTHONPATH=code python -m agert.app.mcp --config code/recipes/api/deepseek-v4.1-flash/mcp.json -C /path/to/project
PYTHONPATH=code python -m agert.app.sdk --config code/recipes/api/deepseek-v4.1-flash/sdk.json -C /path/to/project "你好"
```

---

**下一篇：** [架构与核心运行时](architecture.zh-CN.md)
