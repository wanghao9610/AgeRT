# Models & Local Serving

**Language:** English | [简体中文](models-and-serving.zh-CN.md) · [Back to README](../../../README.md)

Every model backend implements `agert.core.model.Model` and registers in `agert.core.registry.MODELS`. Switching between built-in cloud APIs, offline `mock`, and local SGLang or vLLM servers is a `model` config change.

## Contents

- [Switching Backends in Config](#switching-backends-in-config)
- [Cloud API Backends](#cloud-api-backends)
- [Local Inference Servers (SGLang & vLLM)](#local-inference-servers-sglang--vllm)
  - [Quick Start: Serve & Chat Through Recipes](#quick-start-serve--chat-through-recipes)
  - [Engines & Model-Family Variants](#engines--model-family-variants)
  - [Server Environments (CUDA 12.9 & Ascend CANN 9.0.1)](#server-environments-cuda-129--ascend-cann-901)

## Switching Backends in Config

Because the runtime and plugins speak only `Message` and `Block`, replacing the `model` block moves the same agent across cloud APIs, local servers, and offline tests:

Cloud API:

```json
{"type": "deepseek", "model": "deepseek-v4.1-flash", "thinking": true}
```

Local vLLM server (Qwen family thinking toggle):

```json
{"type": "vllm/qwen", "model": "Qwen/Qwen3-VL-8B-Thinking", "thinking": true}
```

Offline `mock` (no network access):

```json
{"type": "mock", "replies": ["Hello from offline mock."]}
```

## Cloud API Backends

| `type` | Config class | Default `base_url` | Default `api_key_env` | Reasoning field / notes |
| --- | --- | --- | --- | --- |
| `"openai"` | `OpenAIModelConfig` | `https://api.openai.com/v1` | `OPENAI_API_KEY` | Chat Completions API |
| `"responses"` | `ResponsesModelConfig` | `https://api.openai.com/v1` | `OPENAI_API_KEY` | Responses API |
| `"claude"` | `ClaudeModelConfig` | `https://api.anthropic.com` | `ANTHROPIC_API_KEY` | Anthropic API; needs `code[claude]` |
| `"deepseek"` | `DeepSeekModelConfig` | `https://api.deepseek.com` | `DEEPSEEK_API_KEY` | `reasoning_content` |
| `"doubao"` | `DoubaoModelConfig` | `https://ark.cn-beijing.volces.com/api/v3` | `ARK_API_KEY` | `reasoning_content` |
| `"gemini"` | `GeminiModelConfig` | `https://generativelanguage.googleapis.com/v1beta/openai/` | `GEMINI_API_KEY` | OpenAI-compatible endpoint |
| `"glm"` | `GLMModelConfig` | `https://api.z.ai/api/paas/v4` | `ZAI_API_KEY` | `reasoning_content` |
| `"grok"` | `GrokModelConfig` | `https://api.x.ai/v1` | `XAI_API_KEY` | Responses API |
| `"hunyuan"` | `HunyuanModelConfig` | `https://api.hunyuan.cloud.tencent.com/v1` | `HUNYUAN_API_KEY` | — |
| `"kimi"` | `KimiModelConfig` | `https://api.moonshot.ai/v1` | `MOONSHOT_API_KEY` | `reasoning_content` |
| `"minimax"` | `MiniMaxModelConfig` | `https://api.minimax.io/v1` | `MINIMAX_API_KEY` | `reasoning_content`; `image` & `video` |
| `"mistral"` | `MistralModelConfig` | `https://api.mistral.ai/v1` | `MISTRAL_API_KEY` | Structured `"thinking"` chunks (`mistral_signature`) |
| `"qwen"` | `QwenModelConfig` | `https://dashscope.aliyuncs.com/compatible-mode/v1` | `DASHSCOPE_API_KEY` | `reasoning_content` |
| `"mock"` | `MockModelConfig` | — | — | Offline; no network access |

Notes:

- **Reasoning field**: the provider message field carrying reasoning text, read into a `ThinkBlock`.
- **Multimodal input**: all 13 cloud API backends accept `image` input, and `"minimax"` also accepts native `video`. When the `media` plugin is enabled, videos sent to image-only backends (or exceeding `max_video_bytes` / `inline_video_seconds`) are automatically sampled into timestamped JPEG frames.
- **Endpoint and key overrides**: every backend except `mock` accepts `base_url` and `api_key_env` (for example, GLM in mainland China uses `https://open.bigmodel.cn/api/paas/v4`).
- **Claude**: `ClaudeModel` uses the `anthropic` SDK (`pip install -e 'code[claude]'`) and preserves thinking blocks and signatures across turns.
- **Offline testing**: `MockModel` returns `replies=(...)` in order and echoes the latest user message once they run out.

## Local Inference Servers (SGLang & vLLM)

### Quick Start: Serve & Chat Through Recipes

1. Start the inference server on a GPU or NPU host. Weights load from `inits/<ModelName>` if that directory exists, otherwise from the Hugging Face model ID (`MODEL_PATH` overrides both):

   ```bash
   agert serve vllm/torch213_cu129_vllm032/qwen3vl-8b-thinking
   ```

2. In another shell, start any front end (`cli`, `web`, `mcp`, `sdk`) with the same recipe (add `-C /path/to/project` to work in another directory):

   ```bash
   agert vllm/torch213_cu129_vllm032/qwen3vl-8b-thinking
   ```

To connect to a server already running elsewhere, skip `serve` and set `VLLM_BASE_URL` and `VLLM_MODEL` (or `SGLANG_BASE_URL` and `SGLANG_MODEL`) in `.env` or your shell. Launcher options (and equivalent `bash code/recipes/run.sh` commands) are in [Applications & Recipes](apps-and-recipes.md#recipes--launcher-agert--coderecipesrunsh).

### Engines & Model-Family Variants

`SGLangModel` (`"sglang"`, config `SGLangModelConfig`) and `VLLMModel` (`"vllm"`, config `VLLMModelConfig`) inherit `ServedModel`. Each is an HTTP client for a local or remote OpenAI-compatible server, needs no API key by default, and supports `image`, `video`, and `audio` input:

| Engine | `type` | Default `base_url` | Reasoning field |
| --- | --- | --- | --- |
| SGLang | `"sglang"` | `http://127.0.0.1:30000/v1` | `reasoning_content` |
| vLLM | `"vllm"` | `http://127.0.0.1:8000/v1` | `reasoning` |

Each engine also registers **model-family variants** under `<engine>/<family>`: `deepseek`, `gemma`, `glm`, `gpt_oss`, `kimi`, `llama`, `minimax`, `mistral`, and `qwen` (for example `"sglang/qwen"` or `"vllm/qwen"`). When `thinking` is set, the family variant sends that family's switch in `chat_template_kwargs` (such as `enable_thinking` for Qwen).

### Server Environments (CUDA 12.9 & Ascend CANN 9.0.1)

The AgeRT runtime is only an HTTP client; the inference server runs in its own environment. Dependency manifests for local serving stacks live under `code/requirements/`:

| Stack directory | Recommended Conda env | Accelerator | Framework versions | Install guide |
| --- | --- | --- | --- | --- |
| `torch213_cu129_vllm032` | `agert_torch213_cu129_vllm032` | NVIDIA CUDA 12.9 | PyTorch 2.13.0+cu129, vLLM 0.32.0 | [Runtime Dependencies](../../../code/requirements/README.md) |
| `torch213_cu129_sglang0519` | `agert_torch213_cu129_sglang0519` | NVIDIA CUDA 12.9 | PyTorch 2.13.0+cu129, SGLang 0.5.19 (Python 3.12) | [SGLang on CUDA 12.9](../../../code/requirements/README.md#sglang-on-cuda-129) |
| `torch210_ca901_vllm023` | `agert_torch210_ca901_vllm023` | Ascend CANN 9.0.1 | PyTorch 2.10.0, torch-npu 2.10.0.post2, vLLM 0.23.0 with vllm-ascend 0.23.0rc1 | [Runtime Dependencies](../../../code/requirements/README.md) |
| `torch210_ca901_sglang0519` | `agert_torch210_ca901_sglang0519` | Ascend CANN 9.0.1 | PyTorch 2.10.0, torch-npu 2.10.0.post2, SGLang 0.5.19 (Python 3.11) | [SGLang on Ascend CANN 9.0.1](../../../code/requirements/torch210_ca901_sglang0519/README.md) |

How `.env` and `code/recipes/run.sh` select environments:

- **vLLM stacks**: set `CONDA_HOME` + `ENV_NAME` (or `PYTHON_HOME`) in `.env` to point at your active vLLM environment.
- **SGLang stacks**: keep each SGLang stack in its own `$CONDA_HOME/envs/agert_<stack>` environment. When `CONDA_HOME` is set, `run.sh` switches to `agert_<stack>` automatically for `cli` and `serve` on `sglang` recipes (on GPU stacks when `PYTHON_HOME` is empty; on NPU stacks always) so default native-library variables stay isolated.
- **Python versions**: the installation guides pin a specific Python version only for the SGLang stacks.

---

**Previous:** [Applications & Recipes](apps-and-recipes.md) · **Next:** [Configuration Reference](configuration.md)
