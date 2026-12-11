# 06 — Backend Event Schema & API

## 1. Event envelope (single normalized shape)

```jsonc
{
  "id": "evt_01J...",            // ULID, monotonic
  "ts": "2026-12-11T15:04:54.626Z",
  "domain": "llm|hardware|voice|vision|agent|service|approval|alert|system",
  "kind": "metric|state|event|alert|approval",
  "source": "strata.metrics|nvidia-smi|voice.health|kanban|gateway|adapter",
  "freshness": "MEASURED|DERIVED|ESTIMATED|HISTORICAL|STALE|UNAVAILABLE",
  "severity": "info|ok|warn|crit|none",
  "subject": "gpu0|strata|xtts|rvc|gateway|mission|approval:<id>|...",
  "payload": { },                 // kind-specific, validated below
  "reason": null                  // required when freshness=UNAVAILABLE/STALE
}
```

### Payload shapes (per kind)

- `metric`: `{ "values": { "<name>": number }, "unit": "...", "derived_from": [...] }`
- `state`: `{ "state": "<enum>", "phase": "text?", "since": ts }`
- `event` (tool op — spec §8): `{ "tool": str, "operation": str, "args": obj,
  "result": obj|str, "duration_ms": int, "error": obj|null,
  "resources": [str], "verification": "pass|fail|pending|na", "evidence": [str] }`
- `alert`: `{ "severity": "warn|crit", "title": str, "detail": str, "ack": bool }`
- `approval`: `{ "action": "<whitelisted-id>", "params": obj, "risk": "low|high",
  "requested_by": str, "status": "pending|approved|rejected|expired", "decided_by": str|null }`

## 2. SQLite schema (`rocky-ops.sqlite3`, WAL)

```sql
CREATE TABLE events (
  id TEXT PRIMARY KEY, ts TEXT NOT NULL, domain TEXT NOT NULL, kind TEXT NOT NULL,
  source TEXT NOT NULL, freshness TEXT NOT NULL, severity TEXT NOT NULL,
  subject TEXT, payload TEXT NOT NULL, reason TEXT
);
CREATE VIRTUAL TABLE events_fts USING fts5(tool, operation, result, content=events);
CREATE INDEX idx_events_ts ON events(ts); CREATE INDEX idx_events_domain ON events(domain,ts);

CREATE TABLE approvals (
  id TEXT PRIMARY KEY, action TEXT NOT NULL, params TEXT NOT NULL, risk TEXT NOT NULL,
  requested_by TEXT, status TEXT NOT NULL DEFAULT 'pending',
  created_ts TEXT, decided_ts TEXT, decided_by TEXT, executed_ts TEXT
);

CREATE TABLE rollups (           -- HISTORICAL analytics, downsampled
  bucket_ts TEXT, domain TEXT, name TEXT, avg REAL, min REAL, max REAL, n INTEGER,
  PRIMARY KEY (bucket_ts, domain, name)
);

CREATE TABLE alerts (
  id TEXT PRIMARY KEY, ts TEXT, severity TEXT, title TEXT, detail TEXT,
  ack INTEGER DEFAULT 0, ack_ts TEXT, silenced_until TEXT
);

CREATE TABLE audit_log (         -- immutable command/approval trail
  id INTEGER PRIMARY KEY, ts TEXT, actor TEXT, action TEXT, params TEXT,
  approval_id TEXT, outcome TEXT, detail TEXT
);
```

Retention: `events` pruned >30d (configurable); `audit_log` never pruned;
`rollups` kept indefinitely (small). All foreign DBs opened `mode=ro`.

## 3. Transport

- **SSE** `GET /api/stream` — server pushes envelope batches (coalesced ~10 Hz;
  audio amplitude frames 30 Hz on separate `?stream=audio` endpoint to avoid
  flooding metrics). Last-Event-ID resumes from `events`.
- **REST** (JSON):
  - `GET /api/snapshot` — full current state (initial paint; one round-trip).
  - `GET /api/events?domain=&tool=&q=&from=&to=&limit=&cursor=` — audit search.
  - `GET /api/rollups?domain=&name=&from=&to=` — analytics.
  - `POST /api/approvals/<id>/decide` `{decision, actor}` — enforced + audited.
  - `POST /api/command/<action>` `{params}` — whitelisted only; high-risk
    requires prior approval; rejects + logs otherwise.
  - `GET /api/health` — backend self-health.
- **No WebSocket needed** (SSE is sufficient, simpler, auto-reconnect).

## 4. Whitelisted command registry (spec §12: no arbitrary shell)

| action | risk | approval | impl |
|---|---|---|---|
| `voice.restart_xtts` | high | yes | rocky_say.py --server start |
| `voice.restart_rvc` | high | yes | rocky_say.py --rvc-server start |
| `alert.ack` | low | no | update alerts.ack |
| `approval.resolve` | low | no | decide endpoint |
| `log.open` | low | no | open local log path (read-only) |

Adding an action = code change + registry review; runtime cannot inject commands.

## 5. Adapter interface (extensibility)

```python
class Adapter:
    name: str
    cadence_s: float
    async def poll(self) -> list[Envelope]: ...   # or push for event-driven
```

Adapters: `strata_metrics`, `nvidia_smi`, `voice_health`, `voice_timing`,
`gateway_state`, `kanban`, `cron`, `health_watch`, `vision` (phase-gated),
`stt` (phase-gated). Each emits envelopes; bus validates + persists + fans out.
A failing adapter degrades to STALE/UNAVAILABLE for its subjects — never crashes
the backend, never fakes data.

## 6. Integrity rules

1. Envelope validation on ingest (pydantic); invalid → dropped + logged to `system`.
2. `freshness=UNAVAILABLE` REQUIRES non-null `reason`.
3. Mission progress & readiness computed in separate functions, never mixed.
4. Every command/approval decision writes `audit_log` before executing.
5. All DB writes are to `rocky-ops.sqlite3` only; foreign sources strictly ro.