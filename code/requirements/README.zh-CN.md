# AgeRT 运行时依赖

**语言：** [English](README.md) | 简体中文

按模型运行方式选择对应环境：

| 使用场景 | 推荐 Conda 环境名 | Python 版本 | 安装说明 |
| --- | --- | --- | --- |
| 仅云端 API 或连接远端推理服务 | `.env` 指定的任意环境 | 3.11+ | 见下方[独立运行时安装](#独立运行时安装) |
| NVIDIA CUDA 12.9 本地 vLLM | `agert_torch213_cu129_vllm032` | 3.11+ | 见下方[本地 vLLM 环境](#本地-vllm-环境) |
| Ascend CANN 9.0.1 本地 vLLM | `agert_torch210_ca901_vllm023` | 3.11+ | 见下方[本地 vLLM 环境](#本地-vllm-环境) |
| NVIDIA CUDA 12.9 本地 SGLang | `agert_torch213_cu129_sglang0519` | 3.12 | [CUDA 12.9 上的 SGLang](#cuda-129-上的-sglang) |
| Ascend CANN 9.0.1 本地 SGLang | `agert_torch210_ca901_sglang0519` | 3.11 | [Ascend CANN 9.0.1 上的 SGLang 0.5.19](torch210_ca901_sglang0519/README.zh-CN.md) |

在 `.env` 中设置了 `CONDA_HOME` 时，执行 `sglang` 配方的 `cli` 和 `serve` 命令会让 `code/recipes/run.sh` 自动切换到 `$CONDA_HOME/envs/agert_<stack>`（GPU 栈需 `PYTHON_HOME` 留空，NPU 栈始终生效）。

## 独立运行时安装

请使用项目根目录 `.env` 所选定的 Python 解释器。在仓库根目录解析该解释器并安装独立运行时：

```bash
source .env
agert_prefix="${PYTHON_HOME:-${CONDA_HOME}/envs/${ENV_NAME}}"
agert_python="$agert_prefix/bin/python"
if [[ -x "$agert_prefix" && ! -d "$agert_prefix" ]]; then agert_python="$agert_prefix"; fi
"$agert_python" -m pip install -e code
```

按需添加可选依赖组：`claude`（Anthropic API 客户端）、`docs`（PDF 与 Office 文档解析：`pypdf`、`pypdfium2`、`python-docx`、`python-pptx`、`openpyxl`）、`mcp`（MCP 客户端与服务端：`mcp`、`pydantic`）、`media`（图像与视频处理：`Pillow`、`av`）、`web`（浏览器 Web 界面：`aiohttp`、`Pygments`）或 `dev`（`pytest` 测试工具）。例如同时安装多模态媒体、文档解析与 MCP 支持：

```bash
"$agert_python" -m pip install -e 'code[docs,mcp,media]'
```

## 本地 vLLM 环境

vLLM 与 SGLang 模型后端本身是 HTTP 客户端，推理服务端应安装在各自独立的设备环境中。各 GPU 与 NPU 子目录列出了项目用于同机部署的框架版本清单。NPU 清单还依赖宿主系统中的 CANN/ATB 运行时以及本地 wheel 源提供的匹配 vLLM 安装包。

| 文件 | 内容说明 |
| --- | --- |
| `runtime.txt` | AgeRT 及对应加速卡框架栈依赖 |
| `test.txt` | 离线测试工具 |
| `extras.txt` | 可选的 Claude、MCP、Web 界面、媒体与文档解析依赖 |
| `overrides.txt` / `conda-linux-64.txt` | 栈专属覆盖约束（CUDA SGLang）或 Conda sysroot 头文件（`x86_64` Ascend vLLM） |

若使用 vLLM，请在仓库根目录选择对应的 GPU 或 NPU 清单并安装：

```bash
agert_stack=torch213_cu129_vllm032
"$agert_python" -m pip install -r "code/requirements/$agert_stack/runtime.txt"
"$agert_python" -m pip install --no-deps --no-build-isolation -e code
```

用 `--no-deps` 以可编辑模式安装 `code` 可在该环境的 `bin/` 目录注册 `agert` 命令，同时不改动已锁定的推理栈依赖。在 Ascend 主机上请改用 `torch210_ca901_vllm023`，并通过本地 wheel 索引或 `--find-links` 提供站点对应的安装包。若在 `x86_64` Ascend 主机上使用 Conda 编译器（确保 Triton 的 C++17 宿主扩展能找到声明 `timespec_get` 的 glibc 头文件），还需向提供 `CC` 的环境中安装 Conda sysroot 包：

```bash
conda install --file code/requirements/torch210_ca901_vllm023/conda-linux-64.txt
```

vLLM 目录下的 `extras.txt` 会安装 `code[claude,docs,mcp,media,web]`（CUDA 栈同时安装 `opencv-python-headless`；Ascend 主机由 NPU 环境提供 OpenCV，若手动安装需保持 `<4.12` 以兼容 `numpy<2`）。若启用 Docker 沙箱，需要宿主机具备可用的 Docker CLI 与守护进程。

## CUDA 12.9 上的 SGLang

请为 TorchCodec 单独创建一个带 FFmpeg 8 的 Python 3.12 环境。在仓库根目录使用下方 `overrides.txt` 安装 CUDA 12.9 依赖。PyPI 上的 SGLang 0.5.19 默认拉取 CUDA 13 依赖并锁定了较旧的 OpenAI 客户端版本，通过覆盖文件可固定为 CUDA 12 库与 AgeRT 所需的 SDK 版本：

```bash
conda create -n agert_torch213_cu129_sglang0519 -c conda-forge python=3.12 'ffmpeg=8.*'
conda activate agert_torch213_cu129_sglang0519
agert_stack=code/requirements/torch213_cu129_sglang0519
python -m pip install 'uv>=0.12'
uv pip install --python "$(command -v python)" \
    --overrides "$agert_stack/overrides.txt" -r "$agert_stack/runtime.txt"
python -m pip install --no-deps --no-build-isolation -e code
agert --help
```

使用 `--no-deps` 可编辑安装会在当前环境注册 `agert` 命令，且不改动覆写后的 SGLang / OpenAI 版本；启动时传入配方名或 `--config <配置文件>`（加 `-C DIR` 可切换到其他项目目录）。如需同时安装可选的 Claude、MCP、Web 界面、媒体与文档解析依赖或测试工具，可在同一条 `uv pip install` 命令中追加 `-r "$agert_stack/extras.txt"` 或 `-r "$agert_stack/test.txt"`。

若需编译算子内核，请将 `CUDA_HOME` 指向本地 CUDA 12.9 工具链。在系统 C++ 标准库缺少 `GLIBCXX_3.4.29` 的主机上，激活该环境时需将 `$CONDA_PREFIX/lib/libstdc++.so.6` 预置到 `LD_PRELOAD`，以便 TorchCodec 正常加载 FFmpeg。
