# rocky-ops — Rocky Ops Center telemetry bridge (backend)

Phase 0 scaffold per `docs/rocky-command-center/07-integration-plan.md` and
`08-telemetry-bridge-design.md`. **No telemetry adapters yet** — every subject
is UNAVAILABLE until Phase 2+. The backend is the source of truth; the React
UI (`rocky-command-ui/`, frozen at `4d47541`) is the control/visualization layer.

## Layout

| Path | Purpose |
|---|---|
| `rocky_ops/envelope.py` | pydantic envelope models (doc 06 §1); UNAVAILABLE/STALE require a reason |
| `rocky_ops/db.py` | own WAL SQLite schema (doc 06 §2) + strictly read-only foreign DB helper |
| `rocky_ops/adapters/base.py` | adapter interface (doc 06 §5); implementations land Phase 2+ |
| `rocky_ops/main.py` | FastAPI app; `/api/health` self-health; pidfile lifecycle |
| `contracts/envelope.schema.json` | generated JSON schema — single source for TS codegen (doc 07 Phase 0) |
| `scripts/rocky_ops.bat` | `start\|stop\|status` — 127.0.0.1:8420, clean env, pythonw |
| `tests/test_phase0.py` | pytest: envelope integrity, schema, ro-safety, health endpoint |

## Setup (Windows, from repo root `C:\AI\nacho-stack\rocky-ops`)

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

- **Phase 0 (this):** scaffold + envelope contract + schema + tests. ✅
- **Phase 1:** mock prototype in the UI, clearly labeled MOCK DATA.
- **Phase 2:** real LLM + hardware adapters (strata_metrics, strata_health,
  nvidia_smi) + event bus + SSE.
- **Phase 3–6:** voice/services, agent ops/audit/approvals, vision/analytics,
  hardening + LAN.