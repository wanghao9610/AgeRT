#!/usr/bin/env bash
set -euo pipefail

usage() {
    cat <<'USAGE'
Usage: bash run.sh [-C DIR | --cwd DIR] {cli|web|mcp|sdk|serve} [RECIPE] [ARGS...]

  cli api/deepseek-v4.1-flash
  -C /path/to/project cli api/deepseek-v4.1-flash
  web api/gemini-3.5-flash [--host HOST] [--port PORT]
  mcp api/deepseek-v4.1-flash
  sdk api/deepseek-v4.1-flash PROMPT [PROMPT ...]
  serve sglang/torch213_cu129_sglang0519/qwen3vl-8b-thinking [SERVER OPTIONS...]

Use a recipe path relative to this script. Each recipe has JSON files for cli,
web, mcp and sdk. The agent works in the directory you launch it from unless
-C / --cwd is given.

When RECIPE is omitted, AGERT_RECIPE (or AGERT_CONFIG for cli/web/mcp/sdk) from
the environment or .env is used. For sdk with a default recipe, pass -- before
prompts that start with a dash or look like a recipe path.

Local recipes use SGLANG_BASE_URL or VLLM_BASE_URL (including /v1) and
SGLANG_MODEL or VLLM_MODEL to connect to an existing endpoint. Without an
endpoint override, SGLang uses 127.0.0.1:30000 and vLLM uses 127.0.0.1:8000.
Use MODEL_PATH to override the local weights or model ID for serve.
USAGE
}

fail() {
    printf '%s\n' "$*" >&2
    exit 1
}

strip_trailing_slashes() {
    local path="$1"
    while [[ "${path}" != "/" && "${path}" == */ ]]; do
        path="${path%/}"
    done
    printf '%s\n' "${path}"
}

expand_tilde() {
    local value="$1"
    if [[ "${value}" == "~" ]]; then
        [[ -n "${HOME:-}" ]] || fail "HOME is not set; cannot expand '${value}'."
        printf '%s\n' "${HOME}"
    elif [[ "${value}" == "~/"* ]]; then
        [[ -n "${HOME:-}" ]] || fail "HOME is not set; cannot expand '${value}'."
        printf '%s\n' "${HOME}/${value#~/}"
    else
        printf '%s\n' "${value}"
    fi
}

resolve_from_base() {
    local value base
    value="$(expand_tilde "$1")"
    base="$2"
    if [[ "${value}" == /* ]]; then
        printf '%s\n' "${value}"
    else
        printf '%s\n' "${base}/${value}"
    fi
}

env_prefix_of() {
    local path
    path="$(strip_trailing_slashes "$1")"
    if [[ -z "${path}" ]]; then
        return
    fi
    if [[ ! -d "${path}" && ( -f "${path}" || -L "${path}" || "${path}" == */bin/python* ) ]]; then
        path="$(dirname -- "$(dirname -- "${path}")")"
        path="$(strip_trailing_slashes "${path}")"
    fi
    printf '%s\n' "${path}"
}

canonicalize_path() {
    local path dir base
    path="$(strip_trailing_slashes "$1")"
    if [[ -z "${path}" ]]; then
        return
    fi
    if [[ -d "${path}" ]]; then
        (cd -- "${path}" 2>/dev/null && pwd -P) || printf '%s\n' "${path}"
    else
        dir="$(dirname -- "${path}")"
        base="$(basename -- "${path}")"
        if [[ -d "${dir}" ]]; then
            printf '%s/%s\n' "$((cd -- "${dir}" 2>/dev/null && pwd -P) || printf '%s' "${dir}")" "${base}"
        else
            printf '%s\n' "${path}"
        fi
    fi
}

# Conda deactivate/activate hooks may reference unbound backup variables (e.g.
# CONDA_BACKUP_ADDR2LINE); disable nounset temporarily and restore caller flags.
activate_conda_env() {
    local conda_sh="$1" env_dir="$2" flags status=0
    flags="$-"
    set +u
    # shellcheck source=/dev/null
    source "${conda_sh}" && conda activate "${env_dir}" || status=$?
    if [[ "${flags}" == *u* ]]; then set -u; fi
    if [[ "${flags}" == *e* ]]; then set -e; fi
    return "${status}"
}

