#!/usr/bin/env bash
# Remove temporary benchmark containers created during the 2026-12-30 GPU window.
set -uo pipefail
for c in adapted-bench-isolated adapted-bench-gpu adapted-bench-gpu2 adapted-bench-gpu3 mtp-bench-isolated; do
  podman stop "$c" >/dev/null 2>&1 || true
  podman rm "$c" >/dev/null 2>&1 || true
done
echo "== remaining bench containers:"
podman ps -a --format '{{.Names}} {{.Status}}' | grep -E 'bench' || echo NONE