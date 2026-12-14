# Rocky Command Center — IA & Interaction Decisions (Phase B)

Date: 2026-12-14 · Companion to `AUDIT-2026-12-14.md`. Decisions, not decoration.

## D1 — Face-first hierarchy (kept, strengthened)

The particle face stays the visual centerpiece: dominant stage, black background, rails/drawers
secondary. No layout change that shrinks the face. Expressive states are the face's *job* —
identity is conveyed by state, not by added ornament.

## D2 — Real agent-state machine (replaces the timer script)

`agentState` becomes **derived from real app signals**, single source of truth in the store:

| State | Trigger (real) |
|---|---|
| `idle` | no activity |
| `listening` | mic/STT active (when wired) |
| `thinking` | chat request in flight (stream open) |
| `tool` | agent/tool execution visible (kanban task running / rocky-ops event) |
| `speaking` | TTS audio playing (already real via `ttsSpeaking`) |
| `waiting` | **new**: pending approvals exist and nothing higher-priority is active |
| `error` | failed request / degraded required service |
| `warning` | non-critical degradation |

Precedence (implemented in `selectAgentState`, store.ts): dev override > `speaking` (real TTS) >
`thinking` (chat stream open) > `error` (failed chat request) > `waiting` (pending approvals with
`source: "live"` only) > base state. The mock `AGENT_SCRIPT` loop remains as the *base* state
driver — it is badged MOCK DATA in the TopBar (D3) and the E2E interaction gate observes it; real
signals always override it, and seeded demo approvals carry `source: "mock"` so they can never
fake the `waiting` state. Dev-only hook `window.__ROCKY_SET_STATE__(state|null)` allows
deterministic exercise of any state for gates/screenshots (same pattern as `__ROCKY_SET_PROFILE__`).
When the rocky-ops snapshot (D4) lands, `tool`/`warning` derive from real events and the demo
cycle can be demoted to an explicit DEMO flag.

## D3 — Data honesty policy

Every panel states its source using the existing freshness vocabulary. Rules:
1. Real source available → use it, tag MEASURED/DERIVED.
2. No real source → show UNAVAILABLE (with reason), not invented numbers. Mock jitter stays
   only where explicitly badged MOCK and never impersonates telemetry.
3. rocky-ops is the single backend contract (envelope schema already enforces this).

## D4 — Backend increment (rocky-ops Phase 2, minimal)

Two read-only adapters, one endpoint:
- `services` adapter: probe Strata `:8080/health`, XTTS `:59720/health` → service envelopes.
- `hermes` adapter: read `kanban.db` ro → recent tasks (mission + activity feed), blocked tasks
  (alerts/approvals-adjacent visibility).
- `GET /api/snapshot`: latest envelopes per subject, freshness-tagged; UI polls (5 s) via Vite
  `/ops` proxy. SSE bus deferred (not needed for poll-based visibility).

## D5 — Operations workspace

Approvals become real-record backed (rocky-ops `approvals` table exists): decisions write to DB +
audit_log, UI reflects persisted state. Until then, approvals stay clearly MOCK-badged (no fake
approve/reject semantics pretending to be real).

## D6 — Implementation order (matches user priority)

1. **Face/identity**: real state machine (D2) + `waiting` state expression.
2. **Agent visibility**: kanban-backed mission/activity + services probe (D4).
3. **Interaction**: chat streaming states, empty-state, voice surfacing.
4. **Operations trust**: approvals persistence, audit trail from real events.
5. **Visual polish**: portrait/landscape pass, typography/cohesion cleanup.

Each increment lands with the existing verification gates (build, E2E, render-profile, perf,
typography) before the next begins. No increment regresses `faceData.ts`, the particle engine,
or existing tests.

## D7 — Non-goals for this program phase

- No cloud anything; LAN/local only. No new heavy deps in the UI.
- No regeneration of `faceData.ts`; face engine morph tables extended additively only.
- No commit/push without explicit approval; uncommitted WIP preserved.