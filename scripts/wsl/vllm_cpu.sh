#!/usr/bin/env bash
set -Eeuo pipefail

ACTION="${1:-}"
BASE_DIR="${HOME}/.enterprise-sales-ai/vllm-cpu"
VENV_DIR="${BASE_DIR}/venv"
HF_HOME="${BASE_DIR}/huggingface"
HUGGINGFACE_HUB_CACHE="${HF_HOME}/hub"
PID_FILE="${BASE_DIR}/server.pid"
PGID_FILE="${BASE_DIR}/server.pgid"
LOG_FILE="${BASE_DIR}/server.log"
META_FILE="${BASE_DIR}/server.env"
MODEL_SNAPSHOT_FILE="${BASE_DIR}/model.snapshot.json"
mkdir -p "${BASE_DIR}"
export HF_HOME HUGGINGFACE_HUB_CACHE

log() {
  printf '[vllm-cpu] %s\n' "$*"
}

find_tcmalloc() {
  local path
  path="$(ldconfig -p 2>/dev/null | awk '/libtcmalloc_minimal\.so\.4/{print $NF; exit}')"
  if [[ -z "${path}" ]]; then
    path="$(find /usr/lib /lib -name 'libtcmalloc_minimal.so.4' -print -quit 2>/dev/null || true)"
  fi
  printf '%s' "${path}"
}

find_iomp() {
  local path
  path="$(find "${VENV_DIR}" -name 'libiomp5.so' -print -quit 2>/dev/null || true)"
  printf '%s' "${path}"
}

read_pid() {
  [[ -f "${PID_FILE}" ]] && cat "${PID_FILE}" 2>/dev/null || true
}

read_pgid() {
  [[ -f "${PGID_FILE}" ]] && cat "${PGID_FILE}" 2>/dev/null || true
}

system_dependencies_ready() {
  command -v curl >/dev/null 2>&1 &&
  command -v jq >/dev/null 2>&1 &&
  command -v python3 >/dev/null 2>&1 &&
  command -v g++ >/dev/null 2>&1 &&
  command -v ninja >/dev/null 2>&1 &&
  command -v setsid >/dev/null 2>&1 &&
  command -v numactl >/dev/null 2>&1 &&
  command -v lsof >/dev/null 2>&1 &&
  ldconfig -p 2>/dev/null | grep -q 'libnuma\.so\.1' &&
  ldconfig -p 2>/dev/null | grep -q 'libtcmalloc_minimal\.so\.4'
}

stop_server() {
  local pid pgid
  pid="$(read_pid)"
  pgid="$(read_pgid)"

  if [[ -n "${pgid}" ]] && ps -eo pgid= | awk -v g="${pgid}" '$1==g{found=1} END{exit found?0:1}'; then
    log "stopping process group pgid=${pgid}"
    kill -TERM -- "-${pgid}" 2>/dev/null || true
    for _ in $(seq 1 30); do
      if ! ps -eo pgid= | awk -v g="${pgid}" '$1==g{found=1} END{exit found?0:1}'; then
        break
      fi
      sleep 1
    done
    if ps -eo pgid= | awk -v g="${pgid}" '$1==g{found=1} END{exit found?0:1}'; then
      log "forcing process group stop pgid=${pgid}"
      kill -KILL -- "-${pgid}" 2>/dev/null || true
    fi
  elif [[ -n "${pid}" ]] && kill -0 "${pid}" 2>/dev/null; then
    log "stopping pid=${pid}"
    kill "${pid}" 2>/dev/null || true
  else
    log "server is not running"
  fi

  rm -f "${PID_FILE}" "${PGID_FILE}"
  log "server stopped"
}

