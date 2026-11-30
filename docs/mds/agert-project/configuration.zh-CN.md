# 配置参考

**语言：** [English](configuration.md) | 简体中文 · [返回 README](../../../README.zh-CN.md)

智能体和前端可以用 JSON 文件（经 `read_config` / `load_config` 读取）或 `agert.configs` 中的 dataclass 配置。每份组件配置都带有 `type` 字段，用作注册表的查找键，其余字段作为该类的构造参数。

## 目录

- [配置结构速览](#配置结构速览)
  - [最小完整 JSON 示例](#最小完整-json-示例)
  - [等价的 Python Dataclass 写法](#等价的-python-dataclass-写法)
  - [JSON 中的环境变量替换](#json-中的环境变量替换)
- [核心 `AgentConfig`](#核心-agentconfig)
- [执行循环、上下文与钩子](#执行循环上下文与钩子)
- [插件配置](#插件配置)
  - [执行与沙箱隔离（`sandbox`、`tool`）](#执行与沙箱隔离sandboxtool)
  - [交互与多智能体编排（`cli`、`subagent`、`mcp`）](#交互与多智能体编排clisubagentmcp)
  - [知识、记忆与检索（`skill`、`memory`、`search`）](#知识记忆与检索skillmemorysearch)
  - [运行时增强与多模态（`media`、`parser`、`replay`）](#运行时增强与多模态mediaparserreplay)
- [前端包装配置（`cli`、`web`、`mcp`）](#前端包装配置cliwebmcp)

## 配置结构速览

`agert.configs` 中的所有 dataclass 均继承自 `agert.core.config.Config`，支持 `.to_dict()` 和 `.from_dict()`。`Agent.build()`、`Client()`、`run()` 与 `stream()` 都同时接受 `AgentConfig` 或等价字典。

### 最小完整 JSON 示例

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

### 等价的 Python Dataclass 写法

嵌套配置字段接收普通字典，因此需对每个嵌套 dataclass 调用 `.to_dict()`。下面代码构建的智能体与上方 JSON 完全一致：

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

### JSON 中的环境变量替换

`read_config(path)` 在解析 JSON 之前替换以下两种占位符（替换值自动做 JSON 转义）：

| 占位符 | 行为 |
| --- | --- |
| `${VAR}` | 读取 `VAR`；未设置时抛出 `LookupError`（`cli`、`web`、`mcp` 入口打印错误信息后退出，不输出调用栈）。 |
| `${VAR:-}` | 读取 `VAR`；未设置时为空字符串 `""`。 |

不支持其他写法，`${VAR:-fallback}` 会原样留在文本中。例如在配方中写 `"base_url": "${DEEPSEEK_BASE_URL:-}"` 时，变量未设置会展开为空字符串，模型将回退到内置默认地址。

## 核心 `AgentConfig`

`AgentConfig`（`type = "agent"`）：

| 字段 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `model` | `dict[str, Any]` | 必填 | 模型配置，通过 `MODELS` 构建。见[模型与本地推理](models-and-serving.zh-CN.md)。 |
| `loop` | `dict[str, Any]` | `{"type": "react"}` | 执行循环配置：`react` 或 `plan`。 |
| `context` | `dict[str, Any]` | `{"type": "full"}` | 上下文策略配置：`full`、`window` 或 `compact`。 |
| `hooks` | `list[dict[str, Any]]` | `[]` | 钩子配置：`budget`、`trace`。 |
| `plugins` | `list[dict[str, Any]]` | `[]` | 插件配置，按列表顺序初始化、逆序关闭。 |
| `system` | `str` | `""` | 基础系统提示词；插件追加的内容排在它后面。 |

## 执行循环、上下文与钩子

### 执行循环（`LOOPS`）

| 配置类 | `type` | 字段 |
| --- | --- | --- |
| `ReactLoopConfig` | `"react"` | 无 |
| `PlanLoopConfig` | `"plan"` | `instruction: str`（必填）：第一步不带工具的规划所用的提示词 |

### 上下文策略（`CONTEXTS`）

| 配置类 | `type` | 字段 |
| --- | --- | --- |
| `FullContextConfig` | `"full"` | 无 |
| `WindowContextConfig` | `"window"` | `max_messages: int`（必填） |
| `CompactContextConfig` | `"compact"` | `max_tokens: int` 与 `keep: int`（必填）；`instruction: str \| None = None`；`bytes_per_token: float = 3.0` |

`max_tokens` 只统计历史消息的估算 token 数（文本与工具载荷按 `bytes_per_token` 估算，`MediaBlock` 按模态估算），不含系统提示词和工具定义，需在模型上下文上限之下留出余量。

### 钩子（`HOOKS`）

| 配置类 | `type` | 字段 |
| --- | --- | --- |
| `BudgetHookConfig` | `"budget"` | `max_turns`、`max_tokens`、`max_tool_calls`：均为 `int \| None = None`（`None` 表示不限制） |
| `TraceHookConfig` | `"trace"` | `path: str`（必填）：追加写入事件和快照的 JSONL 文件 |

`media` 钩子没有独立配置类，由 `media` 插件挂载。

## 插件配置

`AgentConfig.plugins` 的每一项对应以下内置插件配置之一，按用途分组。其中几项嵌套了属于其他注册表的子配置（`sandbox`、`tools`、`store`、`search`、`parser`）。

### 执行与沙箱隔离（`sandbox`、`tool`）

#### `SandboxPluginConfig`（`type = "sandbox"`）

| 字段 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `sandbox` | `dict[str, Any]` | 必填 | 沙箱配置，通过 `SANDBOXES` 构建（`local` 或 `docker`）。 |

- **`LocalSandboxConfig`（`type = "local"`）**：在宿主机上执行命令（文件工具限制在 `workdir` 内；shell 和 Python 以宿主机用户权限运行）：

  | 字段 | 类型 | 默认值 | 说明 |
  | --- | --- | --- | --- |
  | `workdir` | `str` | 必填 | 命令的工作目录，不存在时自动创建。 |
  | `env` | `dict[str, str] \| None` | `None` | 为命令追加的环境变量。 |

- **`DockerSandboxConfig`（`type = "docker"`）**：为每个会话启动一个容器并在退出时删除（`image` 必填，`workdir` 默认 `"/workspace"`）。

<details>
<summary>查看 <code>DockerSandboxConfig</code> 全部字段</summary>

值为 `None` 的字段不会生成对应的 `docker run` 参数：

| 字段 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `image` | `str` | 必填 | 镜像，需提供 `bash`、`timeout`、`base64`，使用 `python` 工具时还需 `python3`。 |
| `workdir` | `str` | `"/workspace"` | 容器内的工作目录。 |
| `docker` | `str` | `"docker"` | Docker CLI 的名称或路径。 |
| `cpus` | `float \| None` | `None` | `--cpus` |
| `memory` | `str \| None` | `None` | `--memory`，例如 `"4g"`。 |
| `shm_size` | `str \| None` | `None` | `--shm-size` |
| `pids_limit` | `int \| None` | `None` | `--pids-limit` |
| `gpus` | `str \| None` | `None` | `--gpus`，例如 `"all"`。 |
| `network` | `str \| None` | `None` | 网络模式，`"none"` 表示禁用网络。 |
| `user` | `str \| None` | `None` | 容器内用户，例如 `"1000:1000"`。 |
| `read_only` | `bool` | `False` | 以只读方式挂载根文件系统；需在 `workdir` 配一个可写卷。 |
| `platform` | `str \| None` | `None` | `--platform` |
| `pull` | `str \| None` | `None` | `--pull`：`"always"`、`"missing"` 或 `"never"`。 |
| `env` | `dict[str, str] \| None` | `None` | 容器环境变量。 |
| `volumes` | `tuple[str, ...]` | `()` | 绑定挂载，格式 `"host:container[:ro]"`。 |
| `run_args` | `tuple[str, ...]` | `()` | 原样传给 `docker run` 的额外参数。 |

</details>

#### `ToolPluginConfig`（`type = "tool"`）

| 字段 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `tools` | `list[Any]` | 必填 | 工具配置（经 `TOOLS` 构建），或 `Tool` 对象（如 `@tool` 函数），工具名不可重复。 |

内置工具配置（`TOOLS`）：

| 配置类 | `type` | 字段 |
| --- | --- | --- |
| `BashToolConfig` | `"bash"` | `timeout: float = 60.0` 秒；`max_chars: int = 30000`（对 stdout 和 stderr 分别生效） |
| `PythonToolConfig` | `"python"` | `timeout: float = 60.0`；`max_chars: int = 30000`；`executable: str \| None = None`（`None` 在本地用当前解释器、容器内用 `python3`） |
| `ReadFileToolConfig` | `"read_file"` | `encoding: str = "utf-8"` |
| `WriteFileToolConfig` | `"write_file"` | `encoding: str = "utf-8"` |
| `EditFileToolConfig` | `"edit_file"` | `encoding: str = "utf-8"` |
| `ReadDocumentToolConfig` | `"read_document"` | `max_chars: int = 24000`；`max_render_pages: int = 5`；`encoding: str = "utf-8"` |
| `ReadImageToolConfig` | `"read_image"` | 无 |
| `ReadVideoToolConfig` | `"read_video"` | `max_frames: int = 24` |

### 交互与多智能体编排（`cli`、`subagent`、`mcp`）

#### `CLIPluginConfig`（`type = "cli"`）

| 字段 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `mode` | `str` | `"ask"` | 审批策略：`"ask"`（仅 `allow` 无需询问）、`"edits"`（`allow` 与文件编辑无需询问）、`"auto"`（全部无需询问）。 |
| `allow` | `tuple[str, ...]` | `("read_file", "read_document", "read_image", "read_video")` | 从不询问的工具名。 |

需要审批的调用在 `cli` 和 `web` 中向用户展示确认，在 SDK 中交给 `approve` 回调，在 `mcp` 中被拒绝。

#### `SubagentPluginConfig`（`type = "subagent"`）

| 字段 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `max_depth` | `int` | `1` | 子会话允许的最大嵌套深度（主会话深度为 `0`；设为 `0` 拒绝所有委派任务）。 |

#### `MCPPluginConfig`（`type = "mcp"`）

| 字段 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `servers` | `list[MCPServer]` | 必填 | 要连接的外部 MCP 服务端（设置了 `url` 走 streamable HTTP，否则启动 stdio 子进程）。 |

<details>
<summary>查看 <code>MCPServer</code> 全部字段（stdio 与 streamable HTTP）</summary>

| 字段 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `name` | `str` | 必填 | 暴露工具名的前缀：`<name>__<tool>`。 |
| `command` | `str` | `""` | stdio 方式下的可执行文件。 |
| `args` | `tuple[str, ...]` | `()` | 传给 `command` 的参数。 |
| `env` | `dict[str, str] \| None` | `None` | 子进程环境变量。 |
| `cwd` | `str \| None` | `None` | 子进程工作目录。 |
| `encoding` | `str` | `"utf-8"` | stdio 流编码。 |
| `encoding_errors` | `str` | `"strict"` | `"strict"`、`"ignore"` 或 `"replace"`。 |
| `url` | `str` | `""` | streamable HTTP 端点地址。 |
| `headers` | `dict[str, str] \| None` | `None` | 每个 HTTP 请求附带的请求头。 |
| `timeout` | `float \| None` | `None` | 读取超时秒数（`None` 沿用 MCP 库默认值）。 |

</details>

### 知识、记忆与检索（`skill`、`memory`、`search`）

#### `SkillPluginConfig`（`type = "skill"`）

| 字段 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `paths` | `list[str]` | 必填 | 根目录列表；其下每个子目录有一个 `SKILL.md`，用 YAML frontmatter 声明 `name` 和 `description`。 |

#### `MemoryPluginConfig`（`type = "memory"`）

| 字段 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `store` | `dict[str, Any]` | 必填 | 存储配置，通过 `MEMORIES` 构建。 |
| `k` | `int` | `5` | `recall` 返回以及每次模型调用前加入系统提示词的条目数上限。 |

存储配置（`MEMORIES`）：`DictMemoryConfig`（`"dict"`，无额外字段，进程内关键词检索）和 `VectorMemoryConfig`（`"vector"`，必填同步或异步 `embed` 可调用对象；仅限 Python 代码构造，无法写入 JSON）。

#### `SearchPluginConfig`（`type = "search"`）

| 字段 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `search` | `dict[str, Any]` | 必填 | 检索后端配置，通过 `SEARCHES` 构建。 |
| `k` | `int` | `5` | 每次查询返回的结果数上限。 |

`LocalSearchConfig`（`type = "local"`）在会话启动时索引文本文件：

| 字段 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `paths` | `list[str]` | 必填 | 单个文件，或递归扫描的目录。 |
| `suffixes` | `tuple[str, ...]` | `(".txt", ".md", ".jsonl")` | 扫描目录时纳入的后缀（直接指定的文件不受此限制）。加入 `.pdf`、`.docx`、`.pptx` 或 `.xlsx` 后，安装 `code[docs]` 即可抽取文档文本。 |
| `separator` | `str` | `"\n\n"` | 把文件切分成可检索片段的分隔符。 |
| `encoding` | `str` | `"utf-8"` | 被索引文件的编码。 |

### 运行时增强与多模态（`media`、`parser`、`replay`）

#### `MediaPluginConfig`（`type = "media"`）

| 字段 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `root` | `str \| None` | `None` | 持久化存放以内容哈希命名的媒体文件的目录；为 `None` 时使用会话级临时目录并在关闭时自动清理。 |
| `max_image_edge` | `int` | `2048` | 发送给模型时的图像最长边像素上限（存储原件保持原分辨率，供 `read_image` 无损裁剪）。 |
| `max_frame_edge` | `int` | `1280` | 抽取视频帧的最长边像素上限。 |
| `max_video_bytes` | `int` | `20971520` | 原生 `video_url` 发送的视频字节上限（`20 MiB`），超出时自动回退为抽帧。 |
| `inline_video_seconds` | `float` | `30.0` | 支持原生视频的模型直接内联视频的时长上限（秒）；更长视频改为注入概览帧与 `media://` 引用。 |
| `video_frames` | `int` | `8` | 概览/回退模式默认均匀抽取的视频帧数。 |
| `inline_doc_pages` | `int` | `5` | 附件文档全文直接展开的页数/幻灯片/章节上限。 |
| `inline_doc_chars` | `int` | `12000` | 附件文档全文直接展开的字符上限，超出时改为注入目录与预览。 |
| `max_attachment_bytes` | `int` | `104857600` | 单个上传或附加文件的最大字节数限制（`100 MiB`）。 |

#### `ParserPluginConfig`（`type = "parser"`）

| 字段 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `parser` | `dict[str, Any]` | 必填 | 解析器配置，通过 `PARSERS` 构建：`HermesParserConfig`（`"hermes"`，解析 `<tool_call>` 内的 JSON）或 `QwenParserConfig`（`"qwen"`，解析 `<tool_call>` 内的 XML 或 JSON），两者均无额外字段。 |

#### `ReplayPluginConfig`（`type = "replay"`）

| 字段 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `path` | `str` | 必填 | `TraceHook` 写出的 JSONL 文件（只读取记录的第一个会话）。 |
| `turn` | `int` | 必填 | 从哪一轮之后继续（`0` 表示恢复到首次模型调用之前的状态）。 |

回放只恢复对话内容，沙箱等运行时资源不会重建。

## 前端包装配置（`cli`、`web`、`mcp`）

`cli`、`web` 和 `mcp` 各自用一层前端配置包裹 `AgentConfig`（`sdk` 直接使用 `AgentConfig`，`load_config()` 传入前端配置文件时会自动读取其中的 `agent` 节）。这些包装配置均要求 `agent.plugins` 包含 `{"type": "cli", ...}`。

| 包装配置类 | `type` | 字段 |
| --- | --- | --- |
| `CLIConfig` | `"cli"` | `agent: AgentConfig`（必填）；`history: str \| None = None`（跨次运行保存输入历史的文件） |
| `WebConfig` | `"web"` | `agent: AgentConfig`（必填）；`host: str = "127.0.0.1"`（`--host` 覆盖）；`port: int = 8765`（`0` 由操作系统分配空闲端口；`--port` 覆盖） |
| `MCPConfig` | `"mcp"` | `agent: AgentConfig`（必填）；`sessions: int = 8`（保持打开的最大空闲会话数，超出按 LRU 关闭） |

---

**上一篇：** [模型与本地推理](models-and-serving.zh-CN.md) · [返回 README](../../../README.zh-CN.md)
