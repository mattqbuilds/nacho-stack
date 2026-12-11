# 01 — Information Architecture

## 1. System shape

```
┌─────────────────────────── main PC (all local) ───────────────────────────┐
│                                                                            │
│  Strata :8080 ──┐   Hermes gateway_state.json ──┐                         │
│  XTTS  :59720 ──┤   Hermes state.db (ro)        │      ┌──────────────┐   │
│  RVC   :59721 ──┼──►  rocky-ops backend  ───────┼─────►│ React UI     │   │
│  nvidia-smi ────┤     (FastAPI, :8420)   SSE + │      │ (browser,    │   │
│  log tails ─────┤       │              REST ◄──┼──────│ 127.0.0.1 or │   │
│  kanban.db (ro)─┘       │                      │      │  LAN+token)  │   │
│  cron/executions.db     ▼                      │      └──────────────┘   │
│  health_watch_state.json  rocky-ops.sqlite3 (WAL)                        │
│                           events / approvals / rollups                    │
└────────────────────────────────────────────────────────────────────────────┘
```

- **rocky-ops** is a new, separate process. It does not replace Hermes, does not touch
  Hermes config, and opens all foreign databases `mode=ro` (read-only URI).
- Pollers (asyncio tasks) pull sources at fixed cadences; an event bus normalizes
  everything into the envelope in doc 06; the UI subscribes over SSE.
- Commands (restart voice server, ack alert, resolve approval) go through a small
  REST API with a **whitelisted adapter registry** — never a shell string.

## 2. Data domains

| Domain | Real source | Cadence | Notes |
|---|---|---|---|
| LLM inference | Strata `/metrics` | 1 s poll | live state, TTFT, tok/s, queue, cache, history |
| Hardware | Strata `/metrics` hardware block + `nvidia-smi` | 2 s / 5 s | Strata = GPU0 detail + PCIe; nvidia-smi = per-GPU, throttle reasons, both cards |
| Voice | `:59720`/`:59721` `/health` + rocky-tts wrapper timing + log tails | 2 s | engines, voice id, synthesis metrics (TTFA, RTF, duration) from wrapper-measured events |
| Agent / missions | `gateway_state.json`, `kanban.db`, `state.db` | 2 s | active work, tasks, progress, receipts |
| Scheduling | `cron/jobs.json`, `cron/executions.db` | 5 s | jobs, last runs, incidents |
| Audit | own `events` table + Hermes `messages` (tool ops, ro) | event-driven | searchable, persistent |
| Approvals | own `approvals` table | event-driven | UI-initiated, gated, audited |
| Health watch | `health_watch_state.json` | 5 s | overflow/commit alerts |

## 3. Freshness model (spec §12 enforcement)

Every metric carries a freshness class end-to-end (source → backend → UI badge):

- `MEASURED` — read directly from a live source within its staleness window.
- `DERIVED` — computed from measured values (formula shown in tooltip).
- `ESTIMATED` — extrapolated (e.g., free VRAM trend); always dashed border.
- `HISTORICAL` — from rollup tables / Strata `history[]`; shown in trend charts.
- `STALE` — source stopped updating > 3× its cadence; panel dims + amber tag.
- `UNAVAILABLE` — no verified source on this machine; renders "—" with reason tooltip.

Rule: **a state with no source never renders as active.** No decorative fakes.

## 4. Security boundaries

| Boundary | Rule |
|---|---|
| Network | Default bind `127.0.0.1:8420`. `--lan` flag binds `0.0.0.0`, requires a bearer token (generated, stored locally, shown once), and forces read-only role unless a second explicit `--allow-commands` is passed. |
| Execution | No shell endpoint. Fixed adapter registry (restart-voice, ack-alert, resolve-approval, open-log). Each adapter = one hardcoded, parameterized action. |
| Approvals | Destructive/sensitive adapters require an approval record resolved in the UI before execution; attempts without approval are rejected + logged. |
| Data | All foreign sources opened read-only. Own DB is the only writable store. No outbound network calls at runtime (dev-only npm/pip installs). |
| Fonts/assets | Bundled locally at build time. CSP: `default-src 'self'`. |

## 5. Identity & naming

- Product name: **ROCKY COMMAND** (display) / `rocky-ops` (backend).
- Rocky = the agent persona; the sphere is its visual representation, state-driven only.
- Port `8420` chosen to avoid 8080 (Strata), 59720/59721 (voice), 18436 (Qwen3.5-9B).