case "${ACTION}" in
  install-system)
    if [[ "$(id -u)" != "0" ]]; then
      echo "install-system must run as root" >&2
      exit 2
    fi
    export DEBIAN_FRONTEND=noninteractive
    if system_dependencies_ready; then
      log "system dependencies already installed; skipping apt network update"
    else
      APT_UPDATE_LOG="$(mktemp /tmp/enterprise-sales-ai-apt-update.XXXXXX)"
      if ! apt-get update -y 2>&1 | tee "${APT_UPDATE_LOG}"; then
        log "WARNING: apt index refresh failed; trying cached package indexes"
      elif grep -qiE "Temporary failure resolving|Some index files failed" "${APT_UPDATE_LOG}"; then
        log "WARNING: one Ubuntu mirror was unavailable; cached indexes will be used"
      fi
      rm -f "${APT_UPDATE_LOG}"
      apt-get install -y --no-install-recommends \
        ca-certificates curl jq python3 python3-venv python3-pip python3-dev \
        build-essential gcc g++ ninja-build util-linux \
        libtcmalloc-minimal4 libnuma1 numactl procps lsof
    fi
    ldconfig
    if ! ldconfig -p 2>/dev/null | grep -q 'libnuma\.so\.1'; then
      echo "libnuma_runtime_not_found_after_install" >&2
      exit 9
    fi
    if ! command -v g++ >/dev/null 2>&1; then
      echo "cxx_compiler_not_found_after_install" >&2
      exit 10
    fi
    if ! command -v setsid >/dev/null 2>&1; then
      echo "setsid_not_found_after_install" >&2
      exit 12
    fi
    CXX_PROBE="$(mktemp /tmp/enterprise-sales-ai-cxx-probe.XXXXXX)"
    printf 'int main(){return 0;}\n' | g++ -x c++ - -o "${CXX_PROBE}"
    rm -f "${CXX_PROBE}"
    log "system dependencies ready (tcmalloc + NUMA runtime + g++ $(g++ -dumpfullversion -dumpversion) + setsid)"
    ;;

  install-user)
    if [[ "$(uname -m)" != "x86_64" ]]; then
      echo "unsupported_architecture: $(uname -m); expected x86_64" >&2
      exit 3
    fi
    if ! grep -qw avx2 /proc/cpuinfo; then
      echo "cpu_missing_avx2" >&2
      exit 4
    fi
    if [[ ! -x "${VENV_DIR}/bin/python" ]]; then
      log "creating Python environment at ${VENV_DIR}"
      python3 -m venv "${VENV_DIR}"
    fi
    ENVIRONMENT_READY=false
    if "${VENV_DIR}/bin/python" - <<'PYREADY' >/dev/null 2>&1
import setuptools
import vllm
raise SystemExit(0 if setuptools.__version__ == "77.0.3" else 1)
PYREADY
    then
      ENVIRONMENT_READY=true
    fi
    if [[ "${ENVIRONMENT_READY}" == "true" ]]; then
      log "vLLM CPU environment already valid; skipping pip/setuptools reinstall"
    else
      "${VENV_DIR}/bin/python" -m pip install --upgrade "pip<27" "wheel<1" "setuptools==77.0.3"
      if ! "${VENV_DIR}/bin/python" -c 'import vllm' >/dev/null 2>&1; then
        log "resolving latest stable x86 CPU wheel from vLLM releases"
        RELEASE_JSON="$(curl -fsSL https://api.github.com/repos/vllm-project/vllm/releases/latest)"
        WHEEL_URL="$(printf '%s' "${RELEASE_JSON}" | python3 -c '
import json, sys
release = json.load(sys.stdin)
for asset in release.get("assets", []):
    name = str(asset.get("name", ""))
    if "+cpu" in name and "x86_64.whl" in name:
        print(asset.get("browser_download_url", ""))
        break
')"
        if [[ -z "${WHEEL_URL}" ]]; then
          echo "stable_cpu_wheel_not_found" >&2
          exit 5
        fi
        log "installing stable vLLM CPU wheel"
        "${VENV_DIR}/bin/python" -m pip install \
          "${WHEEL_URL}" \
          --extra-index-url https://download.pytorch.org/whl/cpu
      fi
      # Pin only when repair/install was actually needed. Reinstalling an identical
      # setuptools wheel on every release switch wastes time and mutates a healthy venv.
      "${VENV_DIR}/bin/python" -m pip install --no-deps "setuptools==77.0.3"
    fi
    "${VENV_DIR}/bin/python" -m pip check
    "${VENV_DIR}/bin/python" -c 'import setuptools, vllm; print("vllm_version=" + vllm.__version__); print("setuptools_version=" + setuptools.__version__)'
    ;;

  runtime-ready)
    MODEL="${2:?model is required}"
    SYSTEM_READY=false
    ENVIRONMENT_READY=false
    MODEL_READY=false
    SNAPSHOT_PATH=""
    VLLM_VERSION=""
    SETUPTOOLS_VERSION=""

    if system_dependencies_ready; then
      SYSTEM_READY=true
    fi
    if [[ -x "${VENV_DIR}/bin/python" ]]; then
      ENV_INFO="$("${VENV_DIR}/bin/python" - <<'PYENV' 2>/dev/null || true
