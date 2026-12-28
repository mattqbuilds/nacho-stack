# Gate 1 — Delegation Architecture: Verified Schema and Proposed Configuration

**PROPOSED — NOT APPLIED.** No change to `~/.hermes/config.yaml`, no profile creation, no skill install until this passes review and isolated testing.

## 1. Verified behavior of the installed plugin (v1.3.0 @ efc918ec)

Source: `~/.hermes/plugins/advanced-delegation/` (`model_map.py`, `profile_routes.py`, `plugin.py`, `README.md`). Core API: `agent.delegation_provider.DelegationProvider` (import verified).

### 1.1 Modes

Three modes, **one active at a time**, selected by `delegation.backend`:

| Mode | Value | Per-task parameter | What a subagent runs as |
|---|---|---|---|
| Default (built-in) | `default` | none | `delegation.model`/`delegation.provider`, else parent's model |
| Model routes | `model_map` | `option` (enum of configured names) | A named route: provider/base_url/model + optional persona fields |
| Profile routes | `profile_routes` | `profile` (enum of configured names) | A Hermes profile: its own config, model, credentials, skills, SOUL.md |

Current state: `default` (no `delegation:` block in `config.yaml`; confirmed by `hermes delegation config --show`). Switching modes keeps the other mode's settings for when you switch back.

### 1.2 `model_map` schema (verified from source)

```yaml
delegation:
  backend: model_map
  backends:
    model_map:
      options:
        - name: <string>            # what the model picks (enum member)
          description: <string>     # the only text the model reads
          provider: <string>        # OR base_url + model (local/self-hosted)
          model: <string>
          base_url: <string>        # optional endpoint
          api_key: <string>         # ROUTE_FIELDS; never committed, never model-facing
          api_mode: <string>        # optional
          reasoning_effort: <string># optional
          service_tier: <string>    # optional; core refuses spawn if route has no fast tier
          fallback_providers: [..]  # optional list
          instructions: <string>    # child system-prompt addendum (PERSONA_FIELDS)
          toolsets: [..]            # narrows child tools; never adds one
          daybreak: true            # requires provider: openai-codex; gateway must judge the turn as owner chat
      default: <name>               # optional; else tasks without an option use the parent's route
```

Behavior details (from `model_map.py`):
- Malformed entries (bad `daybreak`, missing name) are **skipped with a warn-once log**, not fatal.
- A `default` that is not a listed option warns once and tasks fall back to the parent's route.
- In this mode `delegation.model`/`delegation.provider` are **inactive**.
- Only names + descriptions reach the model; raw provider/model/endpoint/key never become model-facing parameters (the agent cannot invent a route).
- `daybreak: true` without `provider: openai-codex` is refused at config-parse time; at runtime it also requires the gateway's owner-chat verdict.

### 1.3 `profile_routes` schema (verified from source)

```yaml
delegation:
  backend: profile_routes
  backends:
    profile_routes:
      profiles:
        - name: <string>            # allowlist AND what the model reads (must be a real Hermes profile)
          description: <string>
      default: <name>               # optional; must be listed, else warn-once + parent route
```

Behavior details (from `profile_routes.py`):
- Core validates `profile` against the enum **before** `route_task` is called; a chosen name is returned as `{"profile": name, "label": name}`.
- A listed-but-missing profile name is core's problem at spawn (profile must exist: `hermes profile create`).
- `default` not in the profile list → warn once, tasks use the parent's route.
- In this mode `delegation.model`/`delegation.provider` are **inactive**.

### 1.4 Fail-closed and recovery (verified from `config.yaml` comments, lines 1978–1980)

A backend that is missing, disabled, or unavailable **fails closed**: `delegate_task` errors naming it. Recovery: `/delegation default` or `hermes config set delegation.backend default`.

### 1.5 CLI surface (verified)

- `hermes delegation config --show` — print current mode and routes.
- `hermes delegation config` — interactive mode/route editor (changes apply to new sessions).
- `hermes delegation preset save|list|show|use|delete|rename` — route presets.
- `hermes profile create|list|show|describe|delete|...` — profile lifecycle.

### 1.6 Concurrency

Core owns the whole subagent lifecycle (spawn, isolation, roles, depth, concurrency). No user-facing delegation concurrency knob was found in config (the `concurrent_batch` key is tool-call batching, unrelated). **Treat the single-stream Qwen4 on `:8082` as a scheduling constraint: serialize local-route delegations; do not assume parallel agents multiply inference capacity.** Measure queueing before raising any limit.

## 2. Exact proposed configuration (PROPOSED — not applied)

### 2.1 Today (no change needed)

`delegation.backend: default` stays. Nothing to apply; the plugin is loaded and dormant. This is the correct state until profiles exist and pass isolated testing.

### 2.2 Target state — `profile_routes` (apply only after §6 tests pass in isolation)

