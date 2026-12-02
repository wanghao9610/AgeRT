<div align="center">
  <p>
    <img src="docs/srcs/agert-icon.svg" alt="AgeRT" width="84" height="84">
  </p>
  <h1>AgeRT</h1>
  <p><strong>极简内核、可插拔、模块化的 Python 智能体运行时</strong></p>
  <p>
    <img src="https://img.shields.io/badge/python-3.11%2B-blue" alt="Python 3.11+">
    <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green" alt="MIT License"></a>
  </p>
</div>

**语言：** [English](README.md) | 简体中文

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/srcs/agert-showcase-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/srcs/agert-showcase-light.svg">
  <img alt="AgeRT 动态概览：极简无状态内核、内置插件经延迟注册表挂载、同一份配置驱动 CLI / Web UI / MCP / SDK、模型后端在云端 API 与本地 SGLang / vLLM 服务之间切换" src="docs/srcs/agert-showcase-light.svg">
</picture>

**AgeRT**（`agert`）是一个极简内核的 Python 智能体运行时，执行循环之外的所有能力都以插件实现。内核只负责无状态的智能体规格、相互隔离的会话，以及可替换的执行原语（`Loop`、`Context`、`Hooks`）；工具、沙箱、权限审批与斜杠命令、子智能体、MCP 客户端、技能、记忆、检索、媒体、工具调用解析与会话回放全部作为 `Plugin` 写入配置。各类组件统一通过延迟注册表按需加载，同一份配置可运行在多个前端（**CLI**、**Web UI**、**MCP**、**SDK**）背后，后端支持多种云端 API，以及部署在 NVIDIA CUDA 或昇腾（Ascend）NPU 主机上的 **SGLang** / **vLLM** 推理服务。

## 目录

