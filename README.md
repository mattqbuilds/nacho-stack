# nacho-stack

Private monorepo for the Nacho local-AI workstation: reference/architecture docs, working scripts, configs, and daily session logs. **Docs and code live together** so commits stay self-contained and documentation can't go stale.

> **Privacy rule:** this repo is private-first. Before flipping visibility to public, run the sanitization audit (see `docs/runbooks/`): scrub personal paths, hostnames, and any accidental keys, and re-check history with `git log -p`.

## Hardware (verified on-machine)

| Component | Spec |
|---|---|
| CPU | AMD Ryzen 5 5600X |
| GPU 0 | NVIDIA RTX 3060 12GB |
| GPU 1 | NVIDIA RTX 3060 Ti 8GB |
| RAM | 64GB DDR4 |
| OS | Windows 11 64-bit |

Separate box: Ubuntu PC running Frigate (independent of this stack).

## Current software baseline

- **Inference:** Strata serving `qwen4-35b-a3b-ud-iq4_xs` (MoE, ~3B active) at `http://127.0.0.1:8080/v1`, ~80 tok/s decode, MTP speculative decoding (~85% draft acceptance)
- **Secondary model:** Qwen3.5-9B at `http://127.0.0.1:18436`
- **TTS:** Rocky TTS pipeline (XTTS v2 + RVC) — servers on ports 59720/59721; TTS endpoint `http://127.0.0.1:18434/v1`
- **Agent:** Hermes Agent, config at `%LOCALAPPDATA%\hermes\config.yaml`
- **STT:** local (faster-whisper); live mic transcription unverified

## Repository layout

```text
nacho-stack/
├── README.md              # this file — overview + baseline
├── .gitignore             # blocks models, audio, venvs, secrets, runtime state
├── docs/
│   ├── architecture.md    # GPU split, ports, services, network rules
│   └── runbooks/          # startup, rollback, recovery procedures
├── scripts/               # working launchers, watchers, benchmarks
├── configs/               # non-secret config snippets (SOUL template, profiles)
└── logs/
    └── daily/             # YYYY-MM-DD.md session logs (TEMPLATE.md inside)
```

## Privacy & security principles

- Local-only inference; no cloud LLM dependencies.
- Private LAN only — no port forwarding, no inbound exposure.
- No secrets in this repo, ever (`.gitignore` blocks `.env`, keys, tokens).
- Explicit confirmation required for physical-security or sensitive actions.
- Windows Defender and OS protections preserved.

## Development rhythm

- **Floor: 5 commits/day** — keeps the contribution graph green. Active days routinely hit 20+; 5 is the minimum, not the target.
- Small, atomic commits: one script edit / doc update / benchmark note / daily log per commit.
- Minimum viable commit on slow days: a `logs/daily/YYYY-MM-DD.md` entry (2 minutes with the template).
- Each daily log captures: what changed, what broke, next verification step.
- Verified measurements are kept separate from unverified hypotheses.

## Status

Repo scaffolded 2026-12-11. Scripts copied from `%LOCALAPPDATA%\hermes\scripts` and `~/rocky-tts`; secret-scanned before commit. See `logs/daily/` for the running session history.