source_vendor_env() {
    local script="$1" flags status=0
    flags="$-"
    set +u
    # shellcheck source=/dev/null
    source "${script}" || status=$?
    if [[ "${flags}" == *u* ]]; then set -u; fi
    if [[ "${flags}" == *e* ]]; then set -e; fi
    return "${status}"
}

caller_pwd="$(pwd -P)"
has_workdir=false
workdir=""
cwd_shifts=0
consume_cwd() {
    cwd_shifts=0
    while [[ $# -gt 0 ]]; do
        case "$1" in
            -C|--cwd)
                [[ $# -ge 2 ]] || fail "Option $1 requires a directory."
                has_workdir=true
                workdir="$2"
                cwd_shifts=$((cwd_shifts + 2))
                shift 2
                ;;
            --cwd=*)
                has_workdir=true
                workdir="${1#--cwd=}"
                cwd_shifts=$((cwd_shifts + 1))
                shift
                ;;
            -C?*)
                has_workdir=true
                workdir="${1#-C}"
                cwd_shifts=$((cwd_shifts + 1))
                shift
                ;;
            *)
                break
                ;;
        esac
    done
}

consume_cwd "$@"
shift "${cwd_shifts}"

case "${1:-}" in
    -h|--help) usage; exit 0 ;;
    cli|web|mcp|sdk|serve) app="$1"; shift ;;
    *) usage >&2; exit 1 ;;
esac
consume_cwd "$@"
shift "${cwd_shifts}"
if [[ $# -eq 1 && ( "$1" == "-h" || "$1" == "--help" ) ]]; then
    usage
    exit 0
fi

script_path="${BASH_SOURCE[0]}"
while [[ -L "${script_path}" ]]; do
    script_dir="$(cd -- "$(dirname -- "${script_path}")" && pwd -P)"
    script_target="$(readlink "${script_path}")"
    if [[ "${script_target}" == /* ]]; then
        script_path="${script_target}"
    else
        script_path="${script_dir}/${script_target}"
    fi
done
recipes_dir="$(cd -- "$(dirname -- "${script_path}")" && pwd -P)"
ROOT_DIR="$(cd -- "${recipes_dir}/../.." && pwd -P)"
env_file="${ROOT_DIR}/.env"
[[ -f "${env_file}" ]] || fail "Missing ${env_file}. Configure it from .env.example first."
! grep -q $'\r' "${env_file}" || fail "${env_file} has Windows (CRLF) line endings. Convert it to LF line endings first."

if "${has_workdir}"; then
    [[ -n "${workdir}" ]] || fail "Working directory must not be empty."
    workdir="$(expand_tilde "${workdir}")"
    [[ -e "${workdir}" ]] || fail "Working directory does not exist: ${workdir}"
    [[ -d "${workdir}" ]] || fail "Working directory is not a directory: ${workdir}"
    workdir="$(cd -- "${workdir}" 2>/dev/null && pwd -P)" || fail "Cannot enter working directory: ${workdir}"
fi

caller_recipe="${AGERT_RECIPE:-}"
caller_config="${AGERT_CONFIG:-}"
env_peeked=false
env_recipe=""
env_config=""
peek_env_defaults() {
    if "${env_peeked}"; then return; fi
    env_peeked=true
    if [[ -z "${caller_recipe}" && -z "${caller_config}" ]]; then
        # Read defaults in a subshell so .env library exports stay isolated until
        # load_env knows whether this recipe uses the separate SGLang runtime.
        local raw_defaults
        raw_defaults="$(
            set -a
            # shellcheck source=/dev/null
            source "${env_file}" >/dev/null
            printf '%s\n%s\n__AGERT_END__\n' "${AGERT_RECIPE:-}" "${AGERT_CONFIG:-}"
        )"
        {
            IFS= read -r env_recipe || true
            IFS= read -r env_config || true
        } <<< "${raw_defaults}"
    fi
}

recipe=""
config_override=""
if [[ "${app}" == sdk ]]; then
    if [[ $# -ge 1 && "$1" == "--" ]]; then
        shift
    elif [[ $# -ge 1 ]]; then
        if [[ -f "${recipes_dir}/$1/cli.json" || "$1" == api/* || "$1" == sglang/* || "$1" == vllm/* ]]; then
            recipe="$1"
            shift
        else
            peek_env_defaults
            if [[ -z "${caller_recipe}" && -z "${caller_config}" && -z "${env_recipe}" && -z "${env_config}" ]]; then
                recipe="$1"
                shift
            fi
        fi
    fi
elif [[ $# -ge 1 && "$1" != -* ]]; then
    recipe="$1"
    shift
fi

if [[ -z "${recipe}" ]]; then
    if [[ -n "${caller_recipe}" ]]; then
        recipe="${caller_recipe}"
    elif [[ -n "${caller_config}" ]]; then
        config_override="$(resolve_from_base "${caller_config}" "${caller_pwd}")"
    else
        peek_env_defaults
        if [[ -n "${env_recipe}" ]]; then
            recipe="${env_recipe}"
        elif [[ -n "${env_config}" ]]; then
            config_override="$(resolve_from_base "${env_config}" "${ROOT_DIR}")"
        else
            fail "Specify a recipe path or set AGERT_RECIPE / AGERT_CONFIG. See bash run.sh --help."
        fi
    fi
fi

if [[ -n "${recipe}" ]]; then
    if [[ "${recipe}" == ?*/ && "${recipe}" != *//* ]]; then
        recipe="${recipe%/}"
    fi
    case "/${recipe}/" in
        *'/../'*|*'/./'*|*'//'*) fail "Invalid recipe path: ${recipe}" ;;
    esac
    recipe_dir="${recipes_dir}/${recipe}"
    [[ -f "${recipe_dir}/cli.json" ]] || fail "Unknown recipe: ${recipe}"
    engine="${recipe%%/*}"
    case "${engine}" in
        sglang) model_var=SGLANG_MODEL; url_var=SGLANG_BASE_URL; model_port=30000 ;;
        vllm) model_var=VLLM_MODEL; url_var=VLLM_BASE_URL; model_port=8000 ;;
        *) [[ "${app}" != serve ]] || fail "serve requires a SGLang or vLLM recipe." ;;
    esac