import json
try:
    import setuptools
    import vllm
    print(json.dumps({
        "ok": setuptools.__version__ == "77.0.3",
        "vllm_version": vllm.__version__,
        "setuptools_version": setuptools.__version__,
    }))
except Exception:
    pass
PYENV
)"
      if [[ -n "${ENV_INFO}" ]]; then
        ENVIRONMENT_READY="$(printf '%s' "${ENV_INFO}" | python3 -c 'import json,sys; print(str(bool(json.load(sys.stdin).get("ok"))).lower())' 2>/dev/null || echo false)"
        VLLM_VERSION="$(printf '%s' "${ENV_INFO}" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("vllm_version", ""))' 2>/dev/null || true)"
        SETUPTOOLS_VERSION="$(printf '%s' "${ENV_INFO}" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("setuptools_version", ""))' 2>/dev/null || true)"
      fi
    fi
    if [[ -f "${MODEL_SNAPSHOT_FILE}" ]]; then
      SNAPSHOT_PATH="$(python3 - "${MODEL}" "${MODEL_SNAPSHOT_FILE}" "${HUGGINGFACE_HUB_CACHE}" <<'PYMODELREADY' 2>/dev/null || true
import json
import sys
from pathlib import Path
model, receipt_name, cache_name = sys.argv[1:]
receipt = Path(receipt_name)
row = json.loads(receipt.read_text(encoding="utf-8"))
if row.get("repo_id") != model:
    raise SystemExit(1)
snapshot = Path(str(row.get("snapshot_path") or "")).resolve()
cache = Path(cache_name).resolve()
if not snapshot.is_dir() or not snapshot.is_relative_to(cache):
    raise SystemExit(1)
if not (snapshot / "config.json").is_file():
    raise SystemExit(1)
if not any(snapshot.glob("*.safetensors")):
    raise SystemExit(1)
print(snapshot)
PYMODELREADY
)"
      if [[ -n "${SNAPSHOT_PATH}" ]]; then
        MODEL_READY=true
      fi
    fi
    python3 - "${SYSTEM_READY}" "${ENVIRONMENT_READY}" "${MODEL_READY}" "${MODEL}" "${SNAPSHOT_PATH}" "${VLLM_VERSION}" "${SETUPTOOLS_VERSION}" <<'PYRUNTIME'
import json, sys
system_ready, environment_ready, model_ready, model, snapshot, vllm_version, setuptools_version = sys.argv[1:]
payload = {
    "ready": system_ready == "true" and environment_ready == "true" and model_ready == "true",
    "system_ready": system_ready == "true",
    "environment_ready": environment_ready == "true",
    "model_ready": model_ready == "true",
    "model": model,
    "snapshot_path": snapshot,
    "vllm_version": vllm_version,
    "setuptools_version": setuptools_version,
}
print(json.dumps(payload, ensure_ascii=False))
PYRUNTIME
    ;;

  prepare-model)
    MODEL="${2:?model is required}"
    if [[ ! -x "${VENV_DIR}/bin/python" ]]; then
      echo "vllm_environment_not_installed" >&2
      exit 6
    fi
    EXISTING_SNAPSHOT="$(python3 - "${MODEL}" "${MODEL_SNAPSHOT_FILE}" "${HUGGINGFACE_HUB_CACHE}" <<'PYEXISTING' 2>/dev/null || true
import json
import sys
from pathlib import Path
model, receipt_name, cache_name = sys.argv[1:]
receipt = Path(receipt_name)
if not receipt.is_file():
    raise SystemExit(1)
row = json.loads(receipt.read_text(encoding="utf-8"))
if row.get("repo_id") != model:
    raise SystemExit(1)
snapshot = Path(str(row.get("snapshot_path") or "")).resolve()
cache = Path(cache_name).resolve()
if not snapshot.is_dir() or not snapshot.is_relative_to(cache):
    raise SystemExit(1)
if not (snapshot / "config.json").is_file() or not any(snapshot.glob("*.safetensors")):
    raise SystemExit(1)
print(snapshot)
PYEXISTING
)"
    if [[ -n "${EXISTING_SNAPSHOT}" ]]; then
      log "model snapshot already prepared; skipping Hugging Face network/cache verification"
      echo "model_snapshot_ready=${EXISTING_SNAPSHOT}"
      echo "model_snapshot_receipt=${MODEL_SNAPSHOT_FILE}"
    else
      log "downloading/verifying model snapshot ${MODEL}"
      "${VENV_DIR}/bin/python" - "${MODEL}" "${MODEL_SNAPSHOT_FILE}" <<'PYMODEL'
