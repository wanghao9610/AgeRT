# AgeRT runtime dependencies

**Language:** English | [简体中文](README.zh-CN.md)

Choose the environment that matches how you run models:

| Scenario | Recommended Conda env | Python | Guide |
| --- | --- | --- | --- |
| Cloud APIs or remote server only | Any env set in `.env` | 3.11+ | [Standalone runtime](#standalone-runtime) below |
| Local vLLM on NVIDIA CUDA 12.9 | `agert_torch213_cu129_vllm032` | 3.11+ | [Local vLLM stacks](#local-vllm-stacks) below |
| Local vLLM on Ascend CANN 9.0.1 | `agert_torch210_ca901_vllm023` | 3.11+ | [Local vLLM stacks](#local-vllm-stacks) below |
| Local SGLang on NVIDIA CUDA 12.9 | `agert_torch213_cu129_sglang0519` | 3.12 | [SGLang on CUDA 12.9](#sglang-on-cuda-129) |
| Local SGLang on Ascend CANN 9.0.1 | `agert_torch210_ca901_sglang0519` | 3.11 | [SGLang on Ascend CANN 9.0.1](torch210_ca901_sglang0519/README.md) |

When `CONDA_HOME` is set in `.env`, `code/recipes/run.sh` automatically selects `$CONDA_HOME/envs/agert_<stack>` for `cli` and `serve` on `sglang` recipes (on GPU stacks when `PYTHON_HOME` is empty; on NPU stacks always).

## Standalone runtime

Use the interpreter selected by the project root `.env`. From the project root,
resolve it and install the standalone runtime:

```bash
source .env
agert_prefix="${PYTHON_HOME:-${CONDA_HOME}/envs/${ENV_NAME}}"
agert_python="$agert_prefix/bin/python"
if [[ -x "$agert_prefix" && ! -d "$agert_prefix" ]]; then agert_python="$agert_prefix"; fi
"$agert_python" -m pip install -e code
```

Add `claude` for the Anthropic API client, `docs` for PDF and Office document
parsing (`pypdf`, `pypdfium2`, `python-docx`, `python-pptx`, `openpyxl`), `mcp`
for the MCP client and server (`mcp`, `pydantic`), `media` for image and video
processing (`Pillow`, `av`), `web` for the browser interface (`aiohttp`,
`Pygments`), or `dev` for test tooling (`pytest`). For example, to install
multimodal media, document parsing, and MCP support together:

```bash
"$agert_python" -m pip install -e 'code[docs,mcp,media]'
```

## Local vLLM stacks

The vLLM and SGLang model backends are HTTP clients. Install and run the
inference server in its own device environment. The GPU and NPU directories
list the framework versions used by the project for colocated deployments.
The NPU manifest needs the system CANN/ATB runtime and the matching vLLM wheels
supplied by the site wheelhouse.

| File | Contents |
| --- | --- |
| `runtime.txt` | AgeRT and the accelerator-specific framework stack |
| `test.txt` | Offline test tools |
| `extras.txt` | Optional Claude, MCP, Web UI, media, and document dependencies |
| `overrides.txt` / `conda-linux-64.txt` | Stack-specific overrides (CUDA SGLang) or Conda sysroot headers (Ascend vLLM on `x86_64`) |

For vLLM, choose the GPU or NPU stack and install it from the repository root:

```bash
agert_stack=torch213_cu129_vllm032
"$agert_python" -m pip install -r "code/requirements/$agert_stack/runtime.txt"
"$agert_python" -m pip install --no-deps --no-build-isolation -e code
```

Installing `code` in editable mode with `--no-deps` registers the `agert` command in that environment's `bin/` directory without changing the pinned stack packages. Use `torch210_ca901_vllm023` on Ascend hosts. Provide the local wheel index
or use `--find-links` for site-specific wheels. When using Conda compilers on
`x86_64` Ascend hosts (so Triton's C++17 host extensions have glibc headers
declaring `timespec_get`), also install the Conda sysroot packages into the
environment providing `CC`:

```bash
conda install --file code/requirements/torch210_ca901_vllm023/conda-linux-64.txt
```

The vLLM `extras.txt` manifests install `code[claude,docs,mcp,media,web]` (plus
`opencv-python-headless` on CUDA; on Ascend hosts the NPU stack supplies OpenCV,
kept `<4.12` for `numpy<2` if installed manually). Docker sandbox integration
needs the Docker CLI and a running daemon.

## SGLang on CUDA 12.9

Use a separate Python 3.12 environment with FFmpeg 8 for TorchCodec. From the
repository root, install the CUDA 12.9 wheels with the overrides below.
SGLang 0.5.19 defaults to CUDA 13 on PyPI and pins an older OpenAI client.
The overrides select the CUDA 12 libraries and the SDK used by AgeRT:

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

The editable `--no-deps` install registers the `agert` command in this environment without altering the overridden SGLang or OpenAI versions. Pass a recipe or `--config` (and optional `-C DIR` to work in another project directory) to start a session. To include optional Claude, MCP, Web UI, media, and document dependencies or test tools,
add `-r "$agert_stack/extras.txt"` or `-r "$agert_stack/test.txt"` to the
same installation command.

Set `CUDA_HOME` to the local CUDA 12.9 toolkit for kernel compilation. On
hosts whose system C++ library lacks `GLIBCXX_3.4.29`, prepend
`$CONDA_PREFIX/lib/libstdc++.so.6` to `LD_PRELOAD` while this environment is
active so TorchCodec can load FFmpeg.
