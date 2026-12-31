# Telemetry `content_capture: preview` Migration Plan (STANDALONE — not part of the GPU window)

Per user disposition 2026-12-30: keep the database, assess preview migration, handle separately with backup and before/after verification. **Not yet applied — awaiting explicit go.**

## Why

- Active store `hermes_otel_local.db` runs at plugin default `content_capture=full` (no override in config.yaml): every prompt/response stored unclipped. 543 MB + 35 MB WAL and growing; spans named `chat /models/...`, `hermes.logical_llm_call`.
- `preview` clips stored content to 1,200 chars per event (plugin.yaml default docs) — preserves span/metric debugging and audit trail shape while cutting prompt-content-at-rest.
- Dormant `hermes_otel_live.db` (525 MB, 1.x, Dec 23, no process holds it, no backup) stays **on hold** per user decision; not touched by this plan.

## Exact change (one reversible config line)

1. **Backup:** `cp ~/.hermes/config.yaml ~/.hermes/config.yaml.bak-pre-otel-preview`
2. **Apply:** set under the `hermes_otel` plugin config: `content_capture: preview` (exact key path confirmed against `~/.hermes/plugins/hermes_otel/plugin.yaml` before editing; file-tool edits to config.yaml may be blocked → use `hermes config set` equivalent if available).
3. **Activate:** otel plugin reads config at load → gateway restart required. **This interrupts the live session** — schedule when Nacho is present; the gateway service auto-restarts (`systemctl --user restart hermes-gateway.service` or equivalent per current runtime).

## Before/after verification

| Check | Before (capture now) | After (expect) |
|---|---|---|
| Config value | `content_capture` absent (default full) | `preview` set |
| Gateway health | `hermes gateway status` active | active, no plugin errors in journal |
| Event flow | events accruing in local.db (row count + max ts) | events still accruing; new span `data` payloads ≤ ~1.2 KB text (vs current avg 248 KB) |
| Dashboard | otel dashboard queries work | unchanged for spans/metrics; content fields show clipped previews |
| Rollback | — | restore backup config + restart gateway |

## Open question for Nacho

Audit/retention requirement check: if anything downstream needs full prompt text from telemetry (it currently appears to be debugging-only), preview would break that. Nothing found that reads full content — but that's an assessment, not a guarantee.