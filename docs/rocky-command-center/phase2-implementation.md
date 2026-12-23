# Rocky Phase 2 — real telemetry implementation record

Status: implemented and verified on 2026-12-23. No commit or push.
Repo: `/var/home/nacho/nacho-stack` (private).
Reference baseline for this work: HEAD `160115a`, clean tree before edits.
UI freeze commit from the design package: `4d47541`.

## What changed

### rocky-ops (backend)

Added real adapters and replaced the Phase 0 placeholder behavior:

- `rocky_ops/adapters/host_metrics.py` — psutil CPU%, load, RAM/swap, and
  sensor availability. Missing sensors become `UNAVAILABLE` with a reason, not
  zero degrees.
- `rocky_ops/adapters/nvidia_smi.py` — per-GPU index/name/utilization/VRAM/
  temperature/power via `nvidia-smi`. Missing power values (driver `N/A`) are
  explicit `UNAVAILABLE` states.
- `rocky_ops/adapters/strata_metrics.py` — real `/health` + `/metrics` reads:
  engine/model/context/VRAM, live queue/generated/prompt/tok_s, and the latest
  completed request (decode tok/s, TTFT, latency, prompt/output tokens, context
  utilization). Idle `tok_s: null` is reported as `idle`, never `0`.
- `rocky_ops/adapters/voice_gateway.py` — real HTTP probes for XTTS `:59720`
  and RVC `:59721`. A reachable root without a health document is
  `reachable_unverified`; a refused port is `UNAVAILABLE` with the probe
  reason. No TTS text or active-speaker claims.
- `rocky_ops/adapters/hermes_gateway.py` — read-only
  `~/.hermes/gateway_state.json`: gateway state, per-platform state/error, and
  active work. Discord's revoked-token failure is reported, not smoothed over.
- `rocky_ops/adapters/frigate.py` — Frigate `/api/status` when configured.
- `rocky_ops/main.py` — registers only real adapters; `/api/health` reports
  phase `2-real-telemetry`; `/api/snapshot` reports each source as
  `ok`/`partial`/`unavailable` with reasons. Fake integrations are not
  registered.
- `rocky_ops/adapters/{spotify,home_assistant,dev_tools_acp,messaging_gateway}.py`
  — retained as disabled placeholders. They now raise instead of returning
  fabricated values. The old messaging adapter's `Domain.gateway` crash and
  fake Discord/Telegram messages are gone.
- `scripts/rocky_ops.sh` — Linux `start|stop|status`, 127.0.0.1, clean
  `PYTHONPATH`, log/pid under `data/`.
- `tests/test_real_adapters.py`, `tests/test_snapshot_phase2.py` — measured
  fixtures, idle handling, missing power/sensors, one-voice-down degradation,
  Hermes platform failure, snapshot integration, and no-constant assertions.
- `README.md` — corrected the stale "no adapters yet / Windows-only" text and
  the phase map.

### rocky-command-ui (frontend)

- `src/live/telemetry.ts` — one 5 s polling loop for
  `/ops/api/snapshot`; validates the kanban view through `snapshot.ts` and
  applies all telemetry sources. Failures keep last values and set
  `pollFailed`; they never fabricate readings.
- `src/store.ts` — `TelemetryState`, `applyTelemetrySnapshot`,
  `markTelemetryFailure`, and mappings for Strata, nvidia-smi, host, voice,
  service pips, and GPU/CPU history. Before the first successful snapshot it
  clears mock defaults; no zero/mock value is presented as live.
- `src/components/Panels.tsx` — LLM/Hardware/Voice panels read source status
  and reasons; unavailable subjects show a hatched reason instead of mock
  numbers. Added `SourcesPanel` (source ledger with statuses/reasons). Added
  `PARTIAL` freshness.
- `src/App.tsx` — starts the real telemetry loop and no longer starts the
  mock feed; top bar shows `NO TELEMETRY` / `LIVE TELEMETRY` /
  `DEGRADED TELEMETRY` instead of a permanent MOCK badge.
- `src/types.ts` — `power: number | null`, `SourceState`,
  `TelemetryState`, and `PARTIAL` freshness.
- Build: `npm ci` + `npm run build` passes (`tsc --noEmit` + Vite).
  `dist/` is built and preview serves on `127.0.0.1:4173`.

## Verification evidence

Backend (28 passed):

```text
$ cd rocky-ops && uv run --with pytest python -m pytest -q
28 passed in 0.88s
```

Live snapshot (2026-12-23, real host):

```text
hermes.kanban    ok        (board currently 0 tasks / rollup total 0)
host             ok        CPU/RAM/sensors
nvidia-smi       ok        GPU 0 3060 Ti, GPU 1 3060
strata_metrics   ok        model qwen4-35b-a3b-compact, 65,536 ctx
voice            unavailable  XTTS/RVC refused on 59720/59721
hermes.gateway   ok        gateway running; Discord fatal/token revoked
frigate          unavailable  /api/status refused on :5000
```

UI smoke (built `dist`, preview `127.0.0.1:4173`, browser DOM):

- Top bar: `DEGRADED TELEMETRY` (5/7 sources ok), not MOCK.
- LLM Telemetry: `LIVE`; real model, 65,536 context, 10,118 prompt tokens,
  last-request 121.7 tok/s / 4.35 s TTFT. Prefill/KV shown as `—` when the
  source does not provide them.
- Hardware: `LIVE`; both GPUs with real VRAM/util/temp/power; CPU 10.2%,
  RAM 22.9/62.7 GB.
- Voice Ops: `UNAVAILABLE` with the XTTS/RVC connection-refused reason;
  TTFA/Synth/RTF/Audio/Queue/GPU shown as `—`.
- Telemetry Sources: `PARTIAL`, 5/7 ok, with the real voice/frigate reasons
  truncated for display (full text in the tooltip/backend).
- Mission kanban: `LIVE`, 0 tasks on the current board; the mock mission
  remains in a separate, explicitly badged `MOCK · PROTOTYPE` block.
- Approvals/activity/vision remain mock/stale and are badged as such; they
  are not presented as live.

### Face viewport fix

R3F was mounting its drawing buffer at the canvas default 300×150 instead of
the stage size. A mount/resize observer now forces a resize frame. Verified
on fresh loads:

- 1920×1080: canvas 1276×690, stage 1276×690.
- 1080×1920: canvas 1054×1521, stage 1056×1523.

A manual window resize in the browser harness also updates it; the harness's
viewport emulation did not re-fire R3F's observer after a post-load change,
but a real window resize does. Camera fit remains `FACE_HALF_W 1.85`,
`FACE_HALF_H 1.85` (2.1 with an Ops drawer open), with the face-data bounds
x ±2.26–2.60 / y ±1.42–1.43 documented in `SphereStage.tsx`.

Limitations / not done:

- No SSE/event bus yet; the UI polls every 5 s.
- XTTS, RVC, and Frigate are not running on this host, so those subjects are
  honestly UNAVAILABLE. The design README's 2026-12-11 claim that both voice
  servers respond is stale.
- No true agent lifecycle/tool-execution telemetry yet (Phase C); the current
  `hermes.active_work` is gateway-state only, and mock approvals/events remain.
  Phase C is implemented in `phase3-implementation.md` and verified on staging
  8421/4174; this Phase 2 record predates it and the production restart.
- Vision is still mock/stale; no screenshot/OCR source is connected.
- The face viewport was fixed and measured (canvas matches stage), but a
  full visual acceptance was not captured because `vision_analyze` is blocked
  by unavailable model credits. The browser DOM/live-state checks were done.
- Nothing committed or pushed.