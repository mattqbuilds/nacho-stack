# Strata MTP depth A/B — verification & rollback procedure

Status: **PREPARED, NOT EXECUTED.** Production changes are **NOT AUTHORIZED**
(2026-12-27 audit). This document is the approval-gated plan. `:8081` stays
stopped. Nothing here runs without explicit sign-off.

Date prepared: 2026-12-27 (MST). Harness: `scripts/strata_baseline_verify.py`
(default mode `dry-run`; live modes require explicit `--mode smoke|full`).

---

## 0. Ground truth at preparation time (2026-12-27)

| Item | Value | Evidence |
|---|---|---|
| Live engine | PID 19241, started Sat Dec 26 18:01:01 2026 | `ps -o lstart`, `procs/19241.json` |
| Effective spec flags | `--spec 3 --spec-long-ctx 3072 --lookup-max-t 12` | `/proc/19241/cmdline`, `procs/19241.json` |
| Conversation cache (effective) | 13056 MiB | engine cmdline |
| Launch JSON | `launch/jarvis-qwen4-8082.json`, mtime Dec 26 18:00:42 | says `--spec 2`, `qwen4_mtp_spec 2`, cache 15360 MiB |
| Profile override | `overrides: {}`, revision `291e88cf5fcb280c` | `~/.config/strata/profiles/jarvis-qwen4-8082.json` |
| Model | `qwen4-35b-a3b-compact`, loaded, ctx 131072 | `:8082/v1/models` |
| Other listeners | `:8096` = pasta.avx2 (unrelated); `:8080`, `:8081` closed | `ss -tlnp` |

**Known discrepancy (do not "fix" blindly):** the launch JSON on disk says
`--spec 2`, but all four Dec 26 engine starts (08:34:25, 11:14:37, 17:54:39,
18:01:02 — engine.log) ran `--spec 3` plus `--spec-long-ctx 3072` and
`--lookup-max-t 12`, with cache 13312→12800→11776→13056 MiB. The JSON is a
snapshot written before launch; the runtime derives/overrides engine args.
**Ground truth is always the running engine's `/proc/<pid>/cmdline`,** never
the JSON. The A/B in §3 must verify the effective cmdline after every restart,
and if the typed override does not change `--spec`, escalate to the run-config
lever (`strata models inspect` / `strata profile edit`) — discovered at
execution time, under approval, with `--plan` first.

## 1. Audit baseline (corroborated, 2026-12-27)

Traced to engine.log lines (morning of 2026-12-27, pre-audit traffic):

| Prompt | Prefill tok/s | Decode tok/s | Engine.log lines |
|---|---|---|---|
| 2K | 1,801–1,893 | 86.9–90.8 | 3302, 3307 |
| 8K | 2,406–2,419 | 79.1–85.4 | 3312, 3317 |
| 16K | 2,472 | 77.1 | 3322 |
| 32K | 2,447 | 76.7 | 3328 |

Provenance: `server.log` assigns unique per-request IDs (e.g.
`[request d04177658278, 2026-12-27 10:03:40]`); engine.log serve lines carry
token counts, prefill/decode rates, and draft acceptance. The repeat run
**strengthens statistical confidence** in this baseline; it does not treat
the existing measurements as invalid.

## 2. Approval gates

| Action | Gate |
|---|---|
| `--mode dry-run` (log parse only, no network) | None needed — read-only |
| `--mode smoke` / `--mode full` (requests to :8082) | **User approval.** No config change, no restart, but real load on the production endpoint Hermes itself uses |
| Any profile/run-config change + `strata runtime restart` | **User approval — maintenance window.** Drain + restart of :8082 interrupts the live Hermes session |

## 3. Procedure (executed only after approval, in order)

### Phase 1 — baseline repeat (no restart)

```bash
python3 ~/nacho-stack/scripts/strata_baseline_verify.py --mode full
```

- 16 sequential requests: 5×2K, 5×8K, 3×16K, 3×32K (audit requirement 1).
- ~4–6 min. Run from a single terminal invocation; avoid concurrent Hermes
  traffic (Hermes is served from :8082). The harness flags ambiguous windows.
- Artifacts: `~/nacho-stack/acceptance/strata-baseline-verify/<stamp>_full_<id>/`
  with per-request raw JSON, log slices, `summary.json`, `summary.md`, and
  pre/post evidence (model identity, config sha256, engine cmdline + binary
  hash, model-file stats, GPU snapshot) — audit requirement 2.
