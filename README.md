# nacho-stack

Private monorepo for the Nacho local-AI workstation: reference/architecture docs, working scripts, configs, and daily session logs. **Docs and code live together** so commits stay self-contained and documentation can't go stale.

> **Privacy rule:** this repo is private-first. Before flipping visibility to public, run the sanitization audit (see `docs/runbooks/`): scrub personal paths, hostnames, and any accidental keys, and re-check history with `git log -p`.

## Hardware (verified on-machine)

| Component | Spec |
|---|---|
| CPU | AMD Ryzen 5 5600X |
| GPU 0 | NVIDIA RTX 3060 Ti 8GB — desktop/compositor and voice target |
| GPU 1 | NVIDIA RTX 3060 12GB — current Q4_K_XL inference (raw llama.cpp); historical Strata |
| RAM | 64GB DDR4 |
| OS | Bazzite (Fedora Atomic) |

The two GPUs are **not** a unified VRAM pool. The current Q4_K_XL container splits layers across both cards (~9.3 GB on the 3060 12 GB + ~4.6 GB on the 3060 Ti 8 GB); the historical Strata profile used GPU1 only. Do not treat the Ti as a free inference card; desktop/compositor still runs on it. **Strata 0.2.37 is installed but stopped; it is a historical/candidate alternative, not the current primary.**

## Corrected live architecture

```text
User → Hermes gateway :8742
  → Hermes 1.1.1 (primary orchestrator: plan/route/memory/skills/tools/verifier/scheduler)
     ├─ specialist profiles: research / engineer / sysops / librarian / browser (proposed/mapped)
     ├─ Agent Zero v2.16 :5080 (bounded executor: browser/terminal/file; no duplicate model loop)
     ├─ memory/durable state: Obsidian + FTS5/SQLite + task journal
     ├─ tools/MCP/computer use: scoped per task, audited, revocable
     └─ :8082 — raw llama.cpp 1.2.0-dev, Qwen4-35B-A3B Q4_K_XL, 131,072 configured
          (current primary; 5.14 bpw; single slot; both GPUs split)
  Strata 0.2.37: installed, runtime stopped — historical/candidate only, not current.
```

The specialist profiles and delegation routing are proposed/mapped; delegation is default fail-closed. Agent Zero is an executor, not a second orchestrator. The current inference is the `:8082` branch; Strata is not a parallel component.

## Current JARVIS stack (live 2026-12-28/29; historical 2026-12-22)

- **Primary inference:** raw `llama.cpp` 1.2.0-dev Q4_K_XL container `q4xl-8082` at `http://127.0.0.1:8082/v1` — `Qwen4-35B-A3B-UD-Q4_K_XL`, 56,376,690,560 params / 36,228,357,632 bytes / 5.14 bpw average, 131,072 context, single slot, both GPUs split, 21,240 MiB expert/PLE weights in pinned CPU, 5,846 MiB MoE cache, `--moe-cache-cpu-share 0.00`, MTP draft n-max 2, q8_0 KV, FA on. Strata 0.2.37 is installed but its runtime is **stopped**; `:8081` is exited; `:8080` is free. The live log shows 240 tasks / 231 completed / 185 long, median decode 21.68 tok/s (p90 34.14), median prefill 387.67 tok/s (p90 462.93), median MTP acceptance 0.75.
- **Agent orchestration:** Hermes Agent **1.1.1** (`2026.9.24`, local `4f19896848cf`), config at `~/.hermes/config.yaml`. Primary is the Q4_K_XL path on `:8082`, context 125,000, compression 0.75 / `threshold_tokens` 49,152 / target 0.20 / protect last 20 / min tail 3 / max attempts 3 / `checkpoint_required false` / `prepare_ahead true`. `fallback_providers` is currently `[]` and `llama-gemma.service` is inactive, so **there is no configured automatic fallback right now**.
- **Fallback:** historically Gemma 4 12B QAT through llama.cpp was the sole fallback, tested via a controlled failover. It is **not currently configured or running**; restore/configure it in an approved maintenance window if redundancy is required. Do not claim an active fallback.
- **Voice:** Piper 1.2.0 with `en_US-lessac-medium` for text-to-speech is verified. Speech-to-text is not operational (the faster-whisper base cache is incomplete) and no VAD service is installed; the physical Wavo POD USB mic is present, but the live user-voice path is unverified. This is a pre-existing gap, not a regression.
- **Context compression:** Hermes automatic compression is enabled, but the live values are 0.75 / `threshold_tokens` 49,152 (0.75 × 65,536) — not 0.75 / 93,750 and not 0.50 / 55,705. The 125,000 context vs 49,152 threshold is an unresolved inconsistency. Automated commits in CLI-resumed sessions are not yet verified — see `docs/jarvis/KNOWN_LIMITATIONS.md` and `docs/jarvis/phase5/01-current-assessment.md`.