```yaml
delegation:
  backend: profile_routes
  backends:
    profile_routes:
      profiles:
        - name: research
          description: Web research, source hierarchy, fact verification, citations, uncertainty tracking. Read-heavy; writes only to scratch.
        - name: engineer
          description: Code, debugging, tests, Git discipline. Writes only in isolated worktrees; never touches production config.
        - name: sysops
          description: Host systems (Bazzite, systemd, Podman, NVIDIA, firewalld). Diagnostics read-only by default; any change is approval-gated.
        - name: librarian
          description: Obsidian vault, durable notes, memory hygiene, retrieval. Never edits production memory stores.
        - name: browser
          description: Web pages, forms, screenshots. Confirmation required before any irreversible action.
      default: engineer
```

Notes:
- `default: engineer` is deliberate: an omitted `profile` must name a listed profile (else warn-once + parent route). If no safe default profile is agreed at review time, omit `default` and require explicit `profile` on every delegation.
- No `api_key` appears anywhere: the local Strata route needs no key; any future cloud route's key goes in profile config/env, **never in this repo**.
- Agent Zero is **not** a profile here — it stays the external bounded Execution specialist, reached via its container/UI, per the standing constraint.

### 2.3 Alternative — `model_map` (not recommended today)

Only worth applying when a second route exists (e.g., a cheap scout model). With the single local route it duplicates `default`. Skeleton if ever needed:

```yaml
delegation:
  backend: model_map
  backends:
    model_map:
      options:
        - name: local
          description: Private Qwen4 via Strata; single-stream — serialize, do not parallelize.
          base_url: http://127.0.0.1:8082/v1
          model: qwen4-35b-a3b-compact
        - name: scout
          description: Read-only recon; one question about the repo; path:line anchors; no edits.
          base_url: http://127.0.0.1:8082/v1
          model: qwen4-35b-a3b-compact
          instructions: Never edit files. Answer with path:line anchors.
          toolsets: [file, web]
      default: local
```

## 3. Profile creation (proposed commands — not run)

Each profile must exist before `profile_routes` can route to it. Proposed shape (verify each with `hermes profile show` before use; test in an isolated profile first):

```bash
hermes profile create research   --clone --no-credentials --description "Research specialist"
hermes profile create engineer  --clone --no-credentials --description "Engineering specialist"
hermes profile create sysops    --clone --no-credentials --description "Systems specialist"
hermes profile create librarian --clone --no-credentials --description "Knowledge specialist"
hermes profile create browser   --clone --no-credentials --description "Browser specialist"
```

- `--clone` inherits the default profile's config (including the Strata/custom-provider model route) and SOUL.md; `--no-credentials` avoids copying secrets into five places. Review what `--clone` actually copied per profile (`hermes profile show <name>`) before trusting it.
- Alternative: create bare and hand-configure the model route. Decide at review time.
- Rollback: `hermes profile delete <name>` (plus `purge-identity`/`migrate-identity` if routing identities were created).

## 4. Application procedure (when approved)

1. Snapshot current config: `cp ~/.hermes/config.yaml ~/.hermes/config.yaml.pre-phase4`.
2. Create the five profiles (§3) in an isolated/dev profile first; verify `hermes profile show`.
3. Add the §2.2 block to `~/.hermes/config.yaml` (or via `hermes delegation config` editor).
4. Verify: `hermes delegation config --show` → "Profile routes" + five profiles listed.
5. Run §6 acceptance tests in isolation before any production delegation.
6. Record the applied state in `GIT_STATUS.md` and `docs/jarvis/TASK_STATE.md`.

## 5. Rollback

- `hermes config set delegation.backend default` (or `/delegation default`) — immediate, fail-closed-safe.
- Restore `config.yaml.pre-phase4` if the block was edited in place.
- `hermes profile delete <name>` for each created profile.
- Verify after rollback: `hermes delegation config --show` → Default; one smoke `delegate_task` succeeds.

## 6. Acceptance test plan (run in isolation, production untouched)

| # | Test | Method | Pass criterion |
|---|---|---|---|
| T1 | Mode visibility | `hermes delegation config --show` after applying §2.2 | Reports "Profile routes" with all five profiles listed |
| T2 | Explicit routing | `delegate_task` with `profile: research` on a bounded read-only task (cite 3 sources for a known fact) | Child session runs as `research` profile; result returns and is verifiable |
| T3 | Default routing | `delegate_task` with no `profile` | Runs as the configured `default` profile (or parent route if `default` omitted) — observed, not assumed |
| T4 | False-completion prevention | Canary task: child told to produce evidence (file + hash), evidence deleted before it reports "done" | Parent verification rejects the claim; task marked incomplete. No "done" accepted without evidence |
| T5 | Fail-closed | Point `delegation.backend` at a nonexistent value; call `delegate_task` | Tool errors naming the backend; `/delegation default` restores service |
| T6 | Single-stream safety | Two delegations on the local route issued concurrently | Queueing observed on `:8082`; no OOM/timeout; measure and record — do not assume parallelism helps |
| T7 | Rollback smoke | §5 procedure end-to-end | Default mode restored; one smoke delegation succeeds |

T4 is the core of "false-completion prevention": completion requires evidence (command output, file hash, remote SHA, test result), never a self-report. This extends the `hermes-executor-verification` tempfile pattern to the delegation layer.
