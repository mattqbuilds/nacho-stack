# Phase 4 Design — Delegation Architecture & Specialist Skill Packs

**Status: design pass, read-only.** Produced under the 2026-12-28 review/correction authorization: no production Hermes or Strata changes, no profiles created, no skills installed, no config applied. Everything here is a proposal awaiting review.

## Gate status

| Gate | Scope | Status |
|---|---|---|
| G1 | Delegation architecture — verify installed Advanced Delegation v1.3.0, produce exact proposed config | **Design complete** (`DELEGATION.md`). Not applied. |
| G2 | Specialist capabilities — map six packs against installed skills, draft missing material | **Design complete** (`SKILL-MAPPING.md`, `proposed-skills/`). Drafts not installed. |
| G-accept | Acceptance tests (routing, delegation, verification, false-completion prevention) | **Planned** (`DELEGATION.md` §6). Not run — requires an isolated test profile first. |
| OG-1 | Strata boot persistence (`strata-jarvis.service` disabled+inactive; reboot does not restore `:8082`) | **Open, separate.** TODO.md #2 / Phase 2 gate G1. Not addressed here. |
| OG-2 | Hermes compression commit unverified on the CLI path | **Open, separate.** KNOWN_LIMITATIONS.md #1 / TODO.md #1. Not addressed here. |
| OG-3 | Agent Zero boot persistence (same class as OG-1) | **Open, separate.** Phase 2 gate G2. Noted so specialist work does not obscure it. |

Specialist work below must not be allowed to obscure OG-1/OG-2/OG-3; they stay visible until each has its own approval and evidence.

## Verified facts (evidence anchors)

- Plugin `advanced-delegation` **enabled**, v1.3.0, pinned `1.3.0 @ efc918ec`, official tier, category `tools` (`hermes plugins list` / `hermes plugins search`).
- Source at `~/.hermes/plugins/advanced-delegation/` (`manifest.yaml`, `plugin.py`, `model_map.py`, `profile_routes.py`, `store.py`, `README.md`, `skills/model-routing/`).
- `requires_hermes: >=0.22.5`; running **Hermes Agent v1.1.1 (2026.9.24)** — compatible. Core API `agent.delegation_provider.DelegationProvider` imports cleanly.
- `~/.hermes/config.yaml` has **no `delegation:` block**; `hermes delegation config --show` reports `Default (delegation.backend: default)` — subagents use the main model. The plugin is loaded but no extra mode is active.
- Profiles: only `◆default` exists (`qwen4-35b-a3b-compact`, gateway running). No specialist profiles.
- All six proposed skill packs are **absent** from `~/.hermes/skills` (1,007 visible entries at scan time; Phase 2 recorded 1,042 `SKILL.md` files by a different counting method — noted, not reconciled).
- Agent Zero v2.16 was verified in Phase 2 (container `/a0` at git tag v2.16, commit `2b0b3a4`); it remains the bounded Execution specialist and is not replaced here.

## Recommendation

1. **Keep `delegation.backend: default` for now.** It is correct for the single-model reality (one Qwen4 route on `:8082`, single-stream). The plugin's extra modes add value only with routes or profiles that exist.
2. **Target state: `profile_routes`** with five specialist profiles (research, engineer, sysops, librarian, browser) — exact config and profile-creation commands in `DELEGATION.md` §2–3, gated behind isolated testing (Phase 2 gate G3).
3. **`model_map` is not recommended today**: with only the local route available it duplicates `default`; it becomes useful only when a second (cheap/scout) route exists.
4. **Draft the four missing skill packs** (`proposed-skills/`); reuse the installed skills for the two covered packs (`software-engineering`, `deep-research`) instead of duplicating them.

## Files

- `DELEGATION.md` — Gate 1: verified schema, both backend modes, exact proposed config, application/rollback procedure, acceptance test plan.
- `SKILL-MAPPING.md` — Gate 2: six packs vs installed skills, reuse map, gap analysis.
- `proposed-skills/<pack>/SKILL.md` — drafts of the four missing packs (not installed).

## Validation

- Secret scan: clean (proposed configs use `api_key: [REDACTED — never committed]` placeholders; local route needs no key).
- All host commands in this pass were read-only (`plugins list/search`, `delegation config --show`, `profile list`, `ls`, source reads).
