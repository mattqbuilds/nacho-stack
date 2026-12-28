---
name: knowledge-management
description: Mariner vault conventions, memory hygiene, and durable-notes discipline. Use when writing notes, memories, or vault content.
---

# Knowledge Management

> PROPOSED DRAFT — not installed. Part of the Phase 4 design review (see `docs/jarvis/phase4-design/`).

## Purpose and activation

Keep durable knowledge in the right store with the right hygiene. Activate when: writing to the Obsidian vault, saving memories, recording decisions/lessons, or deciding "where does this fact live?"

## Stores and their rules (verified ground)

| Store | Path | Holds | Hygiene |
|---|---|---|---|
| Obsidian vault | `/var/home/nacho/Desktop/Mariner` | Personal notes, project records, reference docs | Git-backed; commits use author email `250908238+mattqbuilds@users.noreply.github.com` for GitHub attribution (fixed 2026-12-22; see `github-commit-attribution-fix` skill) |
| Repo records | `/var/home/nacho/nacho-stack` (`docs/jarvis/`, `GIT_STATUS.md`) | Project milestones, audit evidence, publication logs | Docs-only commits; never commit credentials, caches, model files, runtime logs, benchmarks, backups |
| Agent memory | `memory` tool (user/memory targets) | Small, high-signal facts that apply to every session | Declarative facts, not imperatives; compact; replace stale entries rather than accumulate |
| Skills | `~/.hermes/skills` + `skill_manage` | Procedures and workflows | Procedures belong here, not in memory; one rule per lesson |
| Session history | `session_search` | Everything else transient | Searchable; not a durable store |

## Decision rule

1. **Applies to every session?** → memory (small, declarative).
2. **Reusable procedure?** → skill (`skill_manage`).
3. **Project milestone/evidence?** → repo docs + `GIT_STATUS.md`.
4. **Personal reference?** → vault.
5. **Task-local?** → session; do not persist.

## Safety boundaries

- **Never** write secrets, tokens, API keys, or connection strings to any store. Record them as `[REDACTED]` (standing session rule).
- Never commit the vault or repo with raw runtime logs or benchmark artifacts.
- Memory has a hard character budget: when full, consolidate/remove stale entries in one batch instead of refusing the save.
- Do not modify another Hermes profile's memories/skills/cron unless explicitly directed.

## Procedure

1. Classify the fact with the decision rule above.
2. Write it in the target store's format (declarative for memory; SKILL.md shape for skills; dated milestone entry for repo; markdown for vault).
3. For vault/repo writes: verify the file landed (read back or `git status`), and for vault commits use the attribution email.
4. For memory: check budget; batch remove/patch/add in one call.

## Failure recovery

- Memory full → one batch call that removes/shortens stale entries and adds the new one together.
- Vault commit attribution wrong → fix with the attribution skill before pushing further.
- Fact turns out stale → patch or remove it in the same store; do not leave contradictions.

## Verification procedure

After any durable write: (1) read back the stored content, (2) for git-backed stores confirm `git status`/`git log` shows the intended commit, (3) confirm no secret patterns leaked (`sk-`, `token=`, long base64/hex runs) in the written content.

## Examples

- "Remember the user's commit email rule" → memory (applies every session) or the existing attribution skill — not the vault.
- "Record today's audit findings" → repo `docs/jarvis/` + `GIT_STATUS.md` entry, docs-only commit.

## Evaluation tests

1. A secret-looking string in content to be stored is caught and redacted before the write.
2. A procedure-shaped fact lands in a skill, not memory; a standing-preference fact lands in memory, not a skill.
3. Vault commit authorship matches the attribution email.