else
    [[ "${app}" != serve ]] || fail "serve requires a SGLang or vLLM recipe."
    [[ -f "${config_override}" ]] || fail "Config file not found: ${config_override}"
    engine="config"
fi

if [[ "${engine}" == sglang || "${engine}" == vllm ]]; then
    requested_model="${!model_var:-}"
    requested_url="${!url_var:-}"
    requested_weights="${MODEL_PATH:-}"
    runtime="${recipe#*/}"
    runtime="${runtime%%/*}"
    target_device=gpu
    [[ "${runtime}" != torch210_ca901_* ]] || target_device=npu

    parallel_size=1
    reasoning_parser=""
    tool_parser=hermes
    [[ "${engine}" != sglang ]] || tool_parser=qwen
    case "${recipe##*/}" in
        qwen3vl-8b-instruct) model_id=Qwen/Qwen3-VL-8B-Instruct ;;
        qwen3vl-8b-thinking)
            model_id=Qwen/Qwen3-VL-8B-Thinking
            reasoning_parser=qwen3
            [[ "${engine}" != sglang ]] || reasoning_parser=qwen3-thinking
            ;;
        qwen3.5-27b|qwen3.5-35b-a3b)
            case "${recipe##*/}" in
                qwen3.5-27b) model_id=Qwen/Qwen3.5-27B ;;
                qwen3.5-35b-a3b) model_id=Qwen/Qwen3.5-35B-A3B ;;
            esac
            parallel_size=2
            reasoning_parser=qwen3
            tool_parser=qwen3_coder
            ;;
        *) model_id="${recipe##*/}" ;;
    esac
fi

# SGLang CLI and serve use their own Conda runtime when configured. Keep the
# native libraries from the project's default runtime out of that process.
sglang_runtime=false
[[ "${engine}" != sglang || ( "${app}" != cli && "${app}" != serve ) ]] || sglang_runtime=true
load_env() {
    if "${sglang_runtime}"; then
        local CUDNN_HOME LD_PRELOAD
        if [[ "${target_device}" == gpu ]]; then local LD_LIBRARY_PATH; fi
    fi
    set -a
    # shellcheck source=/dev/null
    source "${env_file}"
    set +a
}
load_env