- Success: 16/16 correlated, `/v1/models` = `qwen4-35b-a3b-compact` before
  and after, compare `summary.md` against §1 table.

### Phase 2 — MTP depth A/B (maintenance window, gated)

Change **only** MTP depth. Same model, pack, PLE, expert profile, `--kv int8`,
`--prefill 4096`, `--max-context 131072`, cache size, vision.

1. Pre-check (read-only):
   ```bash
   strata runtime status
   strata profile show jarvis-qwen4-8082
   strata profile set jarvis-qwen4-8082 <spec-key>=2 --plan   # discover typed key first
   strata models inspect qwen4-35b-a3b-compact
   ```
2. Apply the depth change through the lever that verifiably moves
   `--spec` on the engine cmdline (profile override or run config; `--plan`
   before saving; `strata profile history` records the revision).
3. Restart and verify:
   ```bash
   strata runtime restart --profile jarvis-qwen4-8082
   strata runtime verify
   # ground truth check — must show the intended --spec N:
   cat ~/.local/state/strata/procs/*.json | python3 -c "import json,sys; ..."  # or:
   tr '\0' ' ' < /proc/<new-engine-pid>/cmdline
   ```
4. Re-run Phase 1 campaign → run B directory. Compare A vs B:
   - decode tok/s and TTFT at 16K/32K,
   - draft acceptance (accepted/of) — must not regress,
   - zero uncorrelated/errored requests.
   Optional native evidence: `strata bench run --profile jarvis-qwen4-8082
   --suite serving-smoke --repeat 5 --out <dir>` on each side, then
   `strata bench compare` (0.1.89 has native bench/report/compare).
5. Decision: adopt only if B improves decode/TTFT without acceptance
   regression and without errors; otherwise roll back (§4).

## 4. Rollback

```bash
strata profile rollback jarvis-qwen4-8082        # restores saved revision (current: 291e88cf5fcb280c)
strata runtime restart --profile jarvis-qwen4-8082
strata runtime verify
tr '\0' ' ' < /proc/<new-engine-pid>/cmdline     # must show --spec 3 --spec-long-ctx 3072 --lookup-max-t 12
curl -s http://127.0.0.1:8082/v1/models          # qwen4-35b-a3b-compact, loaded, 131072
tail -5 ~/.local/state/strata/launch/jarvis-qwen4-8082.engine.log
```

Rollback is complete only when: effective cmdline matches §0, `/v1/models`
healthy, `runtime verify` passes one-token generation, engine log clean, and
the Hermes session on :8082 is serving again. If restart fails to come up:
`strata runtime status`, engine log tail, and `strata runtime cleanup`
(never touches running instances; PID+start-time+cmdline checked).

## 5. Known constraints

- **Engine instrumentation is BLOCKED** (`BLOCKED_NO_SOURCE_OR_BUILD_RECIPE`,
  `docs/phase4-bench.md`): no Strata source/build recipe; host lacks
  cmake/ninja/rustc/cargo/clang/meson. The harness is therefore log-based
  (engine.log serve lines + server.log request IDs + raw JSON), which is
  sufficient for the audit's evidence requirements.
- Do not fabricate after-metrics; no production stop for a gate; no
  promotion without the instrumented-build precondition + gate + explicit
  human sign-off (phase4-bench convention).
- `strata timeskip` exists (checkpoint → bounded revision → check → decide →
  apply) as an alternative revision workflow; it requires a workspace and
  `--revise-command` and is not the primary path for a flag-only A/B.

## 6. Agent-level qualification — SEPARATE TRACK (not this harness)

Synthetic inference benchmarks do **not** establish that Hermes can manage
long conversations. Audit verdicts: long-context reliability **Unresolved**,
automatic compression **Failing**. Separate tests required, at 125K–225K
working context, before any reliability claim:

- [ ] Hermes compression: trigger auto-compression at ≥125K context; verify
      the compaction summary preserves active instructions and anchors
      (reference codes, file paths, decisions) — currently failing.
- [ ] Long-session continuation: multi-turn session ≥50 turns with tool use;
      verify no instruction loss, no stalls, correct resumption after
      compaction events.
- [ ] Tool-execution reliability under large project prompts.
- [ ] Memory retrieval correctness after context churn.

Results recorded separately (own artifact directory, own sign-off). A green
Phase 1/2 inference result does **not** check any box here.