from huggingface_hub import snapshot_download
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
model = sys.argv[1]
receipt = Path(sys.argv[2])
path = snapshot_download(repo_id=model, max_workers=4)
resolved = Path(path).resolve()
payload = {
    "repo_id": model,
    "snapshot_path": str(resolved),
    "prepared_at": datetime.now(timezone.utc).isoformat(),
    "config_present": (resolved / "config.json").is_file(),
}
tmp = receipt.with_suffix(receipt.suffix + ".tmp")
tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
os.replace(tmp, receipt)
print(f"model_snapshot_ready={path}")
print(f"model_snapshot_receipt={receipt}")
PYMODEL
    fi
    ;;

  resources)
    MODEL="${2:-HuggingFaceTB/SmolLM2-135M-Instruct}"
    KV_CACHE_GB="${3:-1}"
    python3 - "${MODEL}" "${KV_CACHE_GB}" <<'PYRES'
import glob
import json
import os
import sys
from pathlib import Path

model = sys.argv[1]
kv_cache_gib = float(sys.argv[2])
mem = {}
for line in Path('/proc/meminfo').read_text().splitlines():
    if ':' not in line:
        continue
    key, value = line.split(':', 1)
    parts = value.strip().split()
    if parts and parts[0].isdigit():
        mem[key] = int(parts[0]) * 1024

repo = 'models--' + model.replace('/', '--')
base = Path(os.environ.get('HUGGINGFACE_HUB_CACHE', str(Path.home() / '.cache' / 'huggingface' / 'hub'))) / repo / 'snapshots'
real_files = set()
for item in glob.glob(str(base / '*' / '*.safetensors')):
    try:
        real_files.add(os.path.realpath(item))
    except OSError:
        pass
checkpoint_bytes = sum(os.path.getsize(item) for item in real_files if os.path.exists(item))
checkpoint_gib = checkpoint_bytes / (1024 ** 3)
available_gib = mem.get('MemAvailable', 0) / (1024 ** 3)
total_gib = mem.get('MemTotal', 0) / (1024 ** 3)
swap_free_gib = mem.get('SwapFree', 0) / (1024 ** 3)
# CPU wheel upcasts this model to float32. Estimate weights + KV cache + runtime/warm-up headroom.
# Conservative physical-RAM estimate: float32 weights + fixed integer KV cache + runtime headroom.
# The low-RAM 135M profile fits machines where Qwen 0.5B is correctly skipped.
required_gib = max(2.25, checkpoint_gib * 2.3 + kv_cache_gib + 0.75)
row = {
    'model': model,
    'checkpoint_gib': round(checkpoint_gib, 2),
    'mem_total_gib': round(total_gib, 2),
    'mem_available_gib': round(available_gib, 2),
    'swap_free_gib': round(swap_free_gib, 2),
    'kv_cache_gib': round(kv_cache_gib, 2),
    'estimated_required_gib': round(required_gib, 2),
    'memory_safe': available_gib >= required_gib,
    'reason': 'ok' if available_gib >= required_gib else 'insufficient_physical_memory_for_vllm_cpu_warmup',
}
print(json.dumps(row, ensure_ascii=False))
PYRES
    ;;

  start)
    MODEL="${2:?model is required}"
    PORT="${3:?port is required}"
    API_KEY="${4:?api key is required}"
    MAX_MODEL_LEN="${5:-2048}"
    KV_CACHE_GB="${6:-1}"
    MAX_BATCH_TOKENS="512"
    if (( MAX_MODEL_LEN < MAX_BATCH_TOKENS )); then MAX_BATCH_TOKENS="${MAX_MODEL_LEN}"; fi
    if [[ ! -x "${VENV_DIR}/bin/vllm" ]]; then
      echo "vllm_not_installed" >&2
      exit 6
    fi
    MODEL_SNAPSHOT="$(python3 - "${MODEL}" "${MODEL_SNAPSHOT_FILE}" "${HUGGINGFACE_HUB_CACHE}" <<'PYMODEL'
import json
import sys
from pathlib import Path

model, receipt_name, cache_name = sys.argv[1:]
receipt = Path(receipt_name)
if not receipt.is_file():
    raise SystemExit("model_snapshot_receipt_missing_run_prepare_model")
