# Ascend CANN 9.0.1 上的 SGLang 0.5.19

**语言：** [English](README.md) | 简体中文

此配置使用 **CPython 3.11**，沿用项目 CANN 9.0.1 环境的 PyTorch 2.10.0、`torch-npu` 2.10.0.post2 和 Triton Ascend 3.2.1。SGLang v0.5.19 的官方表列出 CANN 9.0.0 搭配 Python 3.11、9.1.0 搭配 Python 3.12。9.0.1 没有单列，此处选择 3.11，以便使用为 `cp311` 编译的昇腾算子。[上游版本表](https://github.com/sgl-project/sglang/blob/v0.5.19/docs/docs/hardware-platforms/ascend-npus/getting-started/installation.mdx)

在节点加载 CANN Toolkit、kernels 和 NNAL/ATB 9.0.1 后，从项目根目录创建独立环境。

```bash
conda create -n agert_torch210_ca901_sglang0519 python=3.11 pip -y
conda activate agert_torch210_ca901_sglang0519
python -m pip install 'uv>=0.12'
agert_stack=code/requirements/torch210_ca901_sglang0519
```

## 910B / x86_64 原生算子

SGLang v0.5.19 的镜像构建固定使用 `20260826`。下列命令将这批 CANN 9.0.0 算子安装到当前 Conda 环境，以便在 CANN 9.0.1 上测试。其他芯片和主机架构需选择对应的发布文件。[镜像构建配置](https://github.com/sgl-project/sglang/blob/v0.5.19/.github/workflows/release-docker-npu.yml) · [算子发布文件](https://github.com/sgl-project/sgl-kernel-npu/releases/tag/20260826)

```bash
agert_ops="$CONDA_PREFIX/share/sglang-ascend"
export SGLANG_NPU_WHEELHOUSE="$agert_ops/wheels"
mkdir -p "$SGLANG_NPU_WHEELHOUSE" "$agert_ops/opp"
(
    set -e
    cd "$(mktemp -d)"
    release=20260826
    suffix=cann9.0.0-910b-x86_64.zip
    for archive in "custom-ops-$release-torch2.10.0-$suffix" \
                   "ops-transformer-$release-torch2.10.0-$suffix" \
                   "sgl-kernel-npu-$release-torch2.10.0-py311-$suffix"; do
        curl -fLO "https://github.com/sgl-project/sgl-kernel-npu/releases/download/$release/$archive"
        unzip -o "$archive"
    done
    cp ./*.whl "$SGLANG_NPU_WHEELHOUSE/"
    bash ./CANN-custom_ops-none-linux.x86_64.run --install-path="$agert_ops/opp"
    bash ./cann-ops-transformer-custom_linux-x86_64.run --install-path="$agert_ops/opp"
)
source "$agert_ops/opp/vendors/custom_transformer/bin/set_env.bash"
source "$agert_ops/opp/vendors/customize/bin/set_env.bash"
```

## 安装与验证

SGLang 的 PyPI 包会引入 CUDA 13 依赖。下面从指定标签读取 NPU 专用的依赖声明，并在一次解析中安装原生 wheels。

```bash
export SGLANG_NPU_SRC="$(mktemp -d)"
git clone --depth 1 --branch v0.5.19 https://github.com/sgl-project/sglang.git "$SGLANG_NPU_SRC"
cp "$SGLANG_NPU_SRC/python/pyproject_npu.toml" "$SGLANG_NPU_SRC/python/pyproject.toml"

uv pip install --python "$(command -v python)" 'triton==3.2.0'
uv pip install --python "$(command -v python)" \
    -r "$agert_stack/runtime.txt" \
    "${SGLANG_NPU_WHEELHOUSE:?Set this to the matching Ascend wheel directory}"/custom_ops-*.whl \
    "$SGLANG_NPU_WHEELHOUSE"/attentions-*.whl \
    "$SGLANG_NPU_WHEELHOUSE"/deep_ep-*.whl \
    "$SGLANG_NPU_WHEELHOUSE"/sgl_kernel_npu-*.whl
agert_site=$(python -c 'import sysconfig; print(sysconfig.get_path("platlib"))')
chmod go-w "$agert_site/attentions/plugin/libPTAExtensionOPS.so"
python -m pip install --no-deps --no-build-isolation -e code
```

在 `x86_64` 上先装 `triton==3.2.0`，再装 `triton-ascend==3.2.1`。后者依赖前者，并向同一个 `triton` 模块写入昇腾编译器和运行时代码。`attentions` 加载扩展时会检查权限，要求组和其他用户均无写权限。使用 `--no-deps` 以可编辑模式安装 `code` 可注册 `agert` 命令且不改动 SGLang 锁定的 `openai==2.6.1`。如需可选的 Claude、MCP、Web 界面、媒体与文档解析依赖或测试工具，在安装 `runtime.txt` 的 `uv pip install` 命令中追加 `-r "$agert_stack/extras.txt"` 或 `-r "$agert_stack/test.txt"`。

部分 DeepEP wheels 将扩展放在包内，但加载时使用顶层模块名 `deep_ep_cpp`。若当前解释器找不到该模块，按上游说明在此环境的 site-packages 内补上链接。[DeepEP 安装说明](https://github.com/sgl-project/sgl-kernel-npu/blob/2026.05.01.post3/python/deep_ep/README.md)

```bash
python - <<'PY'
from importlib.util import find_spec
from pathlib import Path
from sysconfig import get_path

if find_spec("deep_ep_cpp") is None:
    site = Path(get_path("platlib"))
    extension, = (site / "deep_ep").glob("deep_ep_cpp*.so")
    (site / extension.name).symlink_to(extension.relative_to(site))
PY
```

在能访问 NPU 的节点执行 SGLang 的归一化算子，与 CPU 结果比较，再检查两个入口。手工重建环境后，新终端需重新加载上面的两个 `set_env.bash`。

```bash
python - <<'PY'
import torch
import torch_npu
import attentions
import custom_ops
import deep_ep
from sgl_kernel_npu.norm.l1_norm import l1_norm

x = torch.arange(1, 129, dtype=torch.float32).reshape(4, 32)
actual = l1_norm(x.to("npu")).cpu()
expected = x / x.sum(dim=1, keepdim=True)
torch.testing.assert_close(actual, expected, atol=1e-6, rtol=1e-5)
print(torch.npu.get_device_name(0), (actual - expected).abs().max().item())
PY
python -m sglang.launch_server --help
agert --help
```

此组合已在 910B2C、`x86_64` 和 CANN 9.0.1 上验证单卡推理，包括 AgeRT 对 `/v1/chat/completions` 的实际调用。SGLang 固定的 OpenAI SDK 2.6.1 缺少 AgeRT 部分其他后端使用的 `prompt_cache_options` 参数。