- [目录](#目录)
- [核心设计与特性](#核心设计与特性)
- [架构](#架构)
- [快速开始](#快速开始)
  - [1. 安装与配置](#1-安装与配置)
  - [2. 在终端运行](#2-在终端运行)
  - [3. 使用 Python SDK](#3-使用-python-sdk)
- [文档](#文档)
- [项目结构](#项目结构)
- [致谢](#致谢)
- [许可证](#许可证)

## 核心设计与特性

- **一切皆插件**：内置插件（`tool`、`sandbox`、`cli`、`subagent`、`mcp`、`skill`、`memory`、`search`、`media`、`parser`、`replay`）在 `session.setup()` 时向会话注册工具（含命令行、Python、文件与多模态 `read_document` / `read_image` / `read_video` 工具）、钩子、系统提示词片段与运行时资源，退出时按逆序关闭。内置生命周期钩子（`BudgetHook`、`TraceHook`、`MediaHook`）负责预算限制、追踪记录与模型调用前的 `media://` 附件展开。详见[插件与扩展指南](docs/mds/agert-project/plugins-and-extension.zh-CN.md)。
- **极简无状态内核**：`Agent` 只持有不可变的 `Spec`，一个实例可并发服务多个会话。每个 `Session` 操作各自的插件浅拷贝并独立维护对话状态，由可插拔的 `Loop`（`react`、`plan`）和 `Context`（`full`、`window`、`compact`）策略驱动。
- **延迟注册表机制**：`agert.core.registry` 中的延迟注册表按 `{"type": ...}` 键或点分 Python 路径（`"pkg.mod.Cls"`）解析组件。模块在首次查找时导入，可选依赖包（`anthropic`、`mcp`、`aiohttp`、`Pillow`、`av`、`pypdf`）只在用到的代码路径上加载，延迟导入失败时会在查找报错中一并列出。
- **一套配置，多个前端**：同一份智能体配置可在交互式终端（`agert.app.cli`）、浏览器（`agert.app.web`）、MCP stdio 服务端（`agert.app.mcp`）或 Python 代码（`agert.app.sdk`）中运行，并在全部四个前端统一支持图像、视频及 PDF/Office 文档附件。详见[前端与配方](docs/mds/agert-project/apps-and-recipes.zh-CN.md)。
- **云端 API 与本地推理**：内置多种云端 API 后端（支持图像输入与视频自动抽帧降级，以及离线 `mock`），同时提供对接 **SGLang**、**vLLM** 的 HTTP 客户端与模型家族变体，支持 `image`、`video`、`audio` 输入，并附带 NVIDIA CUDA 12.9 与 Ascend CANN 9.0.1 的推理环境清单与启动配方。详见[模型与本地推理](docs/mds/agert-project/models-and-serving.zh-CN.md)。

## 架构

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/srcs/agert-architecture-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/srcs/agert-architecture-light.svg">
  <img alt="AgeRT 四层微内核架构：前端、极简核心运行时、延迟注册表总线、可插拔生态（内置插件与模型后端）" src="docs/srcs/agert-architecture-light.svg">
</picture>

单轮执行顺序、核心原语和注册表细节见[架构与核心运行时](docs/mds/agert-project/architecture.zh-CN.md)。

## 快速开始

AgeRT 需要 **Python 3.11+**。如需安装可选依赖（`[web,mcp]`、`[media,docs]`、`[claude]`）、启动其余前端、部署本地推理服务或手写插件配置，请见[快速上手](docs/mds/agert-project/getting-started.zh-CN.md)。

### 1. 安装与配置

```bash
python -m pip install -e code
cp .env.example .env
```

编辑 `.env`，填写 Python 环境（`PYTHON_HOME`，或 `CONDA_HOME` 加 `ENV_NAME`）以及要用到的 API 密钥（例如 `DEEPSEEK_API_KEY`）。

### 2. 在终端运行

```bash
agert api/deepseek-v4.1-flash
# 或在启动时指定目标项目目录：
agert -C /path/to/project api/deepseek-v4.1-flash
```

在 `.env` 中配置 `AGERT_RECIPE=api/deepseek-v4.1-flash` 后，可在任意目录直接运行 `agert`；将环境中的 `agert` 软链到 `~/.local/bin/agert` 即可跨 Conda 环境使用。省略子命令时默认启动 `cli`，也可显式换成 `web`、`mcp`、`sdk` 或本地 vLLM / SGLang 配方的 `serve`，或直接调用 `bash code/recipes/run.sh`。

### 3. 使用 Python SDK

```python
import asyncio
from agert import Client, EventKind, load_config, run, tool


@tool
def add(a: int, b: int) -> int:
    """Add two integers."""
    return a + b


async def main() -> None:
    cfg = load_config("code/recipes/api/deepseek-v4.1-flash/sdk.json")

    # 单次运行
    result = await run("Compute 19 + 23 using add.", cfg, tools=[add])
    print(result.message.text)

    # 多轮流式会话
    async with Client(cfg, tools=[add]) as client:
        async for event in client.send("Now add 100 to the previous result."):
            if event.kind is EventKind.TEXT:
                print(event.data, end="", flush=True)


asyncio.run(main())
```

## 文档

按推荐阅读顺序排列：

| 主题 | 说明 | English | 简体中文 |
| --- | --- | --- | --- |
| 快速上手 | 安装可选依赖、配置 `.env`、运行各前端、手写最小插件配置 | [getting-started.md](docs/mds/agert-project/getting-started.md) | [getting-started.zh-CN.md](docs/mds/agert-project/getting-started.zh-CN.md) |
| 架构与核心运行时 | 微内核结构、单轮执行流转、核心原语与延迟注册表机制 | [architecture.md](docs/mds/agert-project/architecture.md) | [architecture.zh-CN.md](docs/mds/agert-project/architecture.zh-CN.md) |
| 插件与扩展指南 | 插件生命周期、内置插件与多模态工具、斜杠命令与自定义扩展 | [plugins-and-extension.md](docs/mds/agert-project/plugins-and-extension.md) | [plugins-and-extension.zh-CN.md](docs/mds/agert-project/plugins-and-extension.zh-CN.md) |
| 前端与配方 | CLI / Web / MCP / SDK 对比、文件/图像/视频附件、快捷键与 `run.sh` 配方 | [apps-and-recipes.md](docs/mds/agert-project/apps-and-recipes.md) | [apps-and-recipes.zh-CN.md](docs/mds/agert-project/apps-and-recipes.zh-CN.md) |
| 模型与本地推理 | 切换模型后端、云端 API、CUDA 与昇腾 NPU 上的 SGLang / vLLM | [models-and-serving.md](docs/mds/agert-project/models-and-serving.md) | [models-and-serving.zh-CN.md](docs/mds/agert-project/models-and-serving.zh-CN.md) |
| 配置参考 | 一一对应的 JSON / Python 示例、`${VAR}` 规则与全量字段表 | [configuration.md](docs/mds/agert-project/configuration.md) | [configuration.zh-CN.md](docs/mds/agert-project/configuration.zh-CN.md) |
| 运行时依赖说明 | CUDA 12.9 与 Ascend CANN 9.0.1 本地推理环境依赖清单 | [README.md](code/requirements/README.md) | [README.zh-CN.md](code/requirements/README.zh-CN.md) |
| Ascend CANN 9.0.1 上的 SGLang | 昇腾 NPU 主机部署 SGLang 的安装说明 | [README.md](code/requirements/torch210_ca901_sglang0519/README.md) | [README.zh-CN.md](code/requirements/torch210_ca901_sglang0519/README.zh-CN.md) |

## 项目结构

```text
.
├── .env.example                 # 环境设置与 API 密钥模板
├── LICENSE                      # MIT 许可证
├── README.md / README.zh-CN.md  # 项目总览（英 / 中）
├── code/
│   ├── pyproject.toml           # 包元数据与可选依赖
│   ├── agert/
│   │   ├── __init__.py          # 延迟导出的公共 API
│   │   ├── app/                 # 前端：cli、web、mcp、sdk
│   │   ├── configs/             # 带类型的配置 dataclass
│   │   ├── core/                # 极简内核：Agent、Session、Registry、loop、context、hook、message、model
│   │   ├── plugins/             # 内置插件与斜杠命令
│   │   └── utils/               # 异步子进程、JSONL 与原子写入、媒体/文档处理、schema 与转换工具
│   ├── recipes/                 # 启动脚本 run.sh 与 API / SGLang / vLLM 配方
│   └── requirements/            # CUDA 12.9 与 Ascend CANN 9.0.1 依赖清单
├── docs/
│   ├── htmls/                   # 交互式项目概览页（agert.html / agert_zh.html）
│   ├── mds/agert-project/       # 项目指南（英 / 中）
│   └── srcs/                    # 项目图标、矢量架构图与动态概览图（SVG）
└── inits/                       # 本地模型权重；`run.sh serve` 优先从这里读取
```

其余顶层目录（`datas/`、`execs/`、`metds/`、`tasks/`、`wkdrs/`）属于开发本项目时使用的 STAR 研究流程，运行 AgeRT 不需要它们；如需在本仓库中启用 STAR 工作流，见[快速上手：配置 `.env`](docs/mds/agert-project/getting-started.zh-CN.md#2-配置-env)中的可选配置说明。

## 致谢

AgeRT 在设计、实现与研发流程上受益于以下开源项目：

- [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness)：插件优先的智能体运行时架构思路。
- [HelloAgents](https://github.com/datawhalechina/hello-agents)：轻量级智能体框架设计与工程实践。
- [MMEngine](https://github.com/open-mmlab/mmengine)：`agert.core.registry` 所借鉴的 `Registry` 注册表与配置构建模式。
- [STAR](https://github.com/wanghao9610/STAR)：贯穿本仓库规划、实现与验证过程的结构化 AI 科研工作流。

同时感谢 **Claude Code**、**Codex** 和 **Antigravity** 在开发实现过程中的 vibe-coding 协助。

## 许可证

本项目以 [MIT 许可证](LICENSE)发布。
