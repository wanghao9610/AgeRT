# 前端与配方

**语言：** [English](apps-and-recipes.md) | 简体中文 · [返回 README](../../../README.zh-CN.md)

AgeRT 在 `agert.app` 下提供多个前端（`cli`、`web`、`mcp`、`sdk`），可通过 `agert` 命令或配方启动脚本 `code/recipes/run.sh` 启动其中任意一个。

## 目录

- [如何选择前端](#如何选择前端)
- [终端 CLI（`agert.app.cli`）](#终端-cliagertappcli)
- [浏览器 Web UI（`agert.app.web`）](#浏览器-web-uiagertappweb)
- [MCP stdio 服务端（`agert.app.mcp`）](#mcp-stdio-服务端agertappmcp)
- [Python SDK（`agert.app.sdk`）](#python-sdkagertappsdk)
- [配方与启动器（`agert` / `code/recipes/run.sh`）](#配方与启动器agert--coderecipesrunsh)

## 如何选择前端

各前端共用同一份 `AgentConfig` 和插件配置：

| 前端 | 模块 | 所需依赖 | 适用场景 |
| --- | --- | --- | --- |
| **CLI** | `agert.app.cli` | 仅核心包 | 本地终端编码、键盘快捷键、`!` 执行 shell |
| **Web UI** | `agert.app.web` | `code[web]` | 浏览器多对话并行、带文件 diff 的审批卡片 |
| **MCP 服务端** | `agert.app.mcp` | `code[mcp]` | 把 AgeRT 智能体作为工具提供给外部 MCP 客户端 |
| **Python SDK** | `agert.app.sdk` | 仅核心包 | 嵌入流水线、脚本、评测任务或后端服务 |

## 终端 CLI（`agert.app.cli`）

基于 `prompt_toolkit` 与 `rich`，要求标准输入和输出连接到交互式终端：

```bash
agert api/deepseek-v4.1-flash
agert -C /path/to/project api/deepseek-v4.1-flash
# 直接运行模块（先自行导出环境变量）：
PYTHONPATH=code python -m agert.app.cli --config code/recipes/api/deepseek-v4.1-flash/cli.json -C /path/to/project
```

### 快捷键

| 按键 | 作用 |
| --- | --- |
| `enter` | 发送提示词；智能体工作期间按下，把下一条排入队列 |
| `!` | 执行一条 shell 命令，把输出交给智能体 |
| `@` | 补全文件路径 |
| `ctrl+j`、`alt+enter`、`\` 后接 `enter` | 换行 |
| `esc`、`ctrl+c` | 中断当前轮次 |
| `shift+tab` | 切换权限模式：`ask` → `edits` → `auto` |
| `ctrl+o` | 查看工具审批的完整详情，或完整对话记录 |
| `ctrl+d` | 退出 |

全部内置斜杠命令（`/help`、`/model`、`/plan`、`/compact`、`/permissions`、`/diff` 等）按用途列在[插件与扩展指南](plugins-and-extension.zh-CN.md#斜杠命令commands)。

## 浏览器 Web UI（`agert.app.web`）

需要可选依赖 `web`（`aiohttp>=3.10`）：

```bash
agert web api/gemini-3.5-flash --host 127.0.0.1 --port 8765
agert -C /path/to/project web api/gemini-3.5-flash --host 127.0.0.1 --port 8765
# 直接运行模块：
PYTHONPATH=code python -m agert.app.web \
  --config code/recipes/api/gemini-3.5-flash/web.json \
  -C /path/to/project \
  --host 127.0.0.1 \
  --port 8765
```

- 从 `agert/app/web/static/` 提供带严格 Content-Security-Policy 的单页应用，并通过 `/ws` 的 WebSocket 推送更新。
- 启动时打印带随机访问令牌的 URL，`/ws` 只接受出示该令牌的连接。拿到该 URL 且能访问该主机的人都能通过明文 HTTP 控制智能体，除非网络可信，否则保持默认的 `127.0.0.1`。
- 支持同时进行多个对话。每个对话使用配置的独立深拷贝，在一个对话里执行 `/model` 或 `/permissions` 不会影响其他对话。
- 工具审批以带文件改动 diff 的卡片出现，内置斜杠命令的用法与 CLI 相同。
- 快捷键：`enter`、`!`、`@`、换行用 `shift+enter` / `ctrl+j` / `\` 后接 `enter`、`up` / `down` 翻看之前的提示词、`esc`、`shift+tab`、`ctrl+o`。

## MCP stdio 服务端（`agert.app.mcp`）

需要可选依赖 `mcp`（`mcp>=2.0,<3`），通过标准输入输出把 AgeRT 智能体暴露给 MCP 客户端：

```bash
agert mcp api/deepseek-v4.1-flash
agert -C /path/to/project mcp api/deepseek-v4.1-flash
# 直接运行模块：
PYTHONPATH=code python -m agert.app.mcp --config code/recipes/api/deepseek-v4.1-flash/mcp.json -C /path/to/project
```

暴露的 MCP 工具：

- `agert(prompt)`：开启新会话，返回包含 `session_id` 和回复文本的 `Reply`。
- `agert_reply(session_id, prompt)`：继续已有会话。

会话与审批行为：

- 会话在两次调用之间保持打开。需要新开会话且数量达到 `MCPConfig.sessions`（默认 `8`）时，先关闭最久未使用的空闲会话；正在处理请求的会话不会被关闭。
- MCP 客户端无法回应交互式审批提示，因此智能体的 `plugins` 必须包含 `cli`，其权限策略没有自动放行的工具调用会被拒绝。

## Python SDK（`agert.app.sdk`）

### 编程接口

SDK 符号从顶层包 `agert` 延迟导出：

```python
import asyncio
from agert import Client, EventKind, load_config, run, stream, tool


@tool
def word_count(text: str) -> int:
    """Count whitespace-separated words in text."""
    return len(text.split())


async def main() -> None:
    cfg = load_config("code/recipes/api/deepseek-v4.1-flash/sdk.json")

    # 1. 单次运行
    result = await run("Count words in 'hello agert world'", cfg, tools=[word_count])
    print(result.message.text, result.usage.total)

    # 2. 单次运行，以事件流返回
    async for event in stream("Say hello", cfg):
        if event.kind is EventKind.TEXT:
            print(event.data, end="", flush=True)

    # 3. 多轮会话
    async with Client(cfg, tools=[word_count]) as client:
        await client.send("Remember my project name is AgeRT.")
        async for event in client.send("What is my project name?"):
            if event.kind is EventKind.END:
                print(f"\nTurns: {event.data.turns}, Tokens: {event.data.usage.total}")


asyncio.run(main())
```

`client.send()` 返回 `Run`：对其 `await` 得到 `RunResult`，对其迭代得到事件（`EventKind`：`TEXT`、`THOUGHT`、`TOOL_CALL`、`CHILD_CALL`、`TOOL_RESULT`、`END`）。

`Client` 关键字参数：

| 参数 | 含义 |
| --- | --- |
| `tools` | 额外的 `Tool` 对象或普通可调用对象（后者用 `@tool` 包装） |
| `hooks` | 额外的 `Hook` 对象，排在智能体自带钩子之后 |
| `approve` | 同步或异步回调，接收 `Approval`，返回 `True` 或 `Answer`（`YES`、`ALWAYS`、`NO`）；其他值视为拒绝 |
| `resume`、`turn` | 用于恢复会话的 `TraceHook` JSONL 文件及目标轮次（不给 `turn` 时取最后记录的一轮） |

`approve` 与 `cli` 插件的关系：配置了 `cli` 插件时，只有其权限策略未决定的调用才会交给 `approve`（`approve` 为 `None` 时拒绝）；没有 `cli` 插件时，提供了 `approve` 则每次调用都交给它，`approve` 为 `None` 则所有调用直接执行。

### 命令行运行器

在命令行中用同一会话顺序发送一条或多条提示词。运行器会流式打印回复、额外注册一个 `now` 时间工具，并对需要审批的工具调用提示 `[y/N]`：

```bash
agert sdk api/deepseek-v4.1-flash "检查 code/pyproject.toml" "总结运行时依赖"
agert -C /path/to/project sdk api/deepseek-v4.1-flash "总结项目结构"
# 直接运行模块：
PYTHONPATH=code python -m agert.app.sdk \
  --config code/recipes/api/deepseek-v4.1-flash/sdk.json \
  -C /path/to/project \
  "检查 code/pyproject.toml" \
  "总结运行时依赖"
```

## 配方与启动器（`agert` / `code/recipes/run.sh`）

`code/recipes/` 下的每个配方目录包含同一模型对应各前端的配置文件（`cli.json`、`web.json`、`mcp.json`、`sdk.json`）。智能体的工作目录默认是执行启动命令时所在的目录，也可通过 `-C` / `--cwd DIR` 切换到指定项目目录（要求目标目录已存在；`--config` 相对路径会先按原目录解析后再切换）：

```bash
agert [-C DIR] [cli|web|mcp|sdk|serve] [RECIPE] [ARGS...]
agert [-C DIR] [cli|web|mcp|sdk] --config PATH [ARGS...]
bash code/recipes/run.sh [-C DIR] {cli|web|mcp|sdk|serve} [RECIPE] [ARGS...]
```

常用示例：

```bash
agert api/deepseek-v4.1-flash
agert -C /path/to/project api/deepseek-v4.1-flash
agert web api/gemini-3.5-flash --host 127.0.0.1 --port 8765
agert -C /path/to/project sdk -- "总结 README.md"
agert serve sglang/torch213_cu129_sglang0519/qwen3vl-8b-thinking
```

<details>
<summary>查看启动脚本的高级环境规则（<code>.env</code>、默认配方、SGLang 独立环境、端点覆盖、权重与设备检查）</summary>

- **`.env` 加载**：`run.sh`（及走配方模式的 `agert`）加载仓库根目录的 `.env`，文件缺失时退出。把 `PYTHONPATH` 设为 `${ROOT_DIR}/${CODE_NAME}`，使用 `PYTHON_HOME` 下的解释器；`PYTHON_HOME` 为空时使用 `${CONDA_HOME}/envs/${ENV_NAME}`。直接传 `--config` 或在当前 shell 导出 `AGERT_CONFIG` 时，`agert` 以纯 Python 启动，不读取 `.env`。
- **默认配方与配置**：省略 `RECIPE` 时读取当前 shell 或 `.env` 中的 `AGERT_RECIPE`（或用于 `cli` / `web` / `mcp` / `sdk` 的 `AGERT_CONFIG`）。使用默认配方运行 `sdk` 时，若提示词以 `-` 开头或形似配方路径，在提示词前加 `--`；`-C` / `--cwd` 放在 `sdk` 或配方名之前，确保后续参数保持字面提示词语义。
- **独立的 SGLang 环境**：对 `sglang` 配方的 `cli` 和 `serve` 命令，只要设置了 `CONDA_HOME`，就改用 `${CONDA_HOME}/envs/agert_<stack>`（GPU 环境下仅在 `PYTHON_HOME` 为空时如此，NPU 环境下总是如此），默认环境的原生库设置不会带进这个进程。
- **端点覆盖**：通过 `SGLANG_BASE_URL` 与 `SGLANG_MODEL`（默认 `http://127.0.0.1:30000/v1`）或 `VLLM_BASE_URL` 与 `VLLM_MODEL`（默认 `http://127.0.0.1:8000/v1`）让本地配方连接已在运行的服务。
- **`serve` 权重**：`MODEL_PATH` 指定权重路径或模型 ID；未指定时优先用 `inits/<ModelName>`，否则用 Hugging Face 模型 ID。
- **`serve` 设备检查**：若设置了 `DEVICE_RESOLVED`，必须与配方栈一致（`torch213_cu129_*` 对应 `gpu`，`torch210_ca901_*` 对应 `npu`）。
- **额外参数**：配方路径后的参数传给前端（对 `serve` 传给推理服务，对 `sdk` 按字面作为提示词传入）。

</details>

<details>
<summary>查看全部内置配方清单（云端 API 与本地 GPU/NPU 环境）</summary>

- **云端 API**（`code/recipes/api/<model>/`）：`claude-opus-5-5`、`deepseek-v4-pro`、`deepseek-v4.1-flash`、`doubao-seed-2.1-pro`、`gemini-3.5-flash`、`glm-5.3`、`gpt-4o`、`gpt-5-mini`、`gpt-6.2-sol`、`grok-4.7`、`kimi-k3.1-pro`、`minimax-m3.1-flash`、`mistral-large-4`、`qwen4-max`。
- **本地 SGLang**（`code/recipes/sglang/<stack>/<model>/`）：`torch213_cu129_sglang0519` 和 `torch210_ca901_sglang0519`。
- **本地 vLLM**（`code/recipes/vllm/<stack>/<model>/`）：`torch213_cu129_vllm032` 和 `torch210_ca901_vllm023`。

每套本地环境均提供相同的本地模型配方：`qwen3vl-8b-instruct`、`qwen3vl-8b-thinking`、`qwen3.5-27b` 和 `qwen3.5-35b-a3b`。

</details>

---

**上一篇：** [插件与扩展指南](plugins-and-extension.zh-CN.md) · **下一篇：** [模型与本地推理](models-and-serving.zh-CN.md)