## Repository layout

```text
nacho-stack/
├── README.md                   # this file — overview + current baseline
├── .gitignore                  # blocks models, audio, venvs, secrets, runtime state
├── docs/
│   ├── architecture.md         # architecture/ports (historical 12/22 + current-state correction)
│   ├── jarvis/
│   │   ├── AGENTS.md           # working rules for agents on this project
│   │   ├── PROJECT.md          # what the project is and how it fits together
│   │   ├── DECISIONS.md        # key choices and rejected alternatives
│   │   ├── TASK_STATE.md       # current state: verified vs unverified
│   │   ├── TODO.md             # remaining work and next actions
│   │   ├── CHANGELOG.md        # deployment and change history
│   │   ├── VERIFICATION.md     # acceptance tests with measured results
│   │   ├── FAILOVER.md         # controlled fallback and restore procedures
│   │   └── KNOWN_LIMITATIONS.md # what is not verified, and why
│   └── runbooks/               # startup, rollback, recovery procedures
├── scripts/                    # working launchers, watchers, benchmarks
├── configs/                    # non-secret config snippets (SOUL template, profiles)
└── logs/
    └── daily/                  # YYYY-MM-DD.md session logs (TEMPLATE.md inside)
```

## Privacy & security principles

- Local-only inference; no cloud LLM dependencies.
- Private LAN only — no port forwarding, no inbound exposure.
- No secrets in this repo, ever (`.gitignore` blocks `.env`, keys, tokens).
- Explicit confirmation required for physical-security or sensitive actions.
- OS/driver protections preserved; no kernel or boot changes without necessity.

## Development rhythm

- **Floor: 5 commits/day** — keeps the contribution graph green. Active days routinely hit 20+; 5 is the minimum, not the target.
- Small, atomic commits: one script edit / doc update / benchmark note / daily log per commit.
- Minimum viable commit on slow days: a `logs/daily/YYYY-MM-DD.md` entry (2 minutes with the template).
- Each daily log captures: what changed, what broke, next verification step.
- Verified measurements are kept separate from unverified claims.

## Status

JARVIS deployment completed 2026-12-22: Strata primary serving Qwen4-35B-A3B Compact on the RTX 3060, Hermes pointed at it with Gemma as sole fallback, and controlled failover/restore tested. That is historical. As of 2026-12-28/29 the live `:8082` is a raw `llama.cpp` 1.2.0-dev Q4_K_XL container; Strata is installed but stopped, `:8081` is exited, and `:8080` is free. Hermes 1.1.1 points at the Q4_K_XL path; `fallback_providers` is empty and `llama-gemma.service` is inactive. See `docs/jarvis/phase5/README.md` for the current assessment, bottleneck analysis, research sources, target architecture, roadmap, exact benchmark matrix, safe implementation/rollback, acceptance criteria, and the verified/hypothesis/untested split. Repo scaffolded 2026-12-11; earlier Windows-era baseline is historical.

## 2026-12-28/29 live state and Phase 5

Live `:8082`: raw `llama.cpp` 1.2.0-dev Q4_K_XL container `q4xl-8082` (image digest `61cbaa7b…`, commit `6a72ead81`), 131,072 context, single slot, both GPUs split, 21,240 MiB CPU expert/PLE weights, 5,846 MiB MoE cache, CPU share 0.00, MTP n-max 2, q8_0 KV, FA on, 12 threads. Live log: 240 tasks / 231 completed / 185 with ≥100 output tokens; median decode 21.68 tok/s (p90 34.14), median prefill 387.67 tok/s (p90 462.93), median MTP acceptance 0.75. Historical 16K record: 702.00 prefill / 18.41 decode (31 tokens) / 26.606 s wall; 9.3K: 624.10 / 26.50 / 16.55 s.

Context ladder: 16K is a historical derived PASS (task 26077; original JSON UNVERIFIED due the stale parser); 32K was blocked by an external task (no inference sent); 64K/96K/128K are not started. Do not claim 128K verified.

