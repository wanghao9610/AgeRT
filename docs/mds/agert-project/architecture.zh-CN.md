# 架构与核心运行时

**语言：** [English](architecture.md) | 简体中文 · [返回 README](../../../README.zh-CN.md)

AgeRT 按职责划分为以下包：`agert.app` 是前端，`agert.core` 是运行时内核，`agert.plugins` 是内置扩展，`agert.configs` 是带类型的配置 dataclass。

## 目录

- [心智模型](#心智模型)
- [一轮请求如何流转](#一轮请求如何流转)
- [核心执行原语](#核心执行原语)
  - [`Agent` 与 `Session`](#agent-与-session)
  - [消息模型（`agert.core.message`）](#消息模型agertcoremessage)
  - [执行循环（`agert.core.loop`）](#执行循环agertcoreloop)
  - [上下文策略（`agert.core.context`）](#上下文策略agertcorecontext)
  - [生命周期钩子（`agert.core.hook`）](#生命周期钩子agertcorehook)
- [延迟注册表机制（`agert.core.registry`）](#延迟注册表机制agertcoreregistry)
- [架构约束](#架构约束)

## 心智模型

`agert.core` 只负责轮次编排、上下文编译、生命周期钩子派发与组件查找。其余所有能力（工具、沙箱、权限审批、斜杠命令、子智能体、MCP 客户端、技能、记忆、检索、媒体、工具调用解析与会话回放）都在内核之外以 `Plugin` 实现。

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../../srcs/agert-architecture-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="../../srcs/agert-architecture-light.svg">
  <img alt="AgeRT 四层微内核架构：前端、极简核心运行时、延迟注册表总线、可插拔生态（内置插件与模型后端）" src="../../srcs/agert-architecture-light.svg">
</picture>

## 一轮请求如何流转

从加载配置到会话关闭，一次运行按以下四个阶段推进：

```text
1. Agent.build(cfg)
   └─ 通过延迟注册表解析 model / loop / context / hooks / plugins -> 冻结为不可变 Spec

2. async with agent.session() as session:
   ├─ 将 agent.hooks 加入当前会话
   ├─ 按配置顺序遍历每个 Plugin：
   │    浅拷贝插件 -> 先将 plugin.close() 压入 AsyncExitStack -> 再执行 await plugin.setup(session)
   └─ 触发 HookPoint.START

3. Loop 反复执行 Session.step()，直到回复不含工具调用（或钩子抛出 Stop）：
   ├─ Context.compile(session) 组装请求（CompactContext 压缩时可能触发 HookPoint.BEFORE_SUMMARY）
   ├─ HookPoint.BEFORE_MODEL  ──▶  Model.generate()  ──▶  HookPoint.AFTER_MODEL（累计 token 用量）
   ├─ 依次处理每个 ToolCallBlock：
   │    HookPoint.BEFORE_TOOL ──▶  tool.execute()    ──▶  HookPoint.AFTER_TOOL（追加 ToolResultBlock）
   └─ session.turn 加 1，并触发 HookPoint.TURN_END

4. 会话退出
   ├─ 如有非 Stop 异常离开会话，触发 HookPoint.ERROR
   ├─ 触发 HookPoint.END
   └─ 按 setup 逆序执行所有已登记的 plugin.close()（LIFO）
```

## 核心执行原语

### `Agent` 与 `Session`

- `Agent.build(cfg)` 接收 `AgentConfig` 或普通 `dict`，经由各注册表实例化 `model`、`loop`、`context`、`hooks` 和 `plugins`，冻结保存在 `Spec` 中。
- `await agent.run(prompt, session=None, *, attachments=())` 运行一条提示词（可附带文件、图像、视频或富文档附件），返回 `RunResult(message, messages, usage, turns, stop)`。
- `Session` 保存单次运行的状态：`id`、`messages`、`turn`、`usage`、`tool_calls`、`tools`、`hooks`、`contributors` 和 `resources`。`Agent` 不持有对话状态，因此一个实例可以并发服务多个会话。

### 消息模型（`agert.core.message`）

对话是一个 `Message` 列表，每条消息包含 `role` 和一组不可变的 `Block`：

| Block 类型 | 作用 |
| --- | --- |
| `TextBlock` | 提示词或模型回复的纯文本 |
| `ThinkBlock` | 推理文本；`meta` 保存服务商返回的不透明数据（如 thought signature），在后续轮次原样回传 |
| `ToolCallBlock` | 模型发起的工具调用（`id`、`name`、`args`、`meta`） |
| `ToolResultBlock` | 工具调用的输出块，通过 `id` 与调用对应，带 `is_error` 标记 |
| `MediaBlock` | `image`、`video` 或 `audio` 引用；历史里保留轻量 `media://` URI，发送请求前才由 `MediaHook` 展开 |

### 执行循环（`agert.core.loop`）

- `ReactLoop`（`"react"`）：循环执行 `Session.step`，直到回复不再包含工具调用。每步经 `Context` 组装请求、调用 `Model.generate()`，再依次执行返回的工具调用。
- `PlanLoop`（`"plan"`）：第一步禁用工具并附加 `instruction` 提示词生成计划，之后交给 `ReactLoop`。生成的计划留在历史中，`instruction` 不保留。

### 上下文策略（`agert.core.context`）

- `FullContext`（`"full"`）：发送完整历史。
- `WindowContext`（`"window"`）：发送首条用户消息和最近的若干条消息，总数不超过 `max_messages`。最近一次工具调用及其结果不会被拆开，即使成对保留会超出上限。
- `CompactContext`（`"compact"`）：文本与工具载荷按 UTF-8 JSON 字节数估算 token（`bytes_per_token`，默认 `3.0`），`MediaBlock` 按对应模态单独估算而非统计 URI 或 base64 长度。超过 `max_tokens` 时触发 `HookPoint.BEFORE_SUMMARY`，请模型为较早消息生成摘要，同时原样保留最近 `keep` 条消息、媒体块以及成对的工具调用与结果。

### 生命周期钩子（`agert.core.hook`）

`Hooks.emit(point, session, data)` 按 `priority` 升序（默认 `100`）调用已订阅的钩子。在可替换钩子点上，返回非 `None` 值会替换载荷 `data`；抛出 `Stop(reason)` 会正常结束运行，并在 `RunResult.stop` 中记录 `reason`。

| `HookPoint` | 值 | 可替换 | 触发时机 |
| --- | --- | --- | --- |
| `START` | `"start"` | 否 | 所有插件完成 `setup` 之后 |
| `BEFORE_SUMMARY` | `"before_summary"` | 是 | `CompactContext` 发送摘要请求之前 |
| `BEFORE_MODEL` | `"before_model"` | 是 | 每次调用 `Model.generate()` 之前 |
| `AFTER_MODEL` | `"after_model"` | 是 | `Model.generate()` 返回之后 |
| `BEFORE_TOOL` | `"before_tool"` | 是 | 每次工具调用执行之前 |
| `AFTER_TOOL` | `"after_tool"` | 是 | 工具调用完成或抛出异常之后 |
| `TURN_END` | `"turn_end"` | 否 | 每次 `Session.step` 结束时 |
| `ERROR` | `"error"` | 否 | `Stop` 以外的异常离开会话时 |
| `END` | `"end"` | 否 | 每次会话退出时，早于插件关闭 |

内置钩子：

- `BudgetHook`（`"budget"`）：限制 `max_turns`、`max_tokens` 和 `max_tool_calls`，达到上限时抛出 `Stop(reason)`。
- `TraceHook`（`"trace"`）：在文件锁保护下将事件和 `TURN_END` 快照追加写入 JSONL 文件；`ReplayPlugin`（`"replay"`）可从该文件恢复会话。
- `MediaHook`（`"media"`）：由 `MediaPlugin` 挂载，在发送模型或摘要请求前展开 `media://` 引用，按模型能力缩放图像并在原生 `video_url` 与抽帧 JPEG 之间自适应切换。

## 延迟注册表机制（`agert.core.registry`）

所有可插拔组件都使用 `Registry` 管理：

- **惰性导入**：每个注册表在首次查找时才导入 `locations` 中声明的模块，未选中的可选依赖包（`anthropic`、`mcp`、`aiohttp`、`Pillow`、`av`、`pypdf`）不会被加载。
- **点分路径查找**：`type` 既可以是注册键（如 `"deepseek"`、`"sandbox"`），也可以直接写成 `"my_pkg.my_module.MyPlugin"`，查找时动态导入。
- **导入诊断**：惰性导入失败会被记录下来，查找失败时连同已注册键列表一并输出，不会静默丢失。

<details>
<summary>查看内置注册表与构建模式（<code>build_from_cfg</code> 与 <code>build_flat</code>）</summary>

| 注册表 | 内置键 | 延迟导入路径 |
| --- | --- | --- |
| `MODELS` | 云端 API 后端（含 `mock`）；`sglang` 及家族变体；`vllm` 及家族变体 | `agert.core.model` |
| `LOOPS` | `react`、`plan` | `agert.core.loop` |
| `CONTEXTS` | `full`、`window`、`compact` | `agert.core.context` |
| `HOOKS` | `budget`、`trace`、`media` | `agert.core.hook`、`agert.plugins.media` |
| `PLUGINS` | `cli`、`mcp`、`media`、`memory`、`parser`、`replay`、`sandbox`、`search`、`skill`、`subagent`、`tool` | `agert.plugins.*` |
| `TOOLS` | `bash`、`python`、`read_file`、`write_file`、`edit_file`、`read_document`、`read_image`、`read_video` | `agert.plugins.tool` |
| `SANDBOXES` | `local`、`docker` | `agert.plugins.sandbox` |
| `PARSERS` | `hermes`、`qwen` | `agert.plugins.parser` |
| `SEARCHES` | `local` | `agert.plugins.search` |
| `MEMORIES` | `dict`、`vector` | `agert.plugins.memory` |
| `COMMANDS` | 斜杠命令（`help`、`clear`、`compact`、`model` 等） | `agert.plugins.cli` |
| `SKILLS`、`MEDIAS`、`MCPS` | 无内置键，留给自定义注册 | `agert.plugins.skill`、`agert.plugins.media`、`agert.plugins.mcp` |
| `AGENTS`、`MESSAGES` | 无内置键，留给自定义注册 | — |

注册表通过以下两种函数之一将配置构建成实例：

- `build_from_cfg`（默认）：对嵌套的 `{"type": ...}` 字典、列表与元组，在同一注册表内递归构建。
- `build_flat`（`MODELS`、`PLUGINS` 使用）：嵌套字典原样传入，不递归构建。插件内嵌的配置（如 `sandbox`、`tools`、`store`）属于其他注册表，模型里的嵌套字典（如 `response_format`）只是普通数据。

</details>

## 架构约束

- **半途失败也能清理**：`Session.__aenter__` 先把 `plugin.close` 压入 `AsyncExitStack` 再执行 `plugin.setup(session)`，即使中途某个插件初始化失败，前面已进入的插件也会按逆序关闭。
- **配置层不引入循环导入**：`agert.configs` 以 dataclass 对应各组件的构造参数并提供 `to_dict()` / `from_dict()`；`agert.configs` 会导入 `agert.plugins`，`agert.core` 从不导入 `agert.configs`。
- **工具异常回传给模型**：`tool.execute()` 抛出的未捕获异常会被转换为 `is_error=True` 的 `ToolResultBlock` 返回给模型，不会直接中断会话。

---

**上一篇：** [快速上手](getting-started.zh-CN.md) · **下一篇：** [插件与扩展指南](plugins-and-extension.zh-CN.md)
