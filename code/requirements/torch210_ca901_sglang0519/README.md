# SGLang 0.5.19 on Ascend CANN 9.0.1

**Language:** English | [简体中文](README.zh-CN.md)

This stack uses **CPython 3.11** with PyTorch 2.10.0, `torch-npu` 2.10.0.post2, and Triton Ascend 3.2.1 on CANN 9.0.1. In the SGLang v0.5.19 compatibility table, CANN 9.0.0 pairs with Python 3.11 and CANN 9.1.0 pairs with Python 3.12; because 9.0.1 is not listed separately, Python 3.11 is used here so the prebuilt `cp311` Ascend operator packages apply directly. Reference: [upstream Ascend installation guide](https://github.com/sgl-project/sglang/blob/v0.5.19/docs/docs/hardware-platforms/ascend-npus/getting-started/installation.mdx).

After loading the CANN Toolkit, kernels, and NNAL/ATB 9.0.1 on the host, create a dedicated Conda environment from the repository root:

```bash
conda create -n agert_torch210_ca901_sglang0519 python=3.11 pip -y
conda activate agert_torch210_ca901_sglang0519
python -m pip install 'uv>=0.12'
agert_stack=code/requirements/torch210_ca901_sglang0519
```

## Native operators for 910B / x86_64

SGLang v0.5.19 pins operator release `20260826` in its NPU Docker workflow. The commands below install these CANN 9.0.0 operator bundles into the active Conda environment for CANN 9.0.1 testing. Select matching archives if targeting another Ascend chip or host architecture. References: [NPU release workflow](https://github.com/sgl-project/sglang/blob/v0.5.19/.github/workflows/release-docker-npu.yml) · [operator release tag](https://github.com/sgl-project/sgl-kernel-npu/releases/tag/20260826).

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

## Installation and verification

Because the PyPI SGLang package pulls in CUDA 13 dependencies, clone the `v0.5.19` tag with `pyproject_npu.toml` and install everything alongside the native NPU wheels in one resolution step:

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

On `x86_64`, install `triton==3.2.0` before `triton-ascend==3.2.1` so the Ascend compiler and runtime layers populate the `triton` module cleanly. The `attentions` loader requires group/other write bits to be cleared on `libPTAExtensionOPS.so`. Installing `code` with `--no-deps` registers the `agert` command without changing SGLang's pinned `openai==2.6.1`. Add `-r "$agert_stack/extras.txt"` or `-r "$agert_stack/test.txt"` to the `uv pip install` command if you need optional Claude, MCP, Web UI, media, and document dependencies or test tools.

Some DeepEP wheels place the compiled extension inside the `deep_ep` package while importing `deep_ep_cpp` at the top level. If the interpreter cannot import `deep_ep_cpp`, create a symlink in `site-packages` per [the DeepEP README](https://github.com/sgl-project/sgl-kernel-npu/blob/2026.05.01.post3/python/deep_ep/README.md):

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

On a host with NPU access, verify SGLang's NPU normalization operator against CPU and check both entry points (after sourcing the two `set_env.bash` scripts above in any new shell):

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

This combination has been verified for single-card inference on 910B2C, `x86_64`, and CANN 9.0.1, including live AgeRT calls to `/v1/chat/completions`. Note that SGLang's pinned `openai==2.6.1` SDK lacks `prompt_cache_options` used by some other AgeRT backends.
