# Phase 3 — Hermes agent lifecycle (real evidence)

Date: 2026-12-23. Scope: expose a consistent agent lifecycle from Hermes'
real execution record. Rocky Ops remains read-only; it does not execute
commands, decide task outcomes, or replace Hermes' approval authority.

## Data sources (read-only)

- `~/.hermes/hermes_otel_live.db` — OTel spans (`tool.*`, `approval.*`,
  `api.*`/`llm.*`, statuses, durations, return codes, tool-call IDs,
  conversation/session IDs, approval pattern keys/decisions). Opened with
  `mode=ro` via `rocky_ops.db.open_ro()`.
- `~/.hermes/state.db` — session display metadata (`title`, `model`, timestamps,
  message/tool counts). Opened strictly read-only.
- No command text, tool output, or approval command is copied into the UI
  payload. Terminal previews are metadata (`command_preview`, truncated at
  240 chars) and approval rows carry `pattern_key`, decision, decider, duration,
  tool-call/conversation IDs. Full command text remains only in the OTel store.

## Lifecycle projection

The strongest OTel trace is selected by latest end/start. The adapter rules:

1. Any open approval span → `AWAITING_APPROVAL`.
2. Any open tool span → `EXECUTING`.
3. Latest approval after the latest closed tool and granted within the
   execution-grace window, with no execution span yet → `EXECUTING` with basis
   `approval granted; execution span not yet observed within grace`.
4. Latest closed tool errored → `FAILED`.
5. Latest closed tool is a verification command (`pytest`, `npm run build`,
   `tsc --noEmit`, `git diff --check`, etc.) with returncode 0 →
   `COMPLETED`.
6. Latest closed tool OK but no verification command → `VERIFYING`.
7. Model call only, no tool/approval → `PLANNING`.
8. No activity → `IDLE` / `STALE` based on the age window.

**A tool call is not a completed task.** `VERIFYING` is the honest state when
the last observation is a tool result and no verification command is in the
same trace. The UI never renders a tool-only result as `COMPLETED`.

`plan_step` is always `null` with `status: "unavailable"` and a reason:
Hermes OTel exposes `hermes.turn.number`, not a plan step. `retry_count` is
`null` with a reason: OTel does not expose retry attempt metadata. These are
not replaced by zero.

`errors.count` is the number of `ERROR` spans in the selected trace;
`errors.latest` is the latest error span with name/status/returncode/message
when captured. A tool that is blocked or non-zero is not treated as a pass.

## UI changes

- New `AgentActivity` panel (`src/components/Panels.tsx`): state/lifecycle,
  basis, task/session/model/turn, plan step (`— not exposed`), tool executing,
  last tool, verification, approvals (pending/decisions/latest/recent), errors,
  and retries (`— not exposed`).
- New store slice `agent` (`src/store.ts`, `src/types.ts`) populated from the
  `hermes.agent` envelope view. Before the first successful snapshot it is
  null; failures keep last-good values and mark the source stale, never a mock
  value.
- `selectAgentState` maps live lifecycle to face states: waiting/tool/thinking/
  error/warning/idle. The face consumes state; it still does not decide Rocky
  actions.
- `StatusRibbon` and `BottomBar` now show **live** pending approvals and live
  kanban progress instead of the mock mission totals. The prototype mission
  and approval lists remain, explicitly badged `MOCK`.
- `SourcesPanel` picks up `hermes.agent` automatically; the top bar remains
  `DEGRADED` while voice/Frigate are unavailable.

## Verification

- `cd rocky-ops && uv run --with pytest python -m pytest -q` → **37 passed**
  (9 new `test_hermes_agent.py` cases: tool-only not completed, completed only
  on verification, open tool, open approval, error/retry-not-zero, granted
  approval pending execution, missing session store, missing OTel, empty store).
- `npm run build` → exit 0 (Vite chunk warning unchanged).
- New backend on `127.0.0.1:8421` (verification instance; production `8420`
  still runs the previous build):
  `/api/health` → `rocky-ops 0.4.0-phase3-agent-lifecycle`, phase
  `3-agent-lifecycle`, 8 adapters, ok.
- `/api/snapshot` on 8421 → 8 sources; `hermes.agent: ok`; observed live
  transitions including `VERIFYING` (last tool OK, verification PASS) and
  `EXECUTING` (approval granted, execution span not yet observed). Task
  `Evolve Rocky into local autonomous AI assistant`, turn 5,
  `qwen4-35b-a3b-compact`. Plan step unavailable; retry count null; approvals
  carried decisions only; errors observed with the latest return code.
- UI preview on `127.0.0.1:4174` (new backend) at 1920×1080: `AGENT ACTIVITY`
  LIVE, `VERIFYING — tool result without an observed verification command`,
  real task/model/turn, `Plan step — (not exposed)`, last tool,
  `Verification PASS`, `0 pending · 16 decisions`, `Errors 9`, `Retries — · not
  exposed`, and `hermes.agent ok` in the source ledger.
- Face canvas remains correct: 1276×690 landscape (== stage), 1054×1521
  portrait (2 px under the 1056×1523 bezel, unchanged from the earlier fix).
- The portrait layout does not surface the left rail/panel text; the canvas is
  still correct. The landscape layout shows the full panel.

## Limits / not done

- Production `8420` / preview `4173` still serve the Phase 2 build. The new
  backend is verified on `8421` and the new UI on `4174`. Restarting the
  production service was blocked by the harness consent gate; it needs an
  explicit restart approval before `8420/4173` show Phase C.
- This is a projection, not a new executor. Hermes still owns task execution and
  approval decisions; Rocky Ops does not grant or deny approvals.
- The UI cannot grant/reject approvals (no action endpoint exists); it shows
  pending approvals and refuses to show `COMPLETED` without verification.
  Actual enforcement remains in Hermes.
- Plan step and retry counts remain unavailable — Hermes does not expose them.
  No value is invented.
- No SSE/event bus yet; the UI still polls every 5 s.
- Visual face acceptance is still not captured (`vision_analyze` model credits
  unavailable); DOM geometry and live text were checked.
- No commit or push.