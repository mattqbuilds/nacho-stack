#!/usr/bin/env bash
# server-up.sh — bring the JARVIS server stack online on the Nacho workstation.
# Idempotent: safe to re-run. Usage:
#   server-up.sh            # primary path: Strata jarvis-primary + Hermes gateway
#   server-up.sh --fallback # Gemma fallback instead of Strata (never both at once)
#
# Invariant (docs/jarvis/FAILOVER.md): Strata primary and llama-gemma fallback
# must NEVER share the 3060. This script stops whichever one isn't wanted.
set -euo pipefail
export PATH="$HOME/.local/bin:/usr/local/bin:/usr/bin:/bin"

ENDPOINT="http://127.0.0.1:8080"
GATEWAY="hermes-gateway.service"
GEMMA="llama-gemma.service"

health() { curl -sS -m 5 "$ENDPOINT/health" 2>/dev/null || true; }

up() { # $1 = what we're bringing up
  echo "[server-up] $1"
}

down_strata() {
  up "stopping Strata primary (ownership-guarded)"
  strata launch --preset jarvis-primary --stop --no-tui 2>/dev/null || true
  sleep 5
}

case "${1:-}" in
  --fallback)
    # Fallback: Gemma only. Strata must be down first so VRAM is released.
    if health | grep -q '"status": *"ok"'; then
      down_strata
    fi
    up "starting $GEMMA"
    systemctl --user start "$GEMMA"
    ;;
  --restore | "")
    # Primary: Strata jarvis-primary on port 8080 + Hermes gateway.
    if health | grep -q '"status": *"ok"'; then
      up "Strata already ready — skipping start"
    else
      up "launching Strata preset 'jarvis-primary' (qwen4-35b-a3b-compact, GPU 1)"
      strata launch --preset jarvis-primary --no-tui
    fi
    if systemctl --user is-active --quiet "$GEMMA"; then
      up "stopping $GEMMA (fallback must not share VRAM)"
      systemctl --user stop "$GEMMA"
    fi
    ;;
  *)
    echo "usage: $0 [--fallback | --restore]"; exit 2
    ;;
esac

# Hermes gateway (systemd user unit, auto-restarts on failure).
if ! systemctl --user is-active --quiet "$GATEWAY"; then
  up "starting $GATEWAY"
  systemctl --user start "$GATEWAY"
fi

# --- verify ---------------------------------------------------------------
sleep 3
h="$(health)"
if [ -n "$h" ]; then
  echo "[server-up] health: $h"
else
  echo "[server-up] WARNING: $ENDPOINT/health not answering yet (model may still be loading)" >&2
fi
echo "[server-up] gateway: $(systemctl --user is-active "$GATEWAY" 2>&1)"
echo "[server-up] done."