row = json.loads(receipt.read_text(encoding="utf-8"))
if row.get("repo_id") != model:
    raise SystemExit("model_snapshot_repo_mismatch_run_prepare_model")
snapshot = Path(str(row.get("snapshot_path") or "")).resolve()
cache = Path(cache_name).resolve()
if not snapshot.is_dir() or not snapshot.is_relative_to(cache):
    raise SystemExit("model_snapshot_path_invalid")
if not (snapshot / "config.json").is_file():
    raise SystemExit("model_snapshot_config_missing")
print(snapshot)
PYMODEL
)"
    # Last-resort guard for direct script calls: never measure memory while an old
    # vLLM process is still holding the previous model and KV cache.
    stop_server
    sleep 2
    RESOURCE_JSON="$("$0" resources "${MODEL}" "${KV_CACHE_GB}")"
    if [[ "$(printf '%s' "${RESOURCE_JSON}" | python3 -c 'import json,sys; print(str(json.load(sys.stdin).get("memory_safe", False)).lower())')" != "true" ]]; then
      printf '%s\n' "${RESOURCE_JSON}" >&2
      echo "vllm_cpu_insufficient_memory_preflight_after_cleanup" >&2
      exit 11
    fi
    TC_PATH="$(find_tcmalloc)"
    if [[ -z "${TC_PATH}" ]]; then
      echo "tcmalloc_not_found" >&2
      exit 7
    fi
    IOMP_PATH="$(find_iomp)"
    PRELOAD_PARTS="${TC_PATH}"
    if [[ -n "${IOMP_PATH}" ]]; then
      PRELOAD_PARTS="${IOMP_PATH}:${PRELOAD_PARTS}"
      log "Intel OpenMP runtime enabled: ${IOMP_PATH}"
    else
      log "Intel OpenMP runtime not found; continuing with the available OpenMP runtime"
    fi
    export LD_PRELOAD="${PRELOAD_PARTS}${LD_PRELOAD:+:${LD_PRELOAD}}"
    export VLLM_CPU_KVCACHE_SPACE="${KV_CACHE_GB}"
    export VLLM_CPU_NUM_OF_RESERVED_CPU="1"
    export VLLM_TARGET_DEVICE="cpu"
    export HF_HUB_OFFLINE="1"
    export TRANSFORMERS_OFFLINE="1"
    cat > "${META_FILE}" <<META
