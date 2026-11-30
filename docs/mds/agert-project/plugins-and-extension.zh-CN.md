# 插件与扩展指南

**语言：** [English](plugins-and-extension.md) | 简体中文 · [返回 README](../../../README.zh-CN.md)

AgeRT 在 `agert.core.registry.PLUGINS` 中提供内置插件，在 `COMMANDS` 中提供内置斜杠命令。自定义工具、插件、钩子和模型分别继承 `Tool`、`Plugin`、`Hook` 和 `Model`。

## 目录

- [插件如何工作](#插件如何工作)
- [内置插件（`PLUGINS`）](#内置插件plugins)
  - [执行与沙箱隔离](#执行与沙箱隔离)
  - [交互与多智能体编排](#交互与多智能体编排)
  - [知识、记忆与检索](#知识记忆与检索)
  - [运行时增强与多模态](#运行时增强与多模态)
- [斜杠命令（`COMMANDS`）](#斜杠命令commands)
- [扩展 AgeRT](#扩展-agert)
  - [1. 自定义工具（`@tool`）](#1-自定义工具tool)
  - [2. 自定义 `Plugin`](#2-自定义-plugin)
  - [3. 自定义 `Hook`](#3-自定义-hook)
  - [4. 自定义 `Model`](#4-自定义-model)

## 插件如何工作

执行循环之外的每项功能都实现 `agert.core.plugin.Plugin`。会话通过 `async with agent.session() as session:` 打开时：

1. `AgentConfig.plugins` 中的每个插件先被**浅拷贝**，确保并发会话互不共享单次运行状态。
2. `plugin.close()` 在 `setup` 之前压入会话的 `AsyncExitStack`，即使初始化中途报错也能按逆序（LIFO）清理。
3. 按配置顺序执行 `await plugin.setup(session)`，向会话注册以下任意组合：
   - **工具**（`session.add_tool(...)`）
   - **生命周期钩子**（`session.hooks.add(...)`）
   - **系统提示词贡献器**（`session.add_contributor(...)`）
   - **共享运行时资源**（`session.resources[...]`，如沙箱或媒体存储）

## 内置插件（`PLUGINS`）

内置插件按用途分组如下。完整字段表见[配置参考](configuration.zh-CN.md#插件配置)。

### 执行与沙箱隔离

| `type` | 配置类 | 后端 | 作用 |
| --- | --- | --- | --- |
| `"sandbox"` | `SandboxPluginConfig` | `SANDBOXES`：`local`、`docker` | 在 `session.resources["sandbox"]` 中提供执行环境：宿主机子进程（`LocalSandbox`），或每个会话一个后台容器（`DockerSandbox`）。 |
| `"tool"` | `ToolPluginConfig` | `TOOLS`：`bash`、`python`、`read_file`、`write_file`、`edit_file`、`read_document`、`read_image`、`read_video` | 向会话注册内置命令行、Python、文件与多模态读取工具（文档目录/分页文本/PDF 页面渲染、原图无损裁剪、视频元信息与按时间段抽帧）以及 `@tool` 自定义函数。 |

- **沙箱行为**：`LocalSandbox` 把文件工具限制在 `workdir` 内，shell 与 Python 命令以宿主机用户权限运行；`DockerSandbox` 为每个会话启动一个容器，命令被中断时先终止该命令的进程组，仅在命令停不下来时重启容器。各类工具在执行时从 `session.resources["sandbox"]` 读取沙箱实例。

### 交互与多智能体编排

| `type` | 配置类 | 后端 | 作用 |
| --- | --- | --- | --- |
| `"cli"` | `CLIPluginConfig` | `COMMANDS`：内置斜杠命令 | 执行工具审批策略（`ask`、`edits`、`auto`），把工作目录、操作系统和日期加入系统提示词，并提供斜杠命令。 |
| `"subagent"` | `SubagentPluginConfig` | — | 提供 `task(prompt)`，在独立子会话中运行提示词（共享父会话的 `MediaStore` 并将 token 用量合并回父会话），最大嵌套深度为 `max_depth`。 |
| `"mcp"` | `MCPPluginConfig` | `MCPServer`：stdio 或 streamable HTTP | 连接外部 MCP 服务端，以 `<server>__<tool>` 暴露工具。需要 `pip install -e 'code[mcp]'`。 |

### 知识、记忆与检索

| `type` | 配置类 | 后端 | 作用 |
| --- | --- | --- | --- |
| `"skill"` | `SkillPluginConfig` | `paths` 下的 `*/SKILL.md` | 把各技能的 `name` 和 `description` 写入系统提示词，并提供 `skill(name)` 按需加载完整说明。 |
| `"memory"` | `MemoryPluginConfig` | `MEMORIES`：`dict`、`vector` | 提供 `remember(text)` 和 `recall(query)`，并在每次模型调用前把最多 `k` 条召回结果加入系统提示词。 |
| `"search"` | `SearchPluginConfig` | `SEARCHES`：`local` | 提供本地检索工具 `search(query)`，默认索引 `.txt`、`.md` 和 `.jsonl`（在 `suffixes` 中加入 `.pdf`/`.docx`/`.pptx`/`.xlsx` 并安装 `code[docs]` 时可索引富文档）。 |

### 运行时增强与多模态

| `type` | 配置类 | 后端 | 作用 |
| --- | --- | --- | --- |
| `"media"` | `MediaPluginConfig` | `MediaStore`、`MediaPolicy`、`HOOKS["media"]` | 将附件以短引用 `media://` 存入会话临时目录（或持久化到 `root`），并挂载 `MediaHook` 在发往模型前按策略缩放图像、按模型能力在原生 `video_url` 与带时间戳抽帧间自适应切换。用法见[插入文件、图像与视频](apps-and-recipes.zh-CN.md#插入文件图像与视频)。 |
| `"parser"` | `ParserPluginConfig` | `PARSERS`：`hermes`、`qwen` | 对不返回结构化工具调用的模型，从纯文本输出中解析工具调用。 |
| `"replay"` | `ReplayPluginConfig` | `TraceHook` 的 JSONL 文件 | 从 `path` 指定的追踪文件把主会话对话恢复到第 `turn` 轮。 |

## 斜杠命令（`COMMANDS`）

启用 `cli` 插件后，以下斜杠命令在终端 CLI 和浏览器 Web UI 中均可使用：

### 会话与导出

| 命令 | 用法 | 说明 |
| --- | --- | --- |
| `/help` | `/help` | 显示命令列表与快捷键 |
| `/status` | `/status` | 显示模型、端点、工作目录、权限与 token 用量 |
| `/config` | `/config` | 显示当前生效配置（敏感字段已脱敏） |
| `/clear` | `/clear` | 开启新会话 |
| `/export` | `/export [path]` | 将对话导出为 Markdown 文件 |
| `/exit` | `/exit` | 退出当前会话 |

### 上下文与历史

| 命令 | 用法 | 说明 |
| --- | --- | --- |
| `/context` | `/context` | 显示下一次模型调用的 token 估算明细 |
| `/compact` | `/compact [what to dwell on]` | 立即把历史压缩成摘要（需要 `compact` 上下文策略） |
| `/rewind` | `/rewind` | 回到某条历史提示词发送前的状态 |

### 模型、推理与规划

| 命令 | 用法 | 说明 |
| --- | --- | --- |
| `/model` | `/model [name]` | 显示当前模型，或切换到同一端点下的其他模型 |
| `/effort` | `/effort [level]` | 显示或设置推理强度 |
| `/think` | `/think [on\|off]` | 显示或开关推理模式 |
| `/plan` | `/plan <task>` | 先为任务拟定计划，确认后再执行 |

### 工具、插件与工作区

| 命令 | 用法 | 说明 |
| --- | --- | --- |
| `/tools` | `/tools` | 列出会话上注册的全部工具 |
| `/permissions` | `/permissions [allow <tool> \| ask <tool> \| mode <ask\|edits\|auto>]` | 显示或修改工具审批规则 |
| `/skills` | `/skills` | 列出可用技能 |
| `/mcp` | `/mcp` | 列出 MCP 服务端及其工具 |
| `/memory` | `/memory [remove <number>]` | 列出已保存记忆，或按编号删除 |
| `/diff` | `/diff` | 显示工作目录中未提交的 git 改动和未跟踪文件 |

## 扩展 AgeRT

注册过的类在其模块导入后就可以按注册键写进 JSON 或 dataclass 配置；不注册也可以，直接在 `type` 里写 `"my_pkg.my_module.MyPlugin"` 这样的点分路径，查找时会自动导入。

按需选择对应的扩展点：单个函数用 `@tool`，打包工具、钩子、提示词与资源用 `Plugin`，跨轮次生命周期检查用 `Hook`，新推理后端用 `Model`。

### 1. 自定义工具（`@tool`）

`@tool` 根据类型注解和文档字符串生成 JSON Schema。声明为 `session: Session` 的参数会接收当前会话，不会出现在模型看到的 schema 里：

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

`Client(..., tools=[...])` 和 `ToolPluginConfig(tools=[...])` 接受同样的工具对象。

### 2. 自定义 `Plugin`

实现 `setup(session)`；如果持有外部资源，再实现 `close()`。下面的例子通过异步 contributor 函数向系统提示词追加一段文本：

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

导入该模块后，`AgentConfig.plugins` 中就可以写 `{"type": "greeting", "tag": "dev"}`。每个会话操作插件的一份浅拷贝，在 `setup` 中赋值的属性只属于该会话。

### 3. 自定义 `Hook`

在 `points` 中声明要订阅的钩子点，在 `on` 中处理。返回 `None` 不改动载荷；抛出 `Stop(reason)` 则以给定原因正常结束运行：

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

在 `AgentConfig.hooks` 中写 `{"type": "tool_limit", "limit": 5}`，或把实例传给 `Client(..., hooks=[...])`。全部生命周期钩子点见[架构与核心运行时](architecture.zh-CN.md#生命周期钩子agertcorehook)。

### 4. 自定义 `Model`

继承 `agert.core.model.Model`（OpenAI 兼容 HTTP 端点可继承 `CompatModel`），并用 `@MODELS.register("my_model")` 注册，随后在 `AgentConfig.model` 中指定 `{"type": "my_model", ...}` 即可选用。

---

**上一篇：** [架构与核心运行时](architecture.zh-CN.md) · **下一篇：** [前端与配方](apps-and-recipes.zh-CN.md)
