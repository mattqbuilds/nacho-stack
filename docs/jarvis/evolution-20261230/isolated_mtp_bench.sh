#!/usr/bin/env bash
# Isolated MTP benchmark — podman-based, STAGED, NOT YET RUN (needs authorized GPU window).
#
# Production runs /app/llama-server inside container q4xl-8082 (image
# ghcr.io/ggml-org/llama.cpp:server-cuda), so there is no host llama-server.
# This script launches an ISOLATED container on port 8091 with the same image
# and production-equivalent flags, benchmarking MTP speculative decoding:
#   case mtp2    : --spec-type draft-mtp --spec-draft-n-max 2  (production-equivalent)
#   case baseline: no spec flags
#
# Preconditions (see GPU_RUNBOOK.md):
#   - production q4xl-8082 STOPPED (frees both GPUs)
#   - /var/srv/data has >= 5 GB free
#
# Usage: bash isolated_mtp_bench.sh
# Rollback: nothing persistent — the bench container is removed at the end.
#           Production is restarted separately per the runbook.

set -euo pipefail
IMAGE="ghcr.io/ggml-org/llama.cpp:server-cuda"
MODEL_HOST_DIR="/var/srv/data/ai/models/qwen4-ud-q4-k-xl/UD-Q4_K_XL"
GGUF_NAME="Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf"
PORT=8091
OUT="$(dirname "$0")/evidence"
CTN="mtp-bench-isolated"
mkdir -p "$OUT"

# --- preflight -------------------------------------------------------------
if podman ps --format '{{.Names}}' | grep -qx q4xl-8082; then
  echo "ABORT: production q4xl-8082 is still running. Stop it first (authorized window only)." >&2
  exit 2
fi
[ -f "$MODEL_HOST_DIR/$GGUF_NAME" ] || { echo "ABORT: model not found at $MODEL_HOST_DIR" >&2; exit 2; }
FREE_GB=$(df -BG --output=avail /var/srv/data | tail -1 | tr -dc '0-9')
[ "$FREE_GB" -ge 5 ] || { echo "ABORT: only ${FREE_GB}G free on /var/srv/data (need >=5)" >&2; exit 2; }
echo "Preflight OK: prod stopped, model present, ${FREE_GB}G free."

GPU_DEVS=(--device /dev/nvidia0 --device /dev/nvidia1 --device /dev/nvidia-uvm \
          --device /dev/nvidia-uvm-tools --device /dev/nvidiactl --device /dev/nvidia-modeset \
          --device /dev/dri/card0 --device /dev/dri/card1 \
          --device /dev/dri/renderD128 --device /dev/dri/renderD129)

# Production flags mirrored from: podman inspect q4xl-8082 (Config.Cmd)
PROD_FLAGS=(--jinja -ngl 99 -cmoe "-ot" ".ple_.*=CPU" --moe-cache-fit
            --split-mode layer --ctx-size 131072 --parallel 1 --kv-unified
            -fa on -ctk q8_0 -ctv q8_0 --cache-reuse 256 --threads 12 --no-webui)

run_case() {
  local label="$1"; shift
  echo "== case: $label $(date -u +%FT%TZ)"
  podman rm -f "$CTN" >/dev/null 2>&1 || true
  # Production runs with SecurityOpt=["label=disable"] (from podman inspect); without it,
  # SELinux Enforcing denies reading the shared model directory inside a fresh container.
  podman run -d --name "$CTN" "${GPU_DEVS[@]}" --security-opt label=disable \
    -v "$MODEL_HOST_DIR:/models:ro" \
    -p "127.0.0.1:$PORT:$PORT" \
    "$IMAGE" \
    --model "/models/$GGUF_NAME" --host 0.0.0.0 --port "$PORT" \
    "${PROD_FLAGS[@]}" "$@" > /dev/null
  # fail fast if the container dies during startup (bad flags, permissions, OOM)
  sleep 15
  if [ "$(podman inspect -f '{{.State.Running}}' "$CTN" 2>/dev/null)" != "true" ]; then
    echo "ABORT: $label container exited during startup" >&2
    podman logs --tail 40 "$CTN" >&2
    podman rm -f "$CTN" >/dev/null 2>&1 || true
    exit 3
  fi
  # poll /health until ready (cold load observed ~9.5 min with MTP + 131k ctx)
  local waited=0
  until curl -sf "http://127.0.0.1:$PORT/health" >/dev/null 2>&1; do
    sleep 5; waited=$((waited+5))
    if [ "$waited" -ge 900 ]; then echo "ABORT: $label not healthy after 900s"; podman logs --tail 30 "$CTN" >&2; podman rm -f "$CTN"; exit 3; fi
  done
  echo "   healthy after ${waited}s"
  # /health can return 200 before the model is loaded (observed 0s on a cold container),
  # so confirm service with a tiny completion before the measured run.
  local warm_ok=0 w
  for _ in $(seq 1 60); do
    w=$(curl -s --max-time 10 http://127.0.0.1:$PORT/v1/chat/completions \
      -H 'Content-Type: application/json' \
      -d '{"messages":[{"role":"user","content":"ok"}],"max_tokens":64,"temperature":0}')
    if echo "$w" | grep -q '"message"' && ! echo "$w" | grep -q '"error"'; then warm_ok=1; break; fi
    sleep 5
  done
  [ "$warm_ok" = 1 ] || { echo "ABORT: $label never became service-ready" >&2; podman logs --tail 30 "$CTN" >&2; podman rm -f "$CTN"; exit 3; }
  echo "   service-ready (warmup passed)"
  curl -s "http://127.0.0.1:$PORT/v1/chat/completions" \
    -H 'Content-Type: application/json' \
    -d '{"messages":[{"role":"user","content":"Write a 200-word summary of speculative decoding for a senior engineer."}],"max_tokens":256,"temperature":0}' \
    > "$OUT/mtp-$label-response.json"
  # Measure from the response timings: production has no /metrics (501), so /metrics is not used.
  {
    echo "case=$label"
    echo "warmup_ready_s=$waited"
    grep -o '"prompt_per_second":[0-9.]*' "$OUT/mtp-$label-response.json" || true
    grep -o '"predicted_per_second":[0-9.]*' "$OUT/mtp-$label-response.json" || true
    grep -o '"predicted_ms":[0-9.]*' "$OUT/mtp-$label-response.json" || true
    grep -o '"draft_n":[0-9]*' "$OUT/mtp-$label-response.json" || true
    grep -o '"draft_n_accepted":[0-9]*' "$OUT/mtp-$label-response.json" || true
  } > "$OUT/mtp-$label-metrics.txt"
  cat "$OUT/mtp-$label-metrics.txt"
  podman rm -f "$CTN" >/dev/null
  sleep 5
}

run_case mtp2 --spec-type draft-mtp --spec-draft-n-max 2
run_case baseline

echo "Done $(date -u +%FT%TZ). Compare $OUT/mtp-mtp2-metrics.txt vs $OUT/mtp-baseline-metrics.txt"
echo "Interpretation: MTP acceptance rate + decode t/s delta vs baseline."