MODEL=${MODEL}
PORT=${PORT}
MAX_MODEL_LEN=${MAX_MODEL_LEN}
KV_CACHE_GB=${KV_CACHE_GB}
MAX_BATCH_TOKENS=${MAX_BATCH_TOKENS}
INFERENCE_DEVICE=cpu
MODEL_SOURCE=local_snapshot
MODEL_SNAPSHOT=${MODEL_SNAPSHOT}
NETWORK_REQUIRED=false
META
    : > "${LOG_FILE}"
    log "starting real vLLM CPU server model=${MODEL} source=local_snapshot network_required=false port=${PORT}"
    nohup setsid "${VENV_DIR}/bin/vllm" serve "${MODEL_SNAPSHOT}" \
      --served-model-name "${MODEL}" \
      --host 0.0.0.0 \
      --port "${PORT}" \
      --api-key "${API_KEY}" \
      --dtype float \
      --max-model-len "${MAX_MODEL_LEN}" \
      --max-num-seqs 1 \
      --max-num-batched-tokens "${MAX_BATCH_TOKENS}" \
      --no-enable-prefix-caching \
      --enforce-eager \
      --generation-config vllm \
      > "${LOG_FILE}" 2>&1 &
    SERVER_PID=$!
    echo "${SERVER_PID}" > "${PID_FILE}"
    echo "${SERVER_PID}" > "${PGID_FILE}"
    sleep 2
    if ! kill -0 "${SERVER_PID}" 2>/dev/null; then
      tail -n 100 "${LOG_FILE}" || true
      echo "vllm_server_exited_during_startup" >&2
      exit 8
    fi
    log "server process group started pid=${SERVER_PID} pgid=${SERVER_PID}; model initialization continues in background"
    ;;

  stop)
    stop_server
    ;;

  status)
    PID="$(read_pid)"
    PGID="$(read_pgid)"
    MAIN_RUNNING=false
    GROUP_RUNNING=false
    PROCESS_COUNT=0
    ELAPSED=0
    CPU_PERCENT=0
    RSS_MB=0

    if [[ -n "${PID}" ]] && kill -0 "${PID}" 2>/dev/null; then
      MAIN_RUNNING=true
      ELAPSED="$(ps -p "${PID}" -o etimes= | awk '{print $1+0}' || echo 0)"
    fi

    if [[ -n "${PGID}" ]]; then
      PROCESS_ROWS="$(ps -eo pid=,pgid=,pcpu=,rss=,comm= | awk -v g="${PGID}" '$2==g{print}' || true)"
      if [[ -n "${PROCESS_ROWS}" ]]; then
        GROUP_RUNNING=true
        read -r PROCESS_COUNT CPU_PERCENT RSS_KB < <(printf '%s\n' "${PROCESS_ROWS}" | awk 'NF{count++;cpu+=$3;rss+=$4} END{printf "%d %.1f %d\n", count+0, cpu+0, rss+0}')
        RSS_MB="$(awk -v kb="${RSS_KB:-0}" 'BEGIN {printf "%.1f", kb/1024}')"
      fi
    fi

    ORPHANED=false
    if [[ "${GROUP_RUNNING}" == "true" && "${MAIN_RUNNING}" != "true" ]]; then
      ORPHANED=true
    fi

    if [[ -f "${LOG_FILE}" ]]; then
      LOG_SIZE="$(stat -c %s "${LOG_FILE}" 2>/dev/null || echo 0)"
      LOG_MTIME="$(stat -c %Y "${LOG_FILE}" 2>/dev/null || echo 0)"
    else
      LOG_SIZE=0
      LOG_MTIME=0
    fi
    META_MODEL=""
    META_PORT=0
    META_MAX_MODEL_LEN=0
    META_KV_CACHE_GB=0
    META_MODEL_SOURCE=""
    META_MODEL_SNAPSHOT=""
    META_NETWORK_REQUIRED=""
    if [[ -f "${META_FILE}" ]]; then
      while IFS='=' read -r key value; do
        case "${key}" in
          MODEL) META_MODEL="${value}" ;;&
          PORT) META_PORT="${value}" ;;&
          MAX_MODEL_LEN) META_MAX_MODEL_LEN="${value}" ;;&
          KV_CACHE_GB) META_KV_CACHE_GB="${value}" ;;&
          MODEL_SOURCE) META_MODEL_SOURCE="${value}" ;;&
          MODEL_SNAPSHOT) META_MODEL_SNAPSHOT="${value}" ;;&
          NETWORK_REQUIRED) META_NETWORK_REQUIRED="${value}" ;;&
        esac
      done < "${META_FILE}"
    fi
    printf '{"installed":%s,"running":%s,"main_running":%s,"group_running":%s,"orphaned":%s,"pid":"%s","pgid":"%s","process_count":%s,"elapsed_seconds":%s,"cpu_percent":"%s","rss_mb":"%s","log_size":%s,"log_mtime_epoch":%s,"model":"%s","model_source":"%s","model_snapshot":"%s","network_required":"%s","port":%s,"max_model_len":%s,"kv_cache_gb":%s,"base_dir":"%s","log_file":"%s"}\n' \
      "$( [[ -x "${VENV_DIR}/bin/vllm" ]] && echo true || echo false )" \
      "${GROUP_RUNNING}" "${MAIN_RUNNING}" "${GROUP_RUNNING}" "${ORPHANED}" \
      "${PID}" "${PGID}" "${PROCESS_COUNT}" "${ELAPSED:-0}" "${CPU_PERCENT:-0}" "${RSS_MB:-0}" \
      "${LOG_SIZE}" "${LOG_MTIME}" "${META_MODEL}" "${META_MODEL_SOURCE}" "${META_MODEL_SNAPSHOT}" "${META_NETWORK_REQUIRED}" "${META_PORT:-0}" "${META_MAX_MODEL_LEN:-0}" "${META_KV_CACHE_GB:-0}" "${BASE_DIR}" "${LOG_FILE}"
    ;;

  tail)
    if [[ -f "${LOG_FILE}" ]]; then
      tail -n "${2:-80}" "${LOG_FILE}"
    else
      log "server log does not exist yet"
    fi
    ;;

  *)
    echo "usage: $0 {install-system|install-user|runtime-ready|prepare-model|resources|start|stop|status|tail}" >&2
    exit 64
    ;;
esac