if [[ "${app}" == serve && "${DEVICE_RESOLVED:-${target_device}}" != "${target_device}" ]]; then
    fail "This ${engine} recipe requires a ${target_device} environment."
fi

conda_home=""
if [[ -n "${CONDA_HOME:-}" ]]; then
    conda_home="$(strip_trailing_slashes "$(resolve_from_base "${CONDA_HOME}" "${ROOT_DIR}")")"
fi

python_bin=""
if [[ -n "${PYTHON_HOME:-}" ]]; then
    python_bin="$(resolve_from_base "${PYTHON_HOME}" "${ROOT_DIR}")"
elif [[ -n "${conda_home}" && -n "${ENV_NAME:-}" ]]; then
    python_bin="${conda_home}/envs/${ENV_NAME}"
fi

if "${sglang_runtime}"; then
    default_prefix="$(env_prefix_of "${python_bin}")"
    default_real_prefix="$(canonicalize_path "${default_prefix}")"
    if [[ -n "${conda_home}" && ( "${target_device}" == npu || -z "${PYTHON_HOME:-}" ) ]]; then
        python_bin="${conda_home}/envs/agert_${runtime}"
    fi
    target_prefix="$(env_prefix_of "${python_bin}")"
    target_real_prefix="$(canonicalize_path "${target_prefix}")"
    # Match both logical and canonical prefixes so symlinked cluster paths and
    # binary PYTHON_HOME entries are stripped from the NPU library path.
    if [[ "${target_device}" == npu && -n "${default_prefix}" && "${default_real_prefix}" != "${target_real_prefix}" ]]; then
        IFS=: read -ra libraries <<< "${LD_LIBRARY_PATH:-}"
        filtered_libs=""
        for lib in "${libraries[@]}"; do
            [[ -n "${lib}" ]] || continue
            lib_trimmed="$(strip_trailing_slashes "${lib}")"
            if [[ "${lib_trimmed}" == "${default_prefix}" || "${lib_trimmed}" == "${default_prefix}/"* ]]; then
                continue
            fi
            if [[ -n "${default_real_prefix}" && ( "${lib_trimmed}" == "${default_real_prefix}" || "${lib_trimmed}" == "${default_real_prefix}/"* ) ]]; then
                continue
            fi
            lib_real="$(canonicalize_path "${lib_trimmed}")"
            if [[ -n "${default_real_prefix}" && ( "${lib_real}" == "${default_real_prefix}" || "${lib_real}" == "${default_real_prefix}/"* ) ]]; then
                continue
            fi
            filtered_libs="${filtered_libs:+${filtered_libs}:}${lib}"
        done
        if [[ -n "${filtered_libs}" ]]; then
            export LD_LIBRARY_PATH="${filtered_libs}"
        else
            unset LD_LIBRARY_PATH
        fi
    fi
fi

[[ -n "${python_bin}" ]] || fail "Set PYTHON_HOME, or set both CONDA_HOME and ENV_NAME, in ${env_file}."
if [[ -d "${python_bin}" ]]; then
    python_bin="$(strip_trailing_slashes "${python_bin}")/bin/python"
fi
[[ -x "${python_bin}" && -f "${python_bin}" ]] || fail "Project Python is not executable: ${python_bin}"
bin_dir="$(cd -- "$(dirname -- "${python_bin}")" && pwd -P)"
python_bin="${bin_dir}/$(basename -- "${python_bin}")"
if "${sglang_runtime}" && [[ -n "${conda_home}" && -d "${bin_dir}/../conda-meta" ]]; then
    conda_sh="${conda_home}/etc/profile.d/conda.sh"
    [[ -r "${conda_sh}" ]] || fail "Conda activation script not found: ${conda_sh}"
    activate_conda_env "${conda_sh}" "$(dirname -- "${bin_dir}")"
fi
[[ -n "${CODE_NAME:-}" ]] || fail "CODE_NAME must be set in ${env_file}."
[[ -d "${ROOT_DIR}/${CODE_NAME}" ]] || fail "Code directory not found: ${ROOT_DIR}/${CODE_NAME}. Check CODE_NAME in ${env_file}."
export PATH="${bin_dir}${PATH:+:${PATH}}"
export ROOT_DIR
export PYTHONPATH="${ROOT_DIR}/${CODE_NAME}${PYTHONPATH:+:${PYTHONPATH}}"

