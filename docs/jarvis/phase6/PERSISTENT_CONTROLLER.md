# Jarvis AFK persistent controller — Phase 6 implementation

Status: **RUNNING / BLOCKED on missing evidence**. Not COMPLETE. No publication.

This is the implementation of the one-mission, one-persistent-controller,
one-completion-condition model. The controller was the first task because a
prompt alone cannot make an AFK loop survive a gateway restart or host reboot.

## Topology (one controller, one witness)

```text
jarvis-mission.service (systemd user unit, enabled)
  └─ mission_supervisor.py        persistent loop/recovery wrapper
       └─ mission_controller.py   resumable stage runner/state owner
            ├─ state.json          mission/stages/evidence
            ├─ heartbeat.json      liveness/stage
            ├─ supervisor.lock     controller single-instance lock
            └─ recovery-test.json  restart/resume proof
jarvis-mission-observer.service   independent read-only witness/notifier
configs/systemd/q4xl-8082-boot.service
configs/systemd/agent-zero-boot.service
```

The observer is not a controller; it cannot start/stop the mission and does not
claim completion. The supervisor and controller are the only mission writers.
The boot units are conditional: they start a container only if it is not running,
so enabling them does not restart a live inference container.

## One completion condition

`COMPLETE` is written only when all of these are PASS in the current state/evidence:

- `JARVIS_DELEGATION`, `JARVIS_TASK_EXECUTION`, `JARVIS_COMPUTER_USE` — current
  `e2e-report.json` with `overall: PASS` and the matching stage PASS.
- `COMPRESSION` — current `compression-test.json` with `overall: PASS`,
  `threshold_tokens == expected_threshold_tokens`, and key-fact/no-lost-turn/
  tool-pairing checks passing. The live 125,000-context config with
  `threshold_tokens 49,152` is not a PASS by itself.
- `RECOVERY` — current `recovery-test.json` with `status: PASS`, a real
  controller PID, state path, and a non-pending resumed stage.
- `BOOT_PERSISTENCE` — mission and boot units enabled, linger enabled, and the
  q4xl/Agent Zero boot units enabled/active.
- `SOAK` — current `soak-report.json` with `completed: true` and `overall: PASS`
  for the 24–72 h window.
- `JARVIS_ACCEPTANCE` and `DOCS_PUBLISH` — verified acceptance and remote
  publication, as required by the controller's finalize path.

Missing reports are PENDING, not PASS. A stale/weak `COMPLETE` is corrected to
`BLOCKED` by the supervisor before the loop continues. There is no path to
`COMPLETE` that only installs profiles/services or reads an old acceptance report.

## Current state (verified 2026-12-29 ~06:51 UTC)

- `jarvis-mission.service`: active, enabled; supervisor PID 2598070.
- Last controller PID 2599371 at `BLOCKED` when observed; supervisor restarts
  it after its 60 s backoff and records the PID/resume in
  `recovery-test.json`.
- `recovery-test.json`: `status: PASS`, supervisor 2598070, controller
  2599371, previous 2598072, previous/resumed stage BLOCKED.
- `state.json`: `RUNNING`, current stage `BLOCKED`, missing:
  `JARVIS_DELEGATION,JARVIS_TASK_EXECUTION,JARVIS_COMPUTER_USE,COMPRESSION,SOAK`.
- `RECOVERY: PASS`; `BOOT_PERSISTENCE: PASS`.
- `COMPLETE: PENDING`; `BLOCKED: BLOCKED`; no acceptance/publish has run in this
  full-mission state.
- `q4xl-8082-boot.service` and `agent-zero-boot.service`: enabled and active.
  Containers `q4xl-8082` and `agent-zero` remain running with their original
  start times (12-28 00:51 MST and 12-26 18:05 MST); enabling the boot units
  did not restart them.
- Slot busy with external task 289450; the controller no longer runs the
  acceptance audit in the pre-gate path, so it does not wait for or send
  inference on that slot. It blocks on missing evidence instead.

## What was verified

- `mission_controller.py`, `completion_gate.py`, and `mission_supervisor.py`
  compile; runtime and repo copies hash-match. The controller content commit is
  `4ed6e017c3868cee0231e6e9a6507163f24807fd`; the runtime/repo controller
  SHA256 is `2f4c27251f858e188d469c1979e67e57730f0618cb6a715604213f55ed56ff96`.
- The controller reaches the full gate and blocks before acceptance/publish when
  required reports are missing. It does not publish or write COMPLETE.
- A service restart changed supervisor/controller PIDs and preserved state/
  recovery; the supervisor restarted the controller and recorded previous/current
  PIDs. The mission unit stayed active throughout.
- The controller loop is alive: service active/enabled, heartbeat fresh, observer
  active/enabled and reporting RUNNING/BLOCKED.
- Boot units are enabled/active and conditional; container start times were
  unchanged across enabling them.

## What is not verified / still required

- **Live gateway restart**: attempted from inside the gateway (including a
  detached tmux session) and blocked by the Hermes gateway safety guard, which
  refuses to restart the gateway from its own process tree. The controller/supervisor
  do not depend on the gateway for their loop, but the live gateway-restart test
  remains UNVERIFIED until run from a separate shell/host with `hermes gateway
  restart` or an external supervisor. Do not bypass the guard.
- **Host reboot**: boot enablement/linger/boot units are configured, but a real
  reboot was not executed. A reboot test remains for an approved window.
- **E2E delegation/task execution/computer use**: `e2e-report.json` is absent.
  These are not passes.
- **Compression**: `compression-test.json` is absent; the 125,000 vs 49,152
  inconsistency is still open.
- **Soak**: `soak-report.json` is absent; the 24–72 h soak has not run.

## Maintenance update — compression config and E2E endpoint (2026-12-29)

- Compression mismatch resolved in the live config: `threshold_tokens` 49,152 → 93,750 for 125,000 context (0.75). Backup: `~/.hermes/config.yaml.20261229T070000Z.bak`. This is configuration only; no `compression-test.json` PASS yet. `compression_test.py` is running/waiting for a stable idle slot and requires a trigger >93,750, a tool-paired first response, a resumed continuation recalling both facts, and an explicit compression log/session event. If the event is absent, the report is BLOCKED.
- E2E: `e2e_test.py` is ready and runs the required Agent Zero task-executor test first, then Hermes delegation, an informational Hermes terminal task, and computer-use. Agent Zero is BLOCKED by its model preset: `host.docker.internal` → `169.254.1.2:8082`, while the live q4xl server is `127.0.0.1:8082` via pasta (connection refused). `stages.task_execution` therefore remains BLOCKED; a Hermes-only task result is informational and does not replace the Agent Zero path. No E2E PASS report yet.
- Maintenance runbook: `docs/jarvis/phase6/MAINTENANCE_RUNBOOK.md` (compression rollback, Agent Zero endpoint fix options, soak/gateway/reboot/final gates).
- The controller remains `RUNNING`/`BLOCKED`; no COMPLETE/publication. The compression config change is reversible and did not alter inference model/GPU/context settings.

## Resume / operating rules

- Keep one supervisor. Do not start a second controller manually; the supervisor
  lock prevents duplicates.
- Add evidence by running the real test and writing the report:
  - E2E: `e2e-report.json` with per-stage delegation/task/computer use results.
  - Compression: fix or document the threshold consistency, then run a
    compression correctness suite and write `compression-test.json`.
  - Recovery: restart the controller/service and let the supervisor write
    `recovery-test.json`; or rerun the recovery drill.
  - Boot: keep the conditional boot units enabled; verify after a reboot in an
    approved window.
  - Soak: run the 24–72 h soak and write `soak-report.json`.
- Do not edit `state.json` by hand to turn PENDING into PASS. The gate reads
  evidence; hand-writing a PASS would defeat the completion condition.
- Production inference changes remain controlled/reversible: boot units are
  conditional and reversible; no model, quantization, context, GPU split, MTP,
  or thread changes were made. No A/B was run. No inference was sent while the
  slot was busy.

## Repo/source copies

- `scripts/jarvis_afk_controller.py` — runtime `mission_controller.py`
- `scripts/jarvis_afk_supervisor.py` — runtime `mission_supervisor.py`
- `scripts/completion_gate.py` — runtime `completion_gate.py`
- `configs/systemd/q4xl-8082-boot.service`, `agent-zero-boot.service`
- Hash-matched at the time of this write; re-copy/install after any runtime patch.