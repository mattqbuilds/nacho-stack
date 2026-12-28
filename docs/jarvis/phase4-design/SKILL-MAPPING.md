# Gate 2 — Specialist Skill Packs: Mapping Against Installed Skills

**DESIGN ONLY.** Nothing installed. Scan basis: `~/.hermes/skills` (1,007 visible entries at scan time) + plugin-scoped skills; name/token matching, then manual review of the top candidates. Phase 2 counted 1,042 `SKILL.md` files by a different method; the difference is noted, not reconciled.

## Verdict summary

| Pack | Existing coverage | Action |
|---|---|---|
| `software-engineering` | **Well covered** — do not duplicate | Reuse map only |
| `deep-research` | **Well covered** — do not duplicate | Reuse map only |
| `linux-systems-engineering` | Partial (security-hardening heavy; host-ops thin) | **Draft** (Bazzite host-ops focus) |
| `jarvis-task-execution` | Fragments only (planning, executor verification) | **Draft** (delegation + completion-proof protocol) |
| `knowledge-management` | Plugin-scoped (Obsidian) + built-in memory/session tools; no vault conventions | **Draft** (Mariner vault + memory hygiene) |
| `computer-operator` | Tooling exists (`computer_use`/cua-driver, desktop UI tools); no operating protocol | **Draft** (confirmation + recovery protocol) |

Rationale: the plan said to build six packs "rather than download a huge collection," but the honest reading of the installed library is that two of the six already exist in better shape than anything new would be. Duplicating them would violate the repo's own no-duplication discipline and the plan's progressive-disclosure rule. Draft only the four genuine gaps.

## Reuse maps (for the two covered packs)

### `software-engineering` → installed skills

- Process: `planning-and-task-breakdown`, `spec-driven-development`, `to-spec`, `to-tickets`, `implement`, `incremental-implementation`, `software-development/test-driven-development`, `tdd`, `triage`
- Quality: `code-review`, `code-review-and-quality`, `requesting-code-review`, `simplify-code`, `code-simplification`, `codebase-design`, `domain-modeling`, `performance-optimization`, `observability-and-instrumentation`
- Debugging: `diagnosing-bugs`, `systematic-debugging`, `software-development/test-driven-development`
- Git: `git-workflow-and-versioning`, `github`, `git-guardrails-claude-code`
- Delegation-side coding: `claude-code`, `codex`, `spike`, `prototype`

Gap note: none material for a general engineering role. The Jarvis-specific layer is orchestration, which belongs to `jarvis-task-execution` (below), not here.

### `deep-research` → installed skills

- Core: `research`, `grounded-citations`, `agent-reach` (platform reads), `defuddle` (clean page extraction)
- Specialized: `arxiv`, `youtube-content`, `competitor-news-monitor`, `omh-deep-research`
- Verification discipline: `grounded-citations` (cited, verifiable sources) is the anchor for the plan's "fact verification, citations, uncertainty tracking" requirement.

Gap note: the plan's "source hierarchy + uncertainty tracking" is a thin wrapper over `research` + `grounded-citations`; if a dedicated entry point is ever wanted, it should be a 20-line router skill, not a new library. Not drafted now.

## Gap analysis (for the four drafted packs)

### `linux-systems-engineering`

Installed coverage is security/forensics-heavy (`analyzing-linux-*`, `hardening-*`, `deploying-*`) plus three adjacent ops skills (`linux-storage-smb-host`, `linux-media-nas`, `self-hosted-container-stack`) and `local-llm-serving`, `display-output-troubleshooting`. **Missing:** Bazzite/Fedora Atomic specifics (rpm-ostree vs dnf, layering rules, `/var` home layout), systemd user-unit patterns for this host, NVIDIA multi-GPU ops (dual 3060/3060 Ti, `--split-mode layer`), firewalld audit discipline, podman quadlet lifecycle. Draft: `proposed-skills/linux-systems-engineering/SKILL.md`.

### `jarvis-task-execution`

Installed fragments: `planning-and-task-breakdown`, `hermes-executor-verification` (tempfile evidence pattern), `context-handoff`, `handoff`, `omh-ralph-task`, `wayfinder`, `triage`. **Missing:** the actual delegation orchestration contract — when to spawn which specialist, evidence-of-completion requirements, retry/checkpoint rules, false-completion rejection, single-stream queueing policy. This is the highest-value draft because it is the glue the whole architecture needs. Draft: `proposed-skills/jarvis-task-execution/SKILL.md`.

### `knowledge-management`

`~/.hermes/skills` has zero name matches; Obsidian skills are plugin-scoped (`obsidian:obsidian-cli`, `obsidian:obsidian-markdown`, `obsidian:json-canvas`, `obsidian:obsidian-bases`, `obsidian:knap`, `obsidian-headless`, `defuddle`). Built-in: `memory` tool, `session_search`. **Missing:** conventions for the Mariner vault (`/var/home/nacho/Desktop/Mariner`), what goes in memory vs skills vs vault, commit-attribution rule (250908238+mattqbuilds@users.noreply.github.com), secret-hygiene rule (`[REDACTED]`). Draft: `proposed-skills/knowledge-management/SKILL.md`.

### `computer-operator`

Tooling is present and enabled (`computer_use` via cua-driver; `desktop_preview`, `gui_tour`, `focus_pane`, `annotate_preview`; `browser-harness`, `browser-testing-with-devtools`). **Missing:** an operating protocol — screenshot-first inspection, action confirmation before irreversible UI actions, recovery from stuck dialogs, verification of UI state after each action. Draft: `proposed-skills/computer-operator/SKILL.md`.

## Draft contents

Four drafts in `proposed-skills/`, each containing the plan's required sections: purpose & activation criteria, required tools, step-by-step procedure, safety boundaries, failure recovery, verification procedure, examples, evaluation tests. They are **proposals for review**, written to repo only — installing them is a separate approval step (and skill creation in `~/.hermes/skills` would be a production change under the standing constraint).

## Non-duplication check

No drafted skill name collides with any installed skill name (all six pack names confirmed absent; the four drafted names checked against the 1,007-entry listing).