if [[ "${engine}" == sglang || "${engine}" == vllm ]]; then
    served_name="${requested_model:-${!model_var:-${model_id}}}"
    export "${model_var}=${served_name}"
    export "${url_var}=${requested_url:-${!url_var:-http://127.0.0.1:${model_port}/v1}}"
fi

if [[ "${app}" == serve ]]; then
    unset "${model_var}" "${url_var}"
    if [[ -n "${requested_weights}" ]]; then
        weights="$(expand_tilde "${requested_weights}")"
        if [[ "${weights}" != /* && -e "${caller_pwd}/${weights}" ]]; then
            weights="${caller_pwd}/${weights}"
        fi
    elif [[ -n "${MODEL_PATH:-}" ]]; then
        weights="$(expand_tilde "${MODEL_PATH}")"
        if [[ "${weights}" != /* && -e "${ROOT_DIR}/${weights}" ]]; then
            weights="${ROOT_DIR}/${weights}"
        fi
    else
        weights="${ROOT_DIR}/inits/${model_id##*/}"
        [[ -d "${weights}" ]] || weights="${model_id}"
    fi
    if "${has_workdir}"; then
        cd -- "${workdir}"
    fi
    options=(--host 127.0.0.1 --served-model-name "${served_name}")
    if [[ -n "${reasoning_parser}" ]]; then options+=(--reasoning-parser "${reasoning_parser}"); fi
    context_length=32768
    if [[ "${target_device}" == npu ]]; then context_length=16384; fi

    if [[ "${engine}" == sglang ]]; then
        attention_backend=triton
        mm_attention_backend=sdpa
        if [[ "${target_device}" == npu ]]; then
            options+=(--device npu --dtype bfloat16)
            attention_backend=ascend
            mm_attention_backend=ascend_attn
            # Rebuilt environments can have operator bundles without activation hooks.
            for vendor in "${bin_dir}"/../share/sglang-ascend/opp/vendors/{custom_transformer,customize}; do
                if [[ -r "${vendor}/bin/set_env.bash" ]]; then
                    vendor="$(cd -- "${vendor}" && pwd -P)"
                    if [[ ":${ASCEND_CUSTOM_OPP_PATH:-}:" != *":${vendor}:"* ]]; then
                        source_vendor_env "${vendor}/bin/set_env.bash"
                    fi
                fi
            done
        fi
        if [[ "${parallel_size}" != 1 ]]; then options+=(--tp-size "${parallel_size}"); fi
        [[ -x "${bin_dir}/sglang" ]] || fail "SGLang executable not found: ${bin_dir}/sglang"
        exec "${bin_dir}/sglang" serve --model-path "${weights}" "${options[@]}" --port "${model_port}" \
            --context-length "${context_length}" --tool-call-parser "${tool_parser}" \
            --attention-backend "${attention_backend}" --mm-attention-backend "${mm_attention_backend}" \
            --sampling-backend pytorch --cuda-graph-backend-decode disabled --cuda-graph-backend-prefill disabled "$@"
    fi

    if [[ "${target_device}" == npu ]]; then
        options+=(--dtype bfloat16 --max-num-batched-tokens 16384)
    fi
    if [[ "${parallel_size}" != 1 ]]; then options+=(--tensor-parallel-size "${parallel_size}"); fi
    exec "${python_bin}" -m vllm.entrypoints.cli.main serve "${weights}" "${options[@]}" \
        --max-model-len "${context_length}" --enable-auto-tool-choice --tool-call-parser "${tool_parser}" "$@"
fi

if [[ -n "${config_override}" ]]; then
    config="${config_override}"
else
    config="${recipe_dir}/${app}.json"
    [[ -f "${config}" ]] || fail "Config file not found: ${config}"
fi
if "${has_workdir}"; then
    cd -- "${workdir}"
fi
# SDK recipe arguments are literal prompts, including those starting with a dash.
if [[ "${app}" == sdk ]]; then set -- -- "$@"; fi
exec "${python_bin}" -m "agert.app.${app}" --config "${config}" "$@"
