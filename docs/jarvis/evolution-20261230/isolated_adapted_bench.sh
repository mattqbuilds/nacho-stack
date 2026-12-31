#!/usr/bin/env bash
# Isolated hermes-adapted-model benchmark — STAGED, NOT YET RUN (needs authorized GPU window).
#
# Loads /var/srv/data/ai/models/qwen4-hermes-adapted/Qwen4-35B-A3B-hermes-adapted-Q4_K_XL.gguf
# (38,799,421,664 bytes, GGUF magic verified, hf CLI integrity check passed) in an
# isolated container on port 8092 with production-equivalent flags, then runs:
#   1. smoke chat completion
#   2. the tool-reliability harness against it (HARNESS_BASE=...:8092/v1)
#
# Purpose: model SUITABILITY evidence (chat + tool-call correctness), not speed.
# Preconditions: production q4xl-8082 STOPPED (authorized window only).
# Rollback: bench container removed at end; production restarted per runbook.

set -euo pipefail
IMAGE="ghcr.io/ggml-org/llama.cpp:server-cuda"
MODEL_HOST_DIR="/var/srv/data/ai/models/qwen4-hermes-adapted"
GGUF_NAME="Qwen4-35B-A3B-hermes-adapted-Q4_K_XL.gguf"
PORT=8092
HERE="$(dirname "$0")"
OUT="$HERE/evidence"
CTN="adapted-bench-isolated"
mkdir -p "$OUT"

# --- preflight -------------------------------------------------------------
if podman ps --format '{{.Names}}' | grep -qx q4xl-8082; then
  echo "ABORT: production q4xl-8082 is still running. Stop it first (authorized window only)." >&2
  exit 2
fi
[ -f "$MODEL_HOST_DIR/$GGUF_NAME" ] || { echo "ABORT: adapted model not found" >&2; exit 2; }
FREE_GB=$(df -BG --output=avail /var/srv/data | tail -1 | tr -dc '0-9')
[ "$FREE_GB" -ge 5 ] || { echo "ABORT: only ${FREE_GB}G free on /var/srv/data (need >=5)" >&2; exit 2; }
echo "Preflight OK: prod stopped, adapted model present, ${FREE_GB}G free."

GPU_DEVS=(--device /dev/nvidia0 --device /dev/nvidia1 --device /dev/nvidia-uvm \
          --device /dev/nvidia-uvm-tools --device /dev/nvidiactl --device /dev/nvidia-modeset \
          --device /dev/dri/card0 --device /dev/dri/card1 \
          --device /dev/dri/renderD128 --device /dev/dri/renderD129)

# Production flags mirrored from: podman inspect q4xl-8082 (Config.Cmd)
PROD_FLAGS=(--jinja -ngl 99 -cmoe "-ot" ".ple_.*=CPU" --moe-cache-fit
            --split-mode layer --ctx-size 131072 --parallel 1 --kv-unified
            -fa on -ctk q8_0 -ctv q8_0 --cache-reuse 256 --threads 12 --no-webui)

echo "== adapted model load $(date -u +%FT%TZ)"
podman rm -f "$CTN" >/dev/null 2>&1 || true
podman run -d --name "$CTN" "${GPU_DEVS[@]}" --security-opt label=disable \
  -v "$MODEL_HOST_DIR:/models:ro" \
  -p "127.0.0.1:$PORT:$PORT" \
  "$IMAGE" \
  --model "/models/$GGUF_NAME" --host 0.0.0.0 --port "$PORT" \
  "${PROD_FLAGS[@]}" > /dev/null

# fail fast if the container dies during startup (bad flags, permissions, OOM)
sleep 15
if [ "$(podman inspect -f '{{.State.Running}}' "$CTN" 2>/dev/null)" != "true" ]; then
  echo "ABORT: adapted container exited during startup" >&2
  podman logs --tail 40 "$CTN" >&2
  podman rm -f "$CTN" >/dev/null 2>&1 || true
  exit 3
fi

waited=0
until curl -sf "http://127.0.0.1:$PORT/health" >/dev/null 2>&1; do
  sleep 5; waited=$((waited+5))
  if [ "$waited" -ge 900 ]; then echo "ABORT: not healthy after 900s"; podman logs --tail 30 "$CTN" >&2; podman rm -f "$CTN"; exit 3; fi
done
echo "healthy after ${waited}s"
# /health can return 200 before the model is loaded; confirm with a tiny completion.
warm_ok=0
for _ in $(seq 1 60); do
  w=$(curl -s --max-time 10 http://127.0.0.1:$PORT/v1/chat/completions \
    -H 'Content-Type: application/json' \
    -d '{"messages":[{"role":"user","content":"ok"}],"max_tokens":64,"temperature":0}')
  if echo "$w" | grep -q '"message"' && ! echo "$w" | grep -q '"error"'; then warm_ok=1; break; fi
  sleep 5
done
[ "$warm_ok" = 1 ] || { echo "ABORT: adapted never became service-ready" >&2; podman logs --tail 30 "$CTN" >&2; podman rm -f "$CTN"; exit 3; }
echo "service-ready (warmup passed)"

curl -s "http://127.0.0.1:$PORT/v1/chat/completions" \
  -H 'Content-Type: application/json' \
  -d '{"messages":[{"role":"user","content":"Reply with exactly: ADAPTED-SMOKE-OK"}],"max_tokens":256,"temperature":0}' \
  > "$OUT/adapted-smoke-response.json"
cat "$OUT/adapted-smoke-response.json" | head -c 300; echo
if grep -q 'ADAPTED-SMOKE-OK' "$OUT/adapted-smoke-response.json"; then echo "SMOKE OK"; else echo "WARN: smoke token not found (reasoning/format); harness is the gate"; fi

echo "== tool-reliability harness against adapted model"
HARNESS_BASE="http://127.0.0.1:$PORT/v1" \
  python3 "$HERE/tool_reliability_harness.py" 2>&1 | tee "$OUT/adapted-harness.log" || true

podman rm -f "$CTN" >/dev/null
echo "Done $(date -u +%FT%TZ). Evidence: $OUT/adapted-*"