Historical comparisons: Strata `:8082` (489 requests) median decode 74.0 / prefill 1,616.2 / 96% expert hit / 58–72% MTP; `:8081` IQ4_XS 2-slot full 20K/slot 2.76–4.24 decode / ~416 prefill / ~3.6 aggregate / 142.037 s wall. The Strata runtime is stopped; `:8081` is exited. These are baselines, not current live measurements.

Jarvis/Hermes acceptance overall: **PASS** (historical, 2026-12-28T232406Z), with recorded limitations: compression commit not verified, STT/VAD not operational, boot persistence gaps, and now no configured automatic fallback (`fallback_providers: []`, `llama-gemma.service` inactive). The Phase 4 report is at `docs/jarvis/phase4/ACCEPTANCE.md`; the current live-state audit is `docs/jarvis/phase5/01-current-assessment.md`.

Phase 5 (this document set) is research/documentation complete: no production changes, no service restarts, no model/config edits. It provides the exact A/B matrix, harness, task suite, acceptance gates, and rollback plan. The next step is an approved maintenance window for the Q4_K_XL MoE-cache/PLE/offload A/B and the Strata-vs-Q4 task-quality A/B. The mission controller completes only after the implementation/documentation commit is pushed and `origin/main` is verified to contain it; it does not complete on a benchmark alone.

### Measured vs historical vs experimental

| Class | Examples | Allowed use |
|---|---|---|
| Measured live | `:8082` 240-task log medians (21.68 decode / 387.67 prefill); 16K derived record (702.00 / 18.41 / 26.606 s) | Describe the current baseline; the 16K record is not proof of stable 131K |
| Historical benchmark | `:8081` 2.76–4.24 / ~416 / ~3.6; Strata 74.0 / 1,616.2 / 96% hit; 9.3K/16K older records | Comparison only; not current production performance |
| Experimental target | MoE-cache/PLE/offload/KV/split/MTP variants; Strata promotion; future profiles | Hypotheses until the approved-window A/B and task-suite gates pass; never advertise as current |

## Completion gates

Phase 5 completes research/documentation, not the full Jarvis mission. The next implementation work is governed by:

| Gate | Required outcome | Status |
|---|---|---|
| A. Production reliability | Resolve fallback, compression threshold, boot persistence, and recovery behavior | Open |
| B. Jarvis implementation | Install/test specialist profiles, skills, delegation, memory, task execution, Agent Zero, computer use, and voice | Open |
| C. Publication and soak | Acceptance tests, docs, rollback drill, 24–72 h soak, and verified GitHub publication | Open |

The experimental A/B tuning belongs in an approved maintenance window. It must not be mixed into ordinary production operation or silently change the live model. Gate A must pass before Gate B claims a reliable Jarvis; Gate C only after a measured soak and a verified remote commit. Phase 5 does not complete A/B/C.

## Persistent controller (Phase 6)

One controller, one completion condition:

- `jarvis-mission.service` → `mission_supervisor.py` → `mission_controller.py`; the observer is read-only.
- `COMPLETE` only when E2E delegation/task/computer use, compression, recovery, boot persistence, soak, acceptance, and docs publication all PASS. Missing reports are PENDING; a stale/weak COMPLETE is corrected to BLOCKED.
- Current state (2026-12-29 ~06:51 UTC): service active/enabled, supervisor PID 2598070, last controller PID 2599371, recovery PASS, boot PASS, `BLOCKED: BLOCKED`/`COMPLETE: PENDING`; missing E2E delegation/task/computer use, compression, soak. Not COMPLETE; no publication.
- Service restart/recovery verified: PIDs changed, state preserved, supervisor restarted the controller. Boot units enabled/active; container start times unchanged.
- 2026-12-29: compression threshold fixed to 93,750/125,000 (backup `~/.hermes/config.yaml.20261229T070000Z.bak`); test runner waiting for an idle slot, no PASS report yet. E2E Agent Zero endpoint blocked (`host.docker.internal`→169.254.1.2:8082 refused; live model 127.0.0.1:8082 via pasta), so `task_execution` remains BLOCKED; no E2E PASS. Controller remains `RUNNING`/`BLOCKED`; no publication.
- Live gateway restart is UNVERIFIED: the Hermes gateway guard blocks restarting the gateway from inside its process tree; the controller loop is gateway-independent, but the live test must run from a separate shell. Host reboot not executed; boot enablement/linger/boot units are configured.

Details: `docs/jarvis/phase6/PERSISTENT_CONTROLLER.md`.
