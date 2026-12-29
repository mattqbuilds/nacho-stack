# Jarvis reliability maintenance runbook — E2E / compression / soak / restart

Status: **BLOCKED**. No PASS report has been manufactured. The controller stays
`RUNNING/BLOCKED` until real evidence exists.

## 1. Compression — config resolved, test pending

Observed 2026-12-29:

- Live context: `model.context_length = 125000`.
- Old compression trigger: `compression.threshold_tokens = 49152` (0.75 x 65,536,
  stale).
- Backup: `~/.hermes/config.yaml.20261229T070000Z.bak`.
- New trigger: `compression.threshold_tokens = 93750` (0.75 x 125,000).
- `hermes config get compression` now reports `threshold: 0.75`,
  `threshold_tokens: 93750`; context remains 125,000.

This fixes the mismatch only. It is not a PASS. The proof is
`compression_test.py`:

1. It waits for a stable idle slot; it does not send inference while another
   task is processing.
2. It requires `threshold_tokens == 93750` and `context_length == 125000`.
3. It builds a ~360 KB prompt containing key `JARVIS-COMP-4471` and a tool
   instruction (`TOOL_OK_88213`).
4. It runs a first turn, then a resumed continuation. PASS requires:
   - first prompt tokens > 93,750 (trigger reached);
   - the first response contains the key and tool output;
   - the continuation recalls both (no lost turns);
   - an explicit compression/compaction log/session event is found.
5. If the log event is not found, the report is `BLOCKED` even if the text
   recalls the facts. Do not hand-write `compression-test.json` to PASS.

Rollback: restore `~/.hermes/config.yaml.20261229T070000Z.bak` (or set
`compression.threshold_tokens` back to 49152 only if the backup is unavailable),
then re-run the consistency check. The test itself never edits the config.

Current runner: `python3 compression_test.py --wait-idle --stable-idle 30`.
It writes `compression-test.json` only when the test completes.

## 2. E2E — Agent Zero endpoint is the blocker

The E2E harness is `e2e_test.py`. It runs the required Agent Zero task-executor
test first, then Hermes delegation, an informational Hermes terminal task, and
computer-use. It does **not** substitute Hermes task execution for Agent Zero.

Observed blocker:

- `/a0/usr/plugins/_model_config/presets.yaml` Default chat/utility:
  `api_base: http://host.docker.internal:8082/v1`.
- Inside the Agent Zero container, `host.docker.internal` resolves to
  `169.254.1.2`; `curl http://169.254.1.2:8082/v1/models` returns connection
  refused.
- Host `ss` shows the q4xl server bound to `127.0.0.1:8082` via pasta; the
  container port mapping is loopback-only.
- Agent Zero therefore cannot reach the live model endpoint. This is an
  infrastructure/topology issue, not a test-result issue.

Approved fix options (maintenance window, no LAN exposure):

1. Preferred: create/join a private Podman network for `q4xl-8082` and
   `agent-zero`; update both preset `api_base` values to the q4xl container
   address (e.g. `http://<q4xl-ip>:8082/v1`). The q4xl server listens inside
   its container; the host mapping remains loopback-only.
2. Alternative: a host-local proxy reachable only from the Agent Zero network
   (not the LAN), forwarding to `127.0.0.1:8082`.
3. Alternative: run Agent Zero with host networking and point the preset at
   `127.0.0.1:8082`.

Backup `/a0/usr/plugins/_model_config/presets.yaml` before editing. Test with:

```bash
env -u PYTHONPATH /var/home/nacho/.local/bin/a0 \
  --host http://127.0.0.1:5080 headless --new-chat \
  --workspace /tmp/a0-e2e --output jsonl --print \
  "Create /tmp/a0-e2e/hello.txt with exactly jarvis-e2e-ok; run sha256sum; return JSON."
```

If the endpoint still refuses, restore the preset and leave E2E BLOCKED. Do not
start a second inference server or use a different model for this test.

After the fix, run `python3 e2e_test.py --wait-idle --stable-idle 30`. The report
is PASS only when `stages.task_execution == PASS` (Agent Zero), delegation PASS,
and computer-use PASS.

## 3. Soak — after E2E and compression PASS

Do not start the 24-hour soak against an unvalidated configuration. After both
reports are PASS, start the soak monitor against the same live config. The
monitor must:

- run at least 24 hours with periodic slot/health/error checks;
- preserve logs and a partial `soak-report.json` with `completed: false`;
- write `completed: true` only after 24 hours and only with a valid summary;
- not publish or mark COMPLETE while the soak is running.

Soak report schema: `start_utc`, `end_utc`, `hours >= 24`, `overall: PASS`,
`errors: []`, `slot_health`, `compression_events`, `notes`.

## 4. Gateway restart — separate shell only

Execute from a separate shell/host, not from inside the gateway process:

```bash
hermes gateway restart
```

Then verify (separate terminal):

```bash
systemctl --user is-active hermes-gateway.service
systemctl --user is-active jarvis-mission.service
systemctl --user show jarvis-mission.service -p MainPID -p NRestarts
cat /var/srv/data/ai/jarvis/afk-mission/heartbeat.json
cat /var/srv/data/ai/jarvis/afk-mission/recovery-test.json
python3 - <<'PY'
import json
s=json.load(open('/var/srv/data/ai/jarvis/afk-mission/state.json'))
print(s['status'], s['current_stage'], s.get('blocked_missing'))
PY
```

Do not bypass the Hermes gateway safety guard. The controller loop is
gateway-independent by design, but that is not proof of a real restart; the
separate-shell test remains required.

## 5. Host reboot — approved maintenance window

Before reboot: record `systemctl --user is-enabled`, linger, boot-unit status,
container start times, controller/supervisor PIDs, and the current state.

After reboot: verify the controller/supervisor start, heartbeat/recovery, q4xl
and Agent Zero containers, `127.0.0.1:8082` health, and the E2E/compression
reports still exist. Enabling boot units is configuration, not proof of a real
reboot; this test is the proof. Do not run the reboot during an active inference
job unless the maintenance window explicitly includes it; the boot unit starts
the model container if stopped, which reloads the model.

## 6. Final acceptance/publication

Only after E2E, compression, soak, gateway restart, and reboot all pass:

1. Run the full acceptance/suite; require all mandatory checks and the full gate.
2. Update docs/README with measured status and the distinction between
   production, historical, and target numbers.
3. Commit/push, verify `origin/main` contains the commit, and only then consider
   publication. No publication or COMPLETE before the soak/restart/reboot gates.