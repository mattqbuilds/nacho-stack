# nacho-stack

Private monorepo for the Nacho local-AI workstation: reference/architecture docs, working scripts, configs, and daily session logs. **Docs and code live together** so commits stay self-contained and documentation can't go stale.

> **Privacy rule:** this repo is private-first. Before flipping visibility to public, run the sanitization audit (see `docs/runbooks/`): scrub personal paths, hostnames, and any accidental keys, and re-check history with `git log -p`.

## Hardware (verified on-machine)

| Component | Spec |
|---|---|
| CPU | AMD Ryzen 5 5600X |
| GPU 0 | NVIDIA RTX 3060 Ti 8GB — desktop/compositor and voice target |
| GPU 1 | NVIDIA RTX 3060 12GB — primary LLM inference (Strata) |
| RAM | 64GB DDR4 |
| OS | Bazzite (Fedora Atomic) |

The two GPUs are **not** a unified VRAM pool. Strata's `--gpu 1` selects the 12GB RTX 3060; the 3060 Ti is not allocated to primary inference. Separate voice work, when it runs, uses the Ti.

## Current JARVIS stack (verified 2026-12-22)

- **Primary inference:** Strata q4xl profile serving `qwen4-35b-a3b-compact` (Qwen4-35B-A3B, Unsloth Dynamic UD Q4_K_XL) at `http://127.0.0.1:8082/v1`. 131,072-token context, INT8 KV cache, MTP enabled, vision enabled, PLE Q4 lookup table. Managed 8082 profile; primary inference uses the RTX 3060 12GB (GPU 1).
- **Agent orchestration:** Hermes Agent 1.0.8, config at `~/.hermes/config.yaml`. Strata is primary; Gemma 4 12B is the only fallback.
- **Fallback:** Gemma 4 12B QAT through llama.cpp on the same local endpoint. It is activated only when the primary is stopped or failing; the failover procedure stops the primary before starting it so the two models never share VRAM. Gemma is served at 64K context so Hermes' 64K compression minimum is met.
- **Voice:** Piper 1.2.0 with `en_US-lessac-medium` for text-to-speech. Speech-to-text is not operational (the faster-whisper base cache is incomplete) and no VAD service is installed; this is a pre-existing gap, not a regression.
- **Context compression:** Hermes automatic compression is enabled. Its effective trigger is 55,705 tokens (85% of 64K). Automated commits in CLI-resumed sessions are not yet verified — see `docs/jarvis/KNOWN_LIMITATIONS.md`.

## Repository layout

```text
nacho-stack/
├── README.md                   # this file — overview + current baseline
├── .gitignore                  # blocks models, audio, venvs, secrets, runtime state
├── docs/
│   ├── architecture.md         # current Linux/JARVIS architecture and ports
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

JARVIS deployment completed 2026-12-22: Strata primary serving Qwen4-35B-A3B Compact on the RTX 3060, Hermes pointed at it with Gemma as sole fallback, and controlled failover/restore tested. See `docs/jarvis/VERIFICATION.md` for the acceptance table and `docs/jarvis/KNOWN_LIMITATIONS.md` for what is not verified. Repo scaffolded 2026-12-11; earlier Windows-era baseline is historical.

## 2026-12-28 long-context and Jarvis acceptance

Live runtime: Strata q4xl on `127.0.0.1:8082`, serving `qwen4-35b-a3b-compact` (Qwen4-35B-A3B, Unsloth Dynamic UD Q4_K_XL) with a 131,072-token context. Primary inference uses the RTX 3060 12GB (GPU 1); the 3060 Ti remains desktop/voice.

| Rung | Result |
|---|---|
| 16K | PASS |
| 32K | PASS |
| 64K | PASS |
| 96K | PASS |
| 128K | PASS |

The 16K and 32K records are derived from clean server task releases; the original 32K directory is preserved as `UNVERIFIED`. The 9.3K historical rung passed.

Jarvis/Hermes acceptance overall: **PASS**. Report: [`acceptance/jarvis-acceptance-20261228T232406Z.md`](acceptance/jarvis-acceptance-20261228T232406Z.md) and [`docs/jarvis/phase4/ACCEPTANCE.md`](docs/jarvis/phase4/ACCEPTANCE.md). Limitations recorded: none recorded.

The mission controller completes only after the implementation/documentation commit is pushed and `origin/main` is verified to contain it. It does not complete on the last context benchmark.
