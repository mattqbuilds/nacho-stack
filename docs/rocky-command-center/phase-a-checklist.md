# Rocky Phase A — Repeatable Capability Audit

Status: active. Read-only procedure.
Last refreshed: 2026-12-23.
Repo: `/var/home/nacho/nacho-stack` (private).
Reference HEAD at baseline: `160115a` (clean tree).

This checklist answers one question: **what actually works, what is configured but unverified, and what is mocked or broken — before installing anything or changing the system.**

Use it before Phase B implementation, before any UI rebuild, and after Strata, rocky-ops, the UI build, GPU allocation, model config, or service topology changes. Do not use it as a sign-off for a visual pass.

---

## 0. Non-negotiable rules

1. **Configured is not working.** A tool, adapter, route, or model entry only passes with an observation.
2. **No mock values as live.** `source: "mock"` and `MOCK` banners stay visible. A panel showing a mock feed is MOCK, not LIVE.
3. **No zero for missing information.** Missing sensor, null throughput, absent model, or failed query is `UNAVAILABLE`/`MISSING` with a reason — never `0`, `idle`, or "OK".
4. **A process existing is not health.** Use the service's own health endpoint or a real probe where one exists. Record `process running` separately from `health ok`.
5. **Every row needs evidence.** Command, key output, timestamp, and scope. No evidence means `UNKNOWN`, not `PASS`.
6. **Do not change what needs approval.** No installs, `npm install`, service restarts, GPU/model changes, commits, or pushes during Phase A. If a probe requires one, stop and record `NOT RUN (approval required)`.
7. **Transient probes are allowed if named and cleaned up.** A server used for a `/api/snapshot` probe must be stopped and its absence verified before the audit closes.

### Status vocabulary

Capability status:

- `IMPLEMENTED` — a real path produced the expected result in this session.
- `PARTIALLY IMPLEMENTED` — works in a subset, or source exists but build/verification is missing.
- `BROKEN` — a real path exists and failed, or fails deterministically.
- `MISSING` — no artifact, model, service, or implementation exists.
- `UNKNOWN` — not probed, blocked, or evidence is insufficient.

Data status (separate axis, per the assignment):

- `LIVE` — current value from the real source, with timestamp/freshness.
- `STALE` — real source, but older than the declared freshness threshold.
- `UNAVAILABLE` — source failed or is absent, with a reason.
- `MOCK` — simulated data, clearly labeled.

Never collapse these two axes. A capability can be `IMPLEMENTED` while one data subject is `UNAVAILABLE`.

### Evidence tiers

1. Live command/HTTP output in this session.
2. A build/test artifact produced in this session (e.g. `dist`, pytest result, WAV with measured duration).
3. Source inspection (constants, wiring, adapter code).
4. Documentation, README, or a prior report.

Tiers 1–2 can pass a row. Tiers 3–4 alone cannot; they justify `PARTIALLY IMPLEMENTED` or `UNKNOWN`, and docs alone never yield `IMPLEMENTED`.

---

## 1. Snapshot header

Record these at the start and end of every audit; they explain any drift.

```bash
cd /var/home/nacho/nacho-stack
date -u +"%Y-%m-%dT%H:%M:%SZ"
pwd
uname -srm
grep PRETTY_NAME /etc/os-release
git status --short
git log -1 --format='%h %ad %s' --date=iso
git rev-parse --abbrev-ref HEAD
```

Record:

