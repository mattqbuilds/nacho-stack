# rocky-ops — Rocky Ops Center telemetry bridge (backend)

Phase 2 real-telemetry + Phase 3 agent-lifecycle build. The backend polls real local sources and serves
`/api/snapshot` with schema-strict envelopes. The React UI consumes that
snapshot for kanban, Strata metrics, per-GPU nvidia-smi data, host CPU/RAM,
XTTS/RVC probes, and a real Hermes agent lifecycle projection from the
read-only OTel/session stores. Unconfigured services (XTTS/RVC, Frigate) return
UNAVAILABLE with the probe reason; no fake adapters are registered. The UI is
built and running against the bridge.

Note: this README previously said "no telemetry adapters yet" and was
Windows-only. That is stale; see the Linux section below.

## Layout

| Path | Purpose |
|---|---|
| `rocky_ops/envelope.py` | pydantic envelope models (doc 06 §1); UNAVAILABLE/STALE require a reason |
| `rocky_ops/db.py` | own WAL SQLite schema (doc 06 §2) + strictly read-only foreign DB helper |
| `rocky_ops/adapters/base.py` | adapter interface (doc 06 §5) |
| `rocky_ops/adapters/host_metrics.py` | CPU/RAM/load + sensor availability (psutil) |
| `rocky_ops/adapters/nvidia_smi.py` | per-GPU util/VRAM/temp/power (`nvidia-smi`) |
| `rocky_ops/adapters/strata_metrics.py` | Strata `/health` + `/metrics`, latest request |
| `rocky_ops/adapters/voice_gateway.py` | real XTTS/RVC health probes |
| `rocky_ops/adapters/hermes_gateway.py` | read-only Hermes gateway/channel state |
| `rocky_ops/adapters/hermes_agent.py` | real agent lifecycle from OTel spans + session metadata; verification gate |
| `rocky_ops/adapters/frigate.py` | Frigate `/api/status` when configured |
| `rocky_ops/main.py` | FastAPI app; `/api/health` self-health; `/api/snapshot` |
| `contracts/envelope.schema.json` | generated JSON schema — single source for TS codegen (doc 07 Phase 0) |
| `scripts/rocky_ops.bat` | Windows `start\|stop\|status` — 127.0.0.1:8420, clean env, pythonw |
| `scripts/rocky_ops.sh` | Linux `start\|stop\|status` — 127.0.0.1:8420, clean env, log/pid under `data/` |
| `tests/test_phase0.py` | pytest: envelope integrity, schema, ro-safety, health endpoint |
| `tests/test_real_adapters.py` | pytest: real adapter values, idle/missing/unavailable paths |
| `tests/test_snapshot_phase2.py` | pytest: snapshot integration, no constant/fabricated values |
| `tests/test_hermes_agent.py` | pytest: lifecycle states, open spans, verification gate, missing-data honesty |

## Setup (Linux, this host — Bazzite/Fedora Atomic)

The actual host is Linux; the Windows block in the old README is legacy. From
`rocky-ops/`:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m pytest -q
scripts/rocky_ops.sh start
curl http://127.0.0.1:8420/api/health
```

If the system interpreter already has FastAPI/uvicorn/pytest, you can skip the
venv and use `python3 -m uvicorn rocky_ops.main:app --host 127.0.0.1 --port 8420`
with `PYTHONPATH` cleared (the launcher does this).

## Setup (Windows, legacy path)

The assignment's Windows mapping is not this host. If you need it:

```bat
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m pytest tests -q
scripts\rocky_ops.bat start
curl http://127.0.0.1:8420/api/health
```

## Integrity rules (non-negotiable, doc 06 §6 / spec §12)

1. Every envelope carries `source`, `ts`, `freshness`; `UNAVAILABLE`/`STALE`
   require a non-null `reason`.
2. Failing adapters degrade subjects to STALE/UNAVAILABLE — never crash the
   backend, never fabricate data.
3. Foreign DBs (Hermes `state.db`, `kanban.db`, cron `executions.db`) open
   strictly `mode=ro` via `db.open_ro()`.
4. The bridge writes only to `data/rocky-ops.sqlite3`.
5. Bind `127.0.0.1` only; LAN + token auth is doc 07 Phase 6.
6. Launch with a clean environment (`PYTHONPATH` cleared) — see
   `scripts/rocky_ops.bat`.

## Phase map (doc 07)

- **Phase 0 (done):** scaffold + envelope contract + schema + tests.
- **Phase 1:** mock prototype in the UI, clearly labeled MOCK DATA. (The mock
  mission/approvals remain, explicitly badged; the live telemetry feed is not
  mocked.)
- **Phase 2 (this build):** real adapters for kanban, host, nvidia-smi,
  Strata, voice probes, Hermes gateway, Frigate; `/api/snapshot`; UI consumes
  it. SSE/event bus is **not** implemented yet — the UI polls every 5 s.
- **Phase 3 (this build):** `hermes.agent` projects a real lifecycle
  (REQUESTED/PLANNING → AWAITING_APPROVAL → EXECUTING → VERIFYING →
  COMPLETED/FAILED/CANCELLED) from Hermes OTel spans and session metadata.
  A tool call is not a completed task; a verification command must be observed.
  Plan step and retry counts are explicitly `null`/unavailable when Hermes does
  not expose them. UI: `AgentActivity` panel, live pending approvals, face
  lifecycle mapping, live kanban progress in the footer.
- **Phase 4–6:** voice/services, agent audit/approval UI wiring, vision/analytics, hardening + LAN.