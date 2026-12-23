#!/usr/bin/env bash
# rocky-ops launcher — Linux equivalent of scripts/rocky_ops.bat.
# Binds 127.0.0.1 only, clears PYTHONPATH, uses a log/pid under data/.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
unset PYTHONPATH

HOST="${ROCKY_OPS_HOST:-127.0.0.1}"
PORT="${ROCKY_OPS_PORT:-8420}"
PID_FILE="data/rocky_ops.pid"
LOG_FILE="data/rocky-ops.log"

mkdir -p data

case "${1:-start}" in
  start)
    if curl -fsS --max-time 2 "http://${HOST}:${PORT}/api/health" >/dev/null 2>&1; then
      echo "rocky-ops already healthy on http://${HOST}:${PORT}"
      exit 0
    fi
    nohup python3 -m uvicorn rocky_ops.main:app \
      --host "$HOST" --port "$PORT" \
      >>"$LOG_FILE" 2>&1 &
    echo $! > "data/launcher.pid"
    for _ in $(seq 1 40); do
      if curl -fsS --max-time 1 "http://${HOST}:${PORT}/api/health" >/dev/null 2>&1; then
        echo "rocky-ops started on http://${HOST}:${PORT} (log: ${LOG_FILE})"
        exit 0
      fi
      sleep 0.25
    done
    echo "rocky-ops failed to become healthy; see ${LOG_FILE}" >&2
    exit 1
    ;;
  stop)
    if [[ -f "$PID_FILE" ]]; then
      pid="$(cat "$PID_FILE")"
      kill "$pid" 2>/dev/null || true
      for _ in $(seq 1 20); do
        kill -0 "$pid" 2>/dev/null || break
        sleep 0.1
      done
      rm -f "$PID_FILE"
      echo "rocky-ops stopped"
    else
      echo "rocky-ops is not running (no pidfile)"
    fi
    ;;
  status)
    if curl -fsS --max-time 2 "http://${HOST}:${PORT}/api/health" 2>/dev/null; then
      echo
    else
      echo "rocky-ops is not responding on http://${HOST}:${PORT}" >&2
      exit 1
    fi
    ;;
  *)
    echo "usage: $0 {start|stop|status}" >&2
    exit 2
    ;;
esac