- Host/platform (expect Bazzite/Fedora Atomic Linux; the assignment's Windows paths are legacy mapping to bash/terminal, Hermes desktop, Chromium, and `computer_use`).
- Repo HEAD, branch, dirty/clean.
- Any uncommitted work. Dirty trees do not invalidate the audit, but note which rows depend on uncommitted files.
- `free -g`, `lscpu | grep 'Model name'`, `nvidia-smi --query-gpu=index,name,memory.used,memory.total,utilization.gpu,temperature.gpu,power.draw --format=csv,noheader,nounits`.
- Whether `docker`/`podman` is in scope and `docker ps` / `podman ps` output (empty is a fact, not proof no container exists elsewhere).

Treat `nvidia-smi` as a point-in-time sample. Record used/total per GPU; the two GPUs are separate memory pools. A high used figure on one GPU constrains where voice/vision/STT work can run, but does not by itself prove an allocation is wrong.

---

## 2. Hermes

```bash
hermes --version 2>&1 || true
hermes status
hermes tools list
hermes cron list
hermes approvals
```

Record:

- Gateway state (`running`/`stopped`), model/provider, gateway code version/SHA if shown.
- Enabled tools. `hermes tools list` is the capability inventory; it does **not** prove each tool works. Note which tools were actually invoked during this audit (terminal, file, memory, etc.).
- Cron jobs count and next runs. Zero is a fact, not a failure.
- Pending approvals. Zero is a fact; approvals are not telemetry.
- Channel/backend state from `hermes status` or `gateway_state.json`: e.g. housemate connected vs. Discord `fatal`/revoked token. A fatal messaging channel is a gap in that channel, not proof the gateway is down.

Read-only DB counts (paths may change; inspect schema first):

```bash
sqlite3 ~/.hermes/state.db ".tables"
sqlite3 ~/.hermes/state.db "SELECT COUNT(*) FROM sessions; SELECT COUNT(*) FROM messages; SELECT COUNT(*) FROM tool_attempts; SELECT COUNT(*) FROM worker_receipts;"
sqlite3 ~/.hermes/kanban.db ".tables"
for t in $(sqlite3 ~/.hermes/kanban.db "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';"); do
  printf '%s ' "$t"; sqlite3 ~/.hermes/kanban.db "SELECT COUNT(*) FROM \"$t\";"
done
sqlite3 ~/.hermes/hermes_otel_live.db ".tables"
```

Use read-only queries. Counts change between polls; record the timestamp. Do not compare counts across days without the timestamps. `worker_receipts: 0` can mean no worker executions, not that Hermes is broken; `kanban` all-zero means the board is empty, which is valid data.

If `hermes` rejects a subcommand or flag, record the CLI version and the error. Do not infer that a capability is absent because the CLI surface differs from documentation.

**Pass criteria:** gateway healthy, model/provider reachable through the normal path, tool list captured, cron/approvals captured, DB counts timestamped. A tool being enabled is `PARTIALLY IMPLEMENTED` until a real invocation succeeds.

---

## 3. Inference backend (Strata)

```bash
curl -fsS http://127.0.0.1:8080/health
curl -fsS http://127.0.0.1:8080/v1/models
curl -fsS http://127.0.0.1:8080/metrics
```

Record:

- `/health`: status, model, max context, modalities/images, loaded flag, service name.
- `/v1/models`: served model id, `max_model_len`, modalities.
- `/metrics`: engine state, `live.state`, `queued`, `tok_s`, totals, hardware, history length.
- Engine version: from the running process/log/path, not from README alone. If README and runtime disagree, record both and mark the version discrepancy as an open question.
- Whether the model is actually loaded/served, not just configured.

`live.tok_s: null` at idle is expected — throughput is undefined when there is no generation. Do not record it as `0 tok/s` or as a failure. `queued: 0` at idle is normal. A missing key or an error body is `UNKNOWN`/`UNAVAILABLE` with the response, not zero.

Optional generation probe (only if explicitly acceptable in the current state): a one-line prompt with `max_tokens` small and non-streaming, then record HTTP status, latency, output length, and the resulting `/metrics` delta. This is a probe, not a throughput benchmark; do not use one sample to claim sustained tok/s. If the assignment or current state forbids inference, record `NOT RUN`.

**Pass criteria:** `/health` ok, model id/context match the intended config, `/metrics` exposes the expected keys, and any generation probe returns coherent output. If `/metrics` is stale or from another process, mark `PARTIALLY IMPLEMENTED`.

---

## 4. Hardware and host

```bash
nvidia-smi --query-gpu=index,name,memory.used,memory.total,utilization.gpu,temperature.gpu,power.draw --format=csv,noheader,nounits
free -g
lscpu | grep -E 'Model name|CPU\(s\)'
uptime
docker ps 2>/dev/null || podman ps 2>/dev/null || true
systemctl --user list-units --type=service --all | grep -Ei 'strata|hermes|rocky|xtts|frigate' || true
```

Record:

- Both GPUs, index, name, used/total MiB, utilization, temperature, power. Note separate pools and which one carries inference.
- CPU model/thread count, RAM used/total/available, load average.
- Container runtime state if containers are part of the design.
- systemd units: enabled vs active. `enabled` is boot intent, `active` is current state; neither is a health verdict.
- Listening ports: `ss -ltnp` and `ss -ltn`; if process details are empty, try a direct `curl` to the port. An empty `ss -tlnp` is weak evidence of "nothing listening" — cross-check before recording `UNAVAILABLE`.
- Any service health endpoint (Strata `/health`, rocky-ops `/api/health`, Hermes gateway status) as the health source.

**Pass criteria:** hardware inventory captured with timestamps; every claimed service has a health/probe result; any service with no health endpoint is `PARTIALLY IMPLEMENTED`/`UNKNOWN`, not `IMPLEMENTED` because a process exists.

---

## 5. Voice and speech substrate

### Piper

Check binary, model, and dependencies:

```bash
command -v piper || true
ls -la ~/.local/share/piper 2>/dev/null || true
```

Optional smoke test (local, lightweight; write to a temporary path and delete it):

```bash
# Use the repo's Piper invocation/model; record the exact command.
# Produce a short known phrase, then inspect the WAV:
# duration, sample rate, channels, byte size; compute RTF = infer_seconds / audio_seconds.
```

Pass = a valid audio file with a plausible duration and measured RTF, not merely exit code 0. Record binary/model versions and the exact command. If Piper is absent or the model is missing, the voice substrate is `MISSING` for that path.

### XTTS / RVC

Look for actual assets and a server, not just references:

```bash
ls -la rocky-ops/scripts/assets 2>/dev/null || true
find /var/home/nacho -maxdepth 6 \( -iname '*xtts*' -o -iname '*rvc*' -o -iname '*yourtts*' \) 2>/dev/null | head -50
curl -fsS --max-time 2 http://127.0.0.1:59720/ 2>/dev/null || true
```

Absent models/assets/server → `MISSING`. Present but failing to load/serve → `BROKEN`. References in scripts or docs are not assets. Windows-only defaults (`C:\Users\sidur\...`) are legacy and should be mapped to the real paths; do not treat a missing Windows path as a Linux finding.

### STT

A faster-whisper cache containing only config/tokenizer files is not a working model. Verify encoder/decoder weights exist, then run a transcription on a known clip if one is available. No weights and no clip → `MISSING`, not `BROKEN` unless a real model fails to load.

Record the UI voice status separately from the substrate. A UI that says "XTTS v2 + RVC" while the substrate is absent is a labeling defect; the substrate may still be `MISSING`.

---

## 6. rocky-ops backend

Read the adapters before running anything. Identify which ones poll a real external source and which return constants.

```bash
cd /var/home/nacho/nacho-stack/rocky-ops
grep -RInE "10\.0|200\.0|Mock Track|Sample transcription|User 1|15\.5|42|Domain\.gateway|MEASURED|MOCK" rocky_ops | head -100
```

Start a transient instance only if nothing is already listening on the target port. Use the repo's Python environment that imports FastAPI/uvicorn; do not install dependencies. Bind loopback, use a throwaway port if 8420 is occupied, and stop it immediately after the probe.

```bash
# Example: run from rocky-ops with the repo venv/interpreter that imports fastapi/uvicorn.
python -m uvicorn rocky_ops.main:app --host 127.0.0.1 --port 8421 &
PID=$!
sleep 2
curl -fsS http://127.0.0.1:8421/api/health
curl -fsS http://127.0.0.1:8421/api/snapshot > /tmp/rocky-snapshot.json
kill "$PID" 2>/dev/null || true
wait "$PID" 2>/dev/null || true
```

(The tool environment may reject `&`; run the server as a short-lived subprocess and terminate it. Do not leave a listener behind.)

Record:

- `/api/health`: service, version, phase, data dir, note. Compare the note to the actual adapter behavior; a "Phase 1" note that claims all subjects unavailable while some adapters emit constants is a documentation/implementation mismatch.
- `/api/snapshot`: timestamp, every source, `status`, `reason`, envelope count, and `view` fields. A source with values must have a real poll path; hardcoded values are `BROKEN`/`MOCK` regardless of a `MEASURED` label.
- Any `UNAVAILABLE` must include a non-empty reason. Any `STALE` must include the last known timestamp/reason if present.
- The known messaging-gateway failure (`AttributeError: type object 'Domain' has no attribute 'gateway'`) is a concrete defect, not an UNKNOWN, if reproduced.
- After stopping, verify the port is closed (`ss -ltn` or a failed `curl`). Do not count the probe as a running service.

Tests:

```bash
python -m pytest tests -q
```

If pytest is not installed, record `UNVERIFIED — suite not runnable`, not `PASS`. Do not install pytest during Phase A without approval. If it runs, record the pass/fail counts and any skipped tests; skips are not passes.

**Pass criteria:** backend starts; `/api/health` responds; `/api/snapshot` returns a timestamped envelope set; each source is either real with a reproducible path or `UNAVAILABLE` with a reason; no hardcoded value is presented as measured; tests pass or their non-runnability is recorded. A backend that returns 200 with fabricated values is `BROKEN` for telemetry purposes.

---

## 7. UI, build, face geometry, and render

### Build/runtime state

```bash
cd /var/home/nacho/nacho-stack/rocky-command-ui
node --version
npm --version
test -d node_modules && echo node_modules=present || echo node_modules=absent
test -d dist && echo dist=present || echo dist=absent
git status --short
git log -1 --format='%h %ad %s' --date=iso
```

If `node_modules`/`dist` are absent, the honest status is: source exists, UI is **not built or running**; render/perf/e2e gates are `NOT RUN`/`UNVERIFIED`. Do not install dependencies during Phase A. Do not treat an old screenshot as a current build; compare its model/context/ports with live state.

If a `dist` exists and a current build is authorized, run the repo's verification scripts and record:

- build command and exit code;
- render/profile checks, frame counts, FPS samples, console errors;
- screenshot paths and what they show (including whether the face is fully visible, or cropped at crown/forehead);
- any `MOCK` banner still present.

Do not run `npm run build`/`npm install` unless the current authorization explicitly permits it. Build outputs are artifacts; a build failure is a finding, not a reason to install tooling.

### Face geometry and camera

Do not regenerate particle data. Read and measure:

```bash
grep -nE 'FACE_COUNT|FACE_HALF_W|FACE_HALF_H|zDist|opsPanelOpen' src/components/SphereStage.tsx src/faceData.ts
```

Record `FACE_COUNT`, measured bounds from `faceData.ts`, and the camera constants. Compare with any report's claims; a report is not evidence. Check git ancestry for the camera fix:

```bash
git merge-base --is-ancestor <fix-commit> HEAD && echo ancestor=yes || echo ancestor=no
```

Record the commits and whether the current build (if any) contains them. A source-level fix is `PARTIALLY IMPLEMENTED` until a current render verifies it. A screenshot from before the fix must be labeled as such.

### Mock wiring

```bash
grep -RInE "startMockFeed|MOCK DATA|MOCK · PROTO|source: \"mock\"|startSnapshotPolling" src
```

Record whether the UI mounts both mock and live polling on the same screen. A mock feed and a live poll can coexist; the panel's displayed source determines its status. If the mock feed is still active, telemetry panels are `MOCK` even when the backend is real, unless the UI switches to the live path for that subject.

**Pass criteria:** build/runtime state is factual; face geometry is measured, not regenerated; camera claims are tied to a commit and, if possible, a current render; mock data is labeled; render/perf numbers come from a current run, not a prior report.

---

## 8. Integration and end-to-end tracing

Trace one panel end to end:

```
UI component -> fetch/SSE -> rocky-ops adapter -> external source (or mock)
```

Record each hop:

- UI: proxy target, endpoint, timeout/stale thresholds, display badge.
- Backend: route, adapter status, reason, envelope count.
- External source: command/endpoint, response, timestamp.
- Final UI: value, source label, freshness, and whether it matches the backend.

Check `vite.config.ts` proxy table against the actual service ports. If `/ops` points to 8420 but rocky-ops is not listening, the UI must show `UNAVAILABLE`/`STALE`, not a fallback mock. If it points to a transient 8421 probe, that is not a production wiring path.

A panel can show a plausible number from a hardcoded adapter while the UI badge says live. That is a defect in the adapter, not a UI rendering bug. Verify the value's origin before judging the display.

**Pass criteria:** at least one end-to-end path is traced with real values and timestamps; every other panel is classified by its actual source; no panel is called live on the basis of a proxy or a process.

---

## 9. Report format

Use one table per area. Columns:

| Capability | Status | Evidence (command/output) | Timestamp | Scope | Confidence | Next probe |

Rules:

- `IMPLEMENTED` requires live or build/test evidence.
- `PARTIALLY IMPLEMENTED` names what works and what does not.
- `BROKEN` includes the failure and whether it is deterministic.
- `MISSING` names the absent artifact/service/model.
- `UNKNOWN` states what was not probed and why.
- Every `MOCK` row names the mock source and where it is labeled.
- Every `UNAVAILABLE` row names the reason and whether it is absent vs. failed.
- No row may pass on documentation alone.
- Include a short "what would change this verdict" line for uncertain rows.

Then include:

1. **Blockers by severity** — telemetry fabrication, messaging failure, unbuilt UI, missing voice substrate, unverified face fix. Order by operational risk, not by file order.
2. **Not verified** — explicit list of gates that were skipped and why (no pytest, no dist, no approval to build/install, no XTTS assets, etc.).
3. **What would change the verdict** — one concrete probe per uncertain row.
4. **Baseline diff** — if re-running, compare only rows whose inputs changed, and record the HEAD/versions/time.

Keep the report short; put raw output in an appendix. A report that repeats every command is not useful.

---

## 10. Repeatability and change control

Re-run the full audit when any of these change:

- Strata process, model, context length, GPU assignment, or engine version.
- rocky-ops adapters, envelope schema, or ports.
- UI dependencies/build output, mock feed, or panel wiring.
- Face data or camera commits (do not regenerate `faceData.ts`).
- GPU/model/service topology, firewall/LAN exposure, or port bindings.
- Hermes gateway/tools/cron/approvals state that affects the claim.

For cosmetic or docs-only changes, re-run the affected rows rather than the whole audit. Record deviations from this checklist; a deviation is not automatically a failure, but it must be visible.

Do not commit or push during the audit. If a change is made afterward, record the new HEAD and re-run the affected checks. Commits require explicit approval; this procedure stays read-only.

---

## Appendix A — Baseline snapshot, 2026-12-22

Historical evidence, not a pass/fail oracle. Re-run to refresh.

**Verified as implemented/tested**

- Hermes gateway running (pid 1823), code 1.0.8; model `qwen4-35b-a3b-compact`; housemate connected; Discord `fatal` (revoked token); 89 sessions / 6,177 messages / ~1,256 tool attempts / 0 worker receipts / 1,316 OTel events; 0 cron jobs; 0 kanban tasks.
- Strata on `127.0.0.1:8080` (engine path `.../strata/terminal/0.1.89`; README says 0.2.37 — discrepancy open): `/health` ok, `qwen4-35b-a3b-compact`, 65,536 ctx, images enabled; `/v1/models` max_model_len 65,536; `/metrics` keys include engine/live/requests/totals/hardware/history; idle `live.state=idle`, `queued=0`, `tok_s=null`.
- Piper 1.2.0 present; smoke test produced a 105,632-byte WAV, 2.194 s audio, 0.079 s inference, RTF 0.036.
- `nvidia-smi` reports both GPUs; at sample: 3060 Ti ~3.2–3.9 GB/8192 MiB, 3060 ~11,118 MiB/12,288 MiB (GPU1 near full). Separate pools.
- Face data: 30,000 points; bounds x [−2.263, 2.602], y [−1.419, 1.425], z [−0.25, 0.25]. Camera fix commits `8bda5d0` and `c11bbd6` are ancestors of `160115a`; tree clean.
- UI source has the two-axis camera fit and mock/live wiring; no `node_modules`, no `dist`; only old screenshot `phase1-screenshot.png` (older mock build).

**Partial / broken / missing**

- Rocky UI: source-only, not built/run; telemetry mock prototype; only kanban polled and empty. `MOCK DATA — Phase 1 prototype` banner.
- rocky-ops: runs on 8421, `/api/snapshot` 200 with 8 sources, but only kanban and nvidia-smi are real. Strata adapter emits hardcoded 10.0 tok/s / 200 ms and ignores `/metrics`; voice adapter emits fake Google-Meet text; Spotify/Home Assistant/DevTools emit hardcoded values labeled `MEASURED`; messaging-gateway fails with `AttributeError: type object 'Domain' has no attribute 'gateway'`.
- XTTS/RVC: no models/assets/server found; `scripts/assets` empty; Windows-only scripts with legacy `C:\Users\sidur` paths.
- STT: faster-whisper base cache has no encoder/decoder weights; non-operational.
- pytest: not installed; `tests/test_phase0.py` and `tests/test_kanban_adapter.py` unrun → suite not verifiable.
- UI render/perf/e2e gates: not run (no `node_modules`/`dist`).
- `rocky-ops/README.md` and `07-integration-plan.md` are design/scaffold documents that do not match the current adapter reality; treat as drift, not evidence.
- `docs/report-face-framing-neon-noir-2026-12-15.md` is stale: cites `FACE_HALF_W = 2.25` (live 1.85 / 2.1 with panel) and lists committed files as uncommitted.

---

## Appendix B — Minimal copy-paste snapshot

Run from the repo root. This is read-only except for the optional transient rocky-ops probe in section 6.

```bash
cd /var/home/nacho/nacho-stack
date -u +"%Y-%m-%dT%H:%M:%SZ"
git status --short
git log -1 --format='%h %ad %s' --date=iso
free -g
nvidia-smi --query-gpu=index,name,memory.used,memory.total,utilization.gpu,temperature.gpu,power.draw --format=csv,noheader,nounits
curl -fsS http://127.0.0.1:8080/health
curl -fsS http://127.0.0.1:8080/v1/models
curl -fsS http://127.0.0.1:8080/metrics | head -c 4000
hermes status
hermes tools list
hermes cron list
hermes approvals
```

Then, for rocky-ops, use section 6 with a short-lived process and a throwaway port, and verify the port is closed afterward.

---

## Appendix C — False positives to rule out

- **`ss -tlnp` empty.** Could be permission/namespace or no listener. Cross-check with `ss -ltn` and a direct `curl`/connection attempt before recording `UNAVAILABLE`.
- **`tok_s: null` at idle.** Correct; no generation means undefined throughput. Not `0 tok/s`.
- **Kanban all zeros.** Real empty board, not a broken adapter. Check the rollup and the UI's zero rendering.
- **Process running but health failing.** The process is not evidence of health; record the health failure and the process state separately.
- **pytest missing.** Suite unverified, not passing. Do not install during Phase A.
- **Hardcoded adapter value labeled `MEASURED`.** Label does not make it real; trace the poll path.
- **Old screenshot as current build.** Compare model string, context size, ports, and commit; an old mock build is not the current UI.
- **README/docs claim.** Design docs describe intent; code and runtime describe truth.
- **Git clean but no `dist`.** Source can be clean while the runnable artifact is absent; build state is separate from repo cleanliness.
- **Report claims a fix in source.** Source and committed history are evidence; a current render is verification. Keep them separate.

---

## Addendum — 2026-12-23 (after the Phase 2 build)

This checklist's UI posture was "source-only and unbuilt". That changed:
`rocky-ops` gained real adapters for kanban, host, nvidia-smi, Strata, voice
probes, Hermes gateway, and Frigate; the React UI is built and consumes
`/api/snapshot`. Backend suite: 28 passed. Live UI: LLM/Hardware LIVE, voice
and Frigate UNAVAILABLE with reasons, 5/7 sources ok, top bar
`DEGRADED TELEMETRY`. The R3F face canvas was also stuck at 300×150; it now
fills the stage (1276×690 landscape, 1054×1521 portrait). The mock
mission/approvals remain only as explicitly badged prototype content.

Still not done: SSE/event bus, vision capture, a rebuilt face visual acceptance,
production restart to Phase C, and approval action wiring. The Phase 3 agent
lifecycle is implemented and verified on a staging backend/UI (8421/4174); see
`phase3-implementation.md`. No commit or push.
