# 模型与本地推理

**语言：** [English](models-and-serving.md) | 简体中文 · [返回 README](../../../README.zh-CN.md)

每个模型后端都实现 `agert.core.model.Model` 并注册在 `agert.core.registry.MODELS` 中。在内置云端 API、离线 `mock` 与本地 SGLang / vLLM 推理服务之间切换，只需要修改 `model` 配置。

## 目录

- [在配置中切换模型后端](#在配置中切换模型后端)
- [云端 API 后端](#云端-api-后端)
- [本地推理服务（SGLang 与 vLLM）](#本地推理服务sglang-与-vllm)
  - [快速上手：用配方启动服务并对话](#快速上手用配方启动服务并对话)
  - [推理引擎与模型家族变体](#推理引擎与模型家族变体)
  - [推理服务环境（CUDA 12.9 与 Ascend CANN 9.0.1）](#推理服务环境cuda-129-与-ascend-cann-901)

## 在配置中切换模型后端

内核与插件只依赖统一的 `Message` 与 `Block` 结构，替换 `model` 字段即可把同一智能体切到云端 API、本地推理服务或离线测试：

云端 API：

```json
{"type": "deepseek", "model": "deepseek-v4.1-flash", "thinking": true}
```

本地 vLLM 服务（带 Qwen 家族推理开关）：

```json
{"type": "vllm/qwen", "model": "Qwen/Qwen3-VL-8B-Thinking", "thinking": true}
```

离线 `mock`（不访问网络）：

```json
{"type": "mock", "replies": ["Hello from offline mock."]}
```

## 云端 API 后端

| `type` | 配置类 | 默认 `base_url` | 默认 `api_key_env` | 推理字段 / 备注 |
| --- | --- | --- | --- | --- |
| `"openai"` | `OpenAIModelConfig` | `https://api.openai.com/v1` | `OPENAI_API_KEY` | Chat Completions API |
| `"responses"` | `ResponsesModelConfig` | `https://api.openai.com/v1` | `OPENAI_API_KEY` | Responses API |
| `"claude"` | `ClaudeModelConfig` | `https://api.anthropic.com` | `ANTHROPIC_API_KEY` | Anthropic API；需安装 `code[claude]` |
| `"deepseek"` | `DeepSeekModelConfig` | `https://api.deepseek.com` | `DEEPSEEK_API_KEY` | `reasoning_content` |
| `"doubao"` | `DoubaoModelConfig` | `https://ark.cn-beijing.volces.com/api/v3` | `ARK_API_KEY` | `reasoning_content` |
| `"gemini"` | `GeminiModelConfig` | `https://generativelanguage.googleapis.com/v1beta/openai/` | `GEMINI_API_KEY` | OpenAI 兼容端点 |
| `"glm"` | `GLMModelConfig` | `https://api.z.ai/api/paas/v4` | `ZAI_API_KEY` | `reasoning_content` |
| `"grok"` | `GrokModelConfig` | `https://api.x.ai/v1` | `XAI_API_KEY` | Responses API |
| `"hunyuan"` | `HunyuanModelConfig` | `https://api.hunyuan.cloud.tencent.com/v1` | `HUNYUAN_API_KEY` | — |
| `"kimi"` | `KimiModelConfig` | `https://api.moonshot.ai/v1` | `MOONSHOT_API_KEY` | `reasoning_content` |
| `"minimax"` | `MiniMaxModelConfig` | `https://api.minimax.io/v1` | `MINIMAX_API_KEY` | `reasoning_content`；支持 `image` 与 `video` |
| `"mistral"` | `MistralModelConfig` | `https://api.mistral.ai/v1` | `MISTRAL_API_KEY` | 结构化 `"thinking"` 块（保留 `mistral_signature`） |
| `"qwen"` | `QwenModelConfig` | `https://dashscope.aliyuncs.com/compatible-mode/v1` | `DASHSCOPE_API_KEY` | `reasoning_content` |
| `"mock"` | `MockModelConfig` | — | — | 离线，不访问网络 |

说明：

- **推理字段**：服务商返回推理文本的消息字段，AgeRT 会把它读成 `ThinkBlock`。
- **多模态输入**：全部 13 个云端 API 后端均支持 `image` 输入，其中 `"minimax"` 同时支持原生 `video`。启用 `media` 插件后，发往仅图像后端（或超出 `max_video_bytes` / `inline_video_seconds` 阈值）的视频会自动抽取为带时间戳的 JPEG 帧。
- **端点与密钥覆盖**：除 `mock` 外，所有后端都接受 `base_url` 和 `api_key_env`（例如中国大陆使用 GLM 时把 `base_url` 设为 `https://open.bigmodel.cn/api/paas/v4`）。
- **Claude**：`ClaudeModel` 使用 `anthropic` SDK（`pip install -e 'code[claude]'`），在多轮对话中保留思考块及其签名。
- **离线测试**：`MockModel` 按顺序返回 `replies=(...)`，用完后回显最近一条用户消息。

## 本地推理服务（SGLang 与 vLLM）

### 快速上手：用配方启动服务并对话

1. 在 GPU 或 NPU 主机上启动推理服务。`inits/<ModelName>` 目录存在时从本地加载权重，否则使用 Hugging Face 模型 ID（`MODEL_PATH` 覆盖两者）：

   ```bash
   agert serve vllm/torch213_cu129_vllm032/qwen3vl-8b-thinking
   ```

2. 在另一个终端里，用同一配方启动任意前端（`cli`、`web`、`mcp`、`sdk`，需要切换工作目录时加 `-C /path/to/project`）：

   ```bash
   agert vllm/torch213_cu129_vllm032/qwen3vl-8b-thinking
   ```

若推理服务已在别处运行，跳过 `serve`，在 `.env` 或 shell 中设置 `VLLM_BASE_URL` 与 `VLLM_MODEL`（或 `SGLANG_BASE_URL` 与 `SGLANG_MODEL`）即可。完整启动器规则（及等价的 `bash code/recipes/run.sh` 用法）见[前端与配方](apps-and-recipes.zh-CN.md#配方与启动器agert--coderecipesrunsh)。

### 推理引擎与模型家族变体

`SGLangModel`（`"sglang"`，配置类 `SGLangModelConfig`）与 `VLLMModel`（`"vllm"`，配置类 `VLLMModelConfig`）继承自 `ServedModel`，均为对接本地或远端 OpenAI 兼容服务的 HTTP 客户端，默认不需要 API 密钥，支持 `image`、`video`、`audio` 输入：

| 引擎 | `type` | 默认 `base_url` | 推理字段 |
| --- | --- | --- | --- |
| SGLang | `"sglang"` | `http://127.0.0.1:30000/v1` | `reasoning_content` |
| vLLM | `"vllm"` | `http://127.0.0.1:8000/v1` | `reasoning` |

每个引擎还以 `<engine>/<family>` 注册了**模型家族变体**：`deepseek`、`gemma`、`glm`、`gpt_oss`、`kimi`、`llama`、`minimax`、`mistral` 和 `qwen`（例如 `"sglang/qwen"`、`"vllm/qwen"`）。设置了 `thinking` 时，家族变体会在 `chat_template_kwargs` 中传入该家族对应的开关（如 Qwen 的 `enable_thinking`）。

### 推理服务环境（CUDA 12.9 与 Ascend CANN 9.0.1）

AgeRT 运行时本身只是 HTTP 客户端，推理服务运行在自己的环境里。`code/requirements/` 为各套本地推理环境提供了依赖清单：

| 环境目录 | 推荐 Conda 环境名 | 加速硬件 | 框架版本 | 安装指南 |
| --- | --- | --- | --- | --- |
| `torch213_cu129_vllm032` | `agert_torch213_cu129_vllm032` | NVIDIA CUDA 12.9 | PyTorch 2.13.0+cu129、vLLM 0.32.0 | [运行时依赖说明](../../../code/requirements/README.zh-CN.md) |
| `torch213_cu129_sglang0519` | `agert_torch213_cu129_sglang0519` | NVIDIA CUDA 12.9 | PyTorch 2.13.0+cu129、SGLang 0.5.19（Python 3.12） | [CUDA 12.9 上的 SGLang](../../../code/requirements/README.zh-CN.md#cuda-129-上的-sglang) |
| `torch210_ca901_vllm023` | `agert_torch210_ca901_vllm023` | Ascend CANN 9.0.1 | PyTorch 2.10.0、torch-npu 2.10.0.post2、vLLM 0.23.0 与 vllm-ascend 0.23.0rc1 | [运行时依赖说明](../../../code/requirements/README.zh-CN.md) |
| `torch210_ca901_sglang0519` | `agert_torch210_ca901_sglang0519` | Ascend CANN 9.0.1 | PyTorch 2.10.0、torch-npu 2.10.0.post2、SGLang 0.5.19（Python 3.11） | [Ascend CANN 9.0.1 上的 SGLang](../../../code/requirements/torch210_ca901_sglang0519/README.zh-CN.md) |

`.env` 与 `code/recipes/run.sh` 的环境配合方式：

- **vLLM 环境**：在 `.env` 中通过 `CONDA_HOME` + `ENV_NAME`（或 `PYTHON_HOME`）指向当前使用的 vLLM 环境。
- **SGLang 环境**：将 SGLang 装在独立的 `$CONDA_HOME/envs/agert_<stack>` 环境中。设置了 `CONDA_HOME` 时，执行 `sglang` 配方的 `cli` 与 `serve` 命令会自动切换到对应 `agert_<stack>`（GPU 栈需 `PYTHON_HOME` 留空，NPU 栈始终生效），并隔离默认环境的原生库变量。
- **Python 版本**：安装文档仅对 SGLang 环境限定了具体 Python 版本。

---

**上一篇：** [前端与配方](apps-and-recipes.zh-CN.md) · **下一篇：** [配置参考](configuration.zh-CN.md)
