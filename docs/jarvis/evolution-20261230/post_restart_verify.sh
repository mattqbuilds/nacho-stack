#!/usr/bin/env bash
# Post-maintenance verification for q4xl-8082 (run after the GPU window restarts production).
# Read-only against production; the harness sends chat completions and writes evidence/.
set -uo pipefail
cd "$(dirname "$0")"
PASS=0; FAIL=0
ok()  { echo "PASS: $*"; PASS=$((PASS+1)); }
bad() { echo "FAIL: $*"; FAIL=$((FAIL+1)); }

echo "== A. API healthy + model listed"
code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 http://127.0.0.1:8082/health)
[ "$code" = 200 ] && ok "health 200" || bad "health $code"
curl -s --max-time 10 http://127.0.0.1:8082/v1/models \
  | grep -q 'Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf' && ok "model listed" || bad "model not listed"

echo "== B. real completion (reasoning-aware: 1024 tokens)"
out=$(curl -s --max-time 180 http://127.0.0.1:8082/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"messages":[{"role":"user","content":"Say ACCEPTANCE-OK"}],"max_tokens":1024,"temperature":0}')
if echo "$out" | grep -q 'ACCEPTANCE-OK'; then ok "completion ACCEPTANCE-OK"; else bad "completion missing ACCEPTANCE-OK"; fi

echo "== C. config vs saved production snapshot"
python3 - <<'PY' && ok "config matches snapshot" || bad "config differs from snapshot"
import json, subprocess, sys
raw = open('evidence/production-snapshot-20261230.json').read()
obj, _ = json.JSONDecoder().raw_decode(raw)
live = json.loads(subprocess.check_output(['podman', 'inspect', 'q4xl-8082']))
def cfg(c):
    return (c['Config']['Cmd'], c['Config']['Entrypoint'],
            [(m['Source'], m['Destination'], m.get('RW')) for m in c['Mounts']],
            c['HostConfig']['RestartPolicy']['Name'])
sys.exit(0 if cfg(live[0]) == cfg(obj[0]) else 1)
PY

echo "== D. LAN proxy path"
code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 http://192.168.0.32:8083/health)
[ "$code" = 200 ] && ok "8083 health 200" || bad "8083 $code"

echo "== E. neighbors / ports"
podman ps --format '{{.Names}} {{.Status}}' | grep -E 'agent-zero|q4xl' || true
ss -tlnp | grep -E ':8742|:5080' || true

echo "== GPU allocation"
nvidia-smi --query-gpu=index,memory.used,memory.free --format=csv,noheader

echo "== summary: PASS=$PASS FAIL=$FAIL"
[ "$FAIL" -eq 0 ]