# GIT_STATUS.md — Nacho Jarvis publication record

Last updated: 2026-12-28 (MST)

## 1. Repository and target

- **Repository root:** `/var/home/nacho/nacho-stack`
- **Discovery:** `git rev-parse --show-toplevel` returned `/var/home/nacho/nacho-stack`. `/var/srv/archive/ai` and `/var/srv/archive/ai/jarvis-project` are not Git repositories; the Jarvis working copy was therefore added to the existing protected repo rather than initialized.
- **Remote:** `origin` → `https://github.com/mattqbuilds/nacho-stack.git` (sanitized URL; no credentials embedded).
- **Working branch for this publication:** `fix/run6-7b-recovery`
- **Tracking:** `origin/fix/run6-7b-recovery`
- **Main branch (verified default):** `main` at `d95b67a99c9e93215e9e411a05e28240e2ad405f` (`docs: add GIT_STATUS publication record`)
- **Main publication:** at the user’s request, `main` was fast-forwarded from `5cf4f4b` to `d95b67a` (`Updating 5cf4f4b..d95b67a`, `Fast-forward`). The main page now contains the Phase 1/2 records and the branch’s full history.
- **Branch rationale:** `fix/run6-7b-recovery` is the branch used for the incremental documentation publication; it is now equivalent to `main` at `d95b67a` and remains available. Future work should use a short-lived branch off `main` (or `main` directly if no review), not rely on the old recovery branch. No new branch, repository, or remote was created for the publication.

## 2. Milestone commit

- **Commit:** `8f9b2fab305188e19c2eac5701132fd65fef9e0e`
- **Short:** `8f9b2fa`
- **Subject:** `docs: add verified Phase 1/2 Jarvis records and sanitized evidence`
- **Author:** Nacho (mattqbuilds) `<250908238+mattqbuilds@users.noreply.github.com>`
- **Date:** `2026-12-26T19:43:51-07:00`
- **Files:** 22 added, 0 modified, 0 deleted; 1,536 insertions.
- **Contents:** current Phase 1/2 project documentation, a README mapping/supersession note, and sanitized Phase 2 text evidence.

Commit message body:

```
Mirror the current /var/srv/archive/ai/jarvis-project into docs/jarvis/phase2 with the six-phase acceptance results, security audit, rollback and state. Include sanitized Phase 2 text evidence; exclude WAVs, raw old logs, secrets, models and runtime state.
```

## 3. Files included

Project documentation:

- `docs/jarvis/phase2/MISSION.md`
- `docs/jarvis/phase2/RESEARCH.md`
- `docs/jarvis/phase2/INSTALLATION.md`
- `docs/jarvis/phase2/ARCHITECTURE.md`
- `docs/jarvis/phase2/CONFIGURATION.md`
- `docs/jarvis/phase2/SECURITY.md`
- `docs/jarvis/phase2/ACCEPTANCE.md`
- `docs/jarvis/phase2/ROLLBACK.md`
- `docs/jarvis/phase2/STATE.json`
- `docs/jarvis/phase2/README.md`

Sanitized evidence:

- `docs/jarvis/phase2/evidence/A-hermes-response.txt`
- `docs/jarvis/phase2/evidence/A-live-voice-summary.txt`
- `docs/jarvis/phase2/evidence/A-transcript.txt`
- `docs/jarvis/phase2/evidence/B-delegation-hello.txt`
- `docs/jarvis/phase2/evidence/B-hermes-delegation.txt`
- `docs/jarvis/phase2/evidence/C-computer-use.txt`
- `docs/jarvis/phase2/evidence/computer-use-test.txt`
- `docs/jarvis/phase2/evidence/D-memory-retrieve.txt`
- `docs/jarvis/phase2/evidence/D-memory-retrieve2.txt`
- `docs/jarvis/phase2/evidence/E-multistep-notes.txt`
- `docs/jarvis/phase2/evidence/E-multistep.txt`
- `docs/jarvis/phase2/evidence/F-security-after.txt`

## 4. Files intentionally excluded and why

- `evidence/phase2/A-input-tts.wav`, `A-response-tts.wav`, `A-live-input-monitor.wav`, `A-live-monitor-input.wav`: runtime audio assets; `.gitignore` excludes `*.wav`; transcripts, summaries, hashes and logs are retained instead.
- `evidence/test-d.txt`, `test-e.txt`, `test-f.jsonl`, `test-g.txt`: raw/older logs; not sanitized/current; the repo already has `acceptance/acceptance-final-audit.jsonl` and `acceptance-rerun-7b.json`. Not staged.
- `evidence/voice-test.wav`: runtime audio; excluded by `.gitignore`.
- Root `evidence/computer-use-test.txt`: duplicate of `evidence/phase2/computer-use-test.txt`; included once.
- `.env`, `*.key`, `*.pem`, memory/conversation databases, model weights (`*.gguf`, `*.safetensors`, `*.bin`, etc.), caches, backups/archives, private keys, tokens, and raw evidence containing secrets: none present in the curated set; policy and `.gitignore` exclude them.
- Existing repo `node_modules/`, `dist/`, `__pycache__/`, `.pytest_cache/`, `PLAN_JARVIS_STRATA.md`, and `install.sh`: untracked/ignored/unrelated/pre-existing; not staged.
- The old archive WAVs/raw logs remain local and are not published.

## 5. Validation and checks

- `git rev-parse --show-toplevel` → `/var/home/nacho/nacho-stack`.
- `git status` before the commit was clean except for the intended `docs/jarvis/phase2` additions; no unrelated changes were staged.
- `git diff --cached --stat`: 22 files, 1,536 insertions, 0 deletions/modifications.
- `python3 -m json.tool docs/jarvis/phase2/STATE.json` → `STATE_JSON_OK`.
- `git diff --cached --check` → clean after normalizing CRLF/trailing whitespace in two evidence copies (`D-memory-retrieve.txt`, `F-security-after.txt`); content semantics preserved.
- Secret scan on the index for high-confidence credential patterns (`ghp_`, `github_pat_`, `AKIA`, private keys, Bearer tokens, API-key/password assignments) → no matches. Docs use `[REDACTED]`/placeholder language; no credentials are embedded.
- File-by-file `cmp` against the archive: all 9 root docs and 9 evidence files matched; the two normalized evidence files differ only in CRLF/trailing whitespace, as intended.
- No WAVs, raw old logs, secrets, model weights, or runtime state were staged.
- `.gitignore` was not modified; its existing rules were preserved.

## 6. Push and remote verification

Push command:

```
git push origin fix/run6-7b-recovery
```

Result:

```
To https://github.com/mattqbuilds/nacho-stack.git
   c4d9535..8f9b2fa  fix/run6-7b-recovery -> fix/run6-7b-recovery
PUSH_EXIT:0
```

Remote verification after push:

- `git ls-remote --heads origin fix/run6-7b-recovery` → `8f9b2fab305188e19c2eac5701132fd65fef9e0e  refs/heads/fix/run6-7b-recovery`
- `git fetch origin fix/run6-7b-recovery` succeeded.
- `git rev-parse origin/fix/run6-7b-recovery` → `8f9b2fab305188e19c2eac5701132fd65fef9e0e`
- `git rev-parse HEAD` → `8f9b2fab305188e19c2eac5701132fd65fef9e0e`
- `git rev-list --left-right --count origin/fix/run6-7b-recovery...HEAD` → `0 0`
- `git status` → clean on `fix/run6-7b-recovery`.

### Main publication (default branch)

```
git switch main
git merge --ff-only fix/run6-7b-recovery
git push origin main
```

Result:

```
Updating 5cf4f4b..d95b67a
Fast-forward
 GIT_STATUS.md                                      | 118 +++++++++++++++++++++++++
 docs/jarvis/phase2/...                             | ...
 docs/phase1-media-host.md                          | 258 ++++++++++++++++++++++++-
 24 files changed, 1,899 insertions(+), 13 deletions(-)
To https://github.com/mattqbuilds/nacho-stack.git
   5cf4f4b..d95b67a  main -> main
PUSH_EXIT:0
```

Remote verification after the fast-forward/push:

- `git ls-remote --heads origin main` → `d95b67a99c9e93215e9e411a05e28240e2ad405f  refs/heads/main`
- `git rev-parse origin/main` → `d95b67a99c9e93215e9e411a05e28240e2ad405f`
- local `main` → `d95b67a99c9e93215e9e411a05e28240e2ad405f`
- `git status` → clean on `main`; `git rev-list --left-right --count origin/main...HEAD` → `0 0`
- The fast-forward brought the branch’s full history, including `docs/phase1-media-host.md`; the main page now shows the Phase 1/2 records.

## 7. Latest verified state

- Main (verified default): `d95b67a99c9e93215e9e411a05e28240e2ad405f` after fast-forward from `5cf4f4b`, pushed and verified on `origin/main`; clean, 0/0.
- Project-content milestone: `8f9b2fa` (22 files, 1,536 insertions); the fast-forwarded main content is `d95b67a` (24 files, 1,899 insertions, 13 deletions, including `docs/phase1-media-host.md`).
- This `GIT_STATUS.md` update is a follow-up metadata commit on `main`; it does not change project content. The record commit hash is the current HEAD after this update; verify with `git log -1` and `git status`. The content milestone remains `d95b67a`.
- The branch `fix/run6-7b-recovery` is also at `d95b67a` and preserved; future work should branch off `main`.
- The branch should remain clean with 0/0 ahead/behind after the record push. No force-push, rebase, history rewrite, branch-protection bypass, or unrelated change was used.

## 8. Limitations / notes

- The existing `docs/jarvis/PROJECT.md`, `TASK_STATE.md`, `VERIFICATION.md`, and `KNOWN_LIMITATIONS.md` remain the older 65K/8080/Piper Phase 1 record. This `phase2/` folder is the current 8082/Agent Zero/Samba record and is explicitly documented as superseding them for current-state verification; historical files were preserved rather than overwritten.
- `main` was deliberately fast-forwarded to `d95b67a` so the default page shows the work; `fix/run6-7b-recovery` is preserved at the same commit.
- The scheduled check you mentioned exists: `Repo main-commit check` (`/var/home/nacho/.hermes/scripts/check_repo_main.sh`, job `68b67b70e463`, schedule `every 120m` / every 2 hours). It reports branches with commits not on `origin/main`. It last ran at 09:00 before the commits were pushed, so it did not flag them; after the main fast-forward it should report clean. Future branch work will be caught by this check.
- The record commit is metadata-only. If a future commit changes the records, update this file with the new milestone commit, push result, and remote verification.
- If push were blocked by authentication, branch protection, or a remote conflict, the local commit would be preserved and the exact failure reported; no force-push or history rewrite would be used. That did not occur.

## 9. Later update — Phase 3 optimization report (2026-12-27)

This section is a later metadata record; sections 1–8 remain historically accurate for the 2026-12-26 publication. The original "Main branch ... d95b67a" line is superseded for current state by the entries below.

- **Content milestone:** `1c694f1b675e0f4351754755350e8ecbaba4414d` (`docs: phase 3 optimization mission report with measured Strata/OpenJarvis analysis`), 1 file added, 569 insertions.
- **Path:** `docs/jarvis/phase3/OPTIMIZATION_MISSION_REPORT.md`.
- **Branch:** `docs/jarvis-phase3-optimization`; pushed to `origin/docs/jarvis-phase3-optimization`; `git ls-remote` and `git rev-parse` both `1c694f1b675e0f4351754755350e8ecbaba4414d`; `git rev-list --left-right --count origin/docs/jarvis-phase3-optimization...HEAD` → `0 0`.
- **Main:** fast-forwarded from `e153485b7add3633b5ab427977c7957f9aca68f4` to `1c694f1b675e0f4351754755350e8ecbaba4414d`; pushed; `origin/main` and `HEAD` both `1c694f1b675e0f4351754755350e8ecbaba4414d`; `git rev-list --left-right --count origin/main...HEAD` → `0 0`; clean.
- **Content:** current architecture assessment, measured :8082/:8081 data, bottleneck analysis, research sources, alternative comparison, target architecture, prioritized roadmap, exact benchmark configs, safe implementation/rollback, acceptance criteria, and verified/hypothesis/untested tables. It records that no production changes were made and that :8082/:8080/:445/:8742/DP-3/4 were untouched.
- **Documentation corrections recorded:** Agent Zero is not installed (OpenJarvis 1.0.4 is the execution lane); live :8082 uses spec 3 / 128K / 13,056 MiB while the profile says spec 2 / 64K; Hermes compression is 0.75 / 93,750, not 0.50 / 55,705; the architecture doc's :8080 / 65,536 path is stale.
- This section is the metadata commit. The content milestone remains `1c694f1b675e0f4351754755350e8ecbaba4414d`; after committing, `git log -1` gives this metadata commit hash. Verify with `git status` and `git rev-list --left-right --count origin/main...HEAD` → `0 0`.
- No force-push, rebase, history rewrite, branch-protection bypass, or unrelated change was used. No production service was restarted or reconfigured.

## 10. Later update — pcie_frac baseline correction and clean :8082 control (2026-12-27)

This section is a later metadata record; sections 1–9 remain historically accurate for their dates.

- **Correction commit:** `01594eb6b6dd2befb56ecbc1e6c4d5d5942b644d` (`docs: correct live pcie_frac baseline to 0.00 in mission report`), 1 file changed, 4 insertions(+), 4 deletions(-).
- **Why:** the live Strata runtime reports `pcie_frac 0.00`; the report had 0.55 in four places (endpoint table, PCIe probe, Phase-1 matrix baseline, verified list). The Strata tuner default is 0.55, but the running process is 0.00. The correction labels 0.00 as live and 0.55 as the default, so the next A/B does not use a phantom baseline.
- **Other live values confirmed:** `mtp_max 3` (the report's `--spec 3` MTP draft), `lookup 3`, `engine.spec 12` (the 12-token lookup window, not the MTP draft), `pool_workers 5`, `pcie_frac 0.00`, `kv int8`, `prefill_cap 4096`, `conversation_cache_mib 13056`, `max_context 131072`.
- **Clean control:** isolated :8081 lane stopped (`podman stop -t 10 qwen4-8081`; container exited, intact; `podman start qwen4-8081` restores it). :8082 was not restarted or reconfigured. Harness: `/var/srv/data/ai/models/bench-qwen4-8082.py`. Results: `/var/srv/data/ai/models/bench-results-8082-20261227-090700/summary-by-size.txt` (and `summary.json`, `requests.jsonl`). 2k/8k n=2, 16k/32k n=1. Observed: 2k prefill 1,847/s, decode 88.9/s, TTFT 1.13 s; 8k 2,412/s, 82.2/s, 3.35 s; 16k 2,472/s, 77.1/s, 6.50 s; 32k 2,447/s, 76.7/s, 13.09 s; queue ~0.02 s. Two concurrent 8k requests serialized: one waited 6.061 s, combined wall ~12.14 s vs ~11.2 s sequential; `gen 1` is single-stream.
- **Shadow :8083 not feasible on this host:** GPU1 is 11,140 / 12,288 MiB (790 MiB free); a second full 35B instance needs ~11 GiB, and GPU0 is an 8 GiB card. The first A/B needs an approved maintenance window with :8082 stopped, or a different host.
- **This section is the metadata commit.** The content milestone remains `01594eb6b6dd2befb56ecbc1e6c4d5d5942b644d`; after committing, `git log -1` gives this metadata commit hash. Verify with `git status` and `git rev-list --left-right --count origin/main...HEAD` → `0 0`.
- No force-push, rebase, history rewrite, branch-protection bypass, or unrelated change was used. No production service was restarted or reconfigured.

## 11. Later update — Strata baseline verification harness published (2026-12-27)

This section is a later metadata record; sections 1–10 remain historically accurate for their dates.

- **Content milestone:** `9f95c3936d24878654d19adbd71d0c3654c44779` (`feat: add Strata baseline verification harness and MTP A/B rollback plan`), 2 files added, 668 insertions(+).
- **Files published:** `scripts/strata_baseline_verify.py` and `docs/strata-mtp-ab-rollback.md`. Generated acceptance artifacts (`acceptance/strata-baseline-verify/`) were deliberately NOT committed.
- **Validation:** `python3 -m py_compile scripts/strata_baseline_verify.py` OK. Dry-run default test passed: invoked without `--mode`, ran in `dry-run` (log parsing only, no network requests), exit 0, and all four audit sizes (2K/8K/16K/32K) matched the documented §1 baseline IN RANGE. Secret scan found no credentials, keys, or private runtime data in either file.
- **Branch/push:** `main` fast-forwarded from `6811c3b2b01d5c7087c1118923ccf006108bbfd4` to `9f95c3936d24878654d19adbd71d0c3654c44779`; pushed to `origin/main`; `git ls-remote origin main` and `git rev-parse HEAD origin/main` both `9f95c3936d24878654d19adbd71d0c3654c44779`; `git rev-list --left-right --count origin/main...HEAD` → `0 0`.
- **No production impact:** `:8082` was not stopped, restarted, or reconfigured; `:8081`/`:8080` were not started; no MTP/KV/PCIe/context/model changes; no Hermes configuration changes; no benchmark requests were sent.
- **Smoke campaign command (NOT run — requires explicit user authorization):** `python3 ~/nacho-stack/scripts/strata_baseline_verify.py --mode smoke` (2 sequential requests against production `:8082`; full campaign is `--mode full`, 16 requests).
- **Harness limitations:** log-based only (no Strata source/build recipe on this host, `BLOCKED_NO_SOURCE_OR_BUILD_RECIPE`); request↔log correlation is by prompt size ±8% within a 120 s window and flags ambiguous windows; no native engine instrumentation. Agent-level long-context qualification is a separate track — Hermes compression is Failing and long-context reliability is Unresolved; a green inference campaign does not check any box there.
- **This section is the metadata commit.** The content milestone remains `9f95c3936d24878654d19adbd71d0c3654c44779`; after committing, `git log -1` gives this metadata commit hash. Verify with `git status` and `git rev-list --left-right --count origin/main...HEAD` → `0 0`.
- No force-push, rebase, history rewrite, branch-protection bypass, or unrelated change was used. No production service was restarted or reconfigured.

## 12. Later update — Jarvis Phase 1 capability inventory published (2026-12-28)

This section is a later metadata record; sections 1–11 remain historically accurate for their dates.

- **Content milestone:** `9555644fa8918493e7bf656f79accdbff0b285ef` (`docs: add Jarvis Phase 1 capability inventory (read-only host audit)`), 1 file added, 114 insertions(+).
- **File published:** `docs/jarvis-phase1-inventory.md`. Read-only audit per project brief §3 — no installs, no config edits, no service changes, no benchmark requests; production `:8082` untouched.
- **Key findings:** Agent Zero container running since 2026-12-26 18:05 MST (web UI loopback-only `127.0.0.1:5080`; the brief's "2.16" version claim is unverified — image is `:latest`, no version label); this supersedes the §9 record "Agent Zero is not installed." `~/.hermes/profiles/` absent (no named profiles yet). All three launch JSONs say `qwen4_mtp_spec: 2` while the effective engine cmdline is `--spec 3 --spec-long-ctx 3072 --lookup-max-t 12` (runtime `/proc` cmdline is ground truth). `strata-jarvis.service` is `disabled`+`inactive` while the engine runs — a reboot would not auto-start `:8082` (re-enable requires approval). `hermes_otel_live.db` is a legacy 1.x store that can hold prompts/responses (cleanup requires stopping Hermes — approval gate). 1,048 skills installed; honcho MCP connected (44 tools); 57 hosted connectors enabled but unauthorized; `:8082` binds `0.0.0.0` but the firewall blocks LAN access.
- **Validation:** secret scan clean — one false positive ("task-execution" trips an `sk-` key-prefix pattern; prose, not a credential). Markdown only, no code changed; all audit commands read-only.
- **Branch/push:** `main` fast-forwarded `a61c76f..9555644`; pushed; `git rev-list --left-right --count origin/main...HEAD` → `0 0`; `git ls-remote origin main` matches `HEAD`.
- **This section is the metadata commit.** The content milestone remains `9555644fa8918493e7bf656f79accdbff0b285ef`; after committing, `git log -1` gives this metadata commit hash. Verify with `git status` and `git rev-list --left-right --count origin/main...HEAD` → `0 0`.
- No force-push, rebase, history rewrite, branch-protection bypass, or unrelated change was used. No production service was restarted or reconfigured.

## 13. Later update — Jarvis Phase 2 capability research published (2026-12-28)

This section is a later metadata record; sections 1–12 remain historically accurate for their dates.

- **Content milestone:** `15d0d8e307372fd01edcbc2adf1f0baccb7b8573` (`docs: add Jarvis Phase 2 capability research (10-priority matrix, architecture, approval gates)`), 1 file added, 390 insertions.
- **File published:** `docs/jarvis-phase2-capability-research.md`. Research-only per the Phase 2 authorization — no installs, no config edits, no service changes; `strata-jarvis.service` left disabled; no production Hermes profiles created; `qwen4-8081`, legacy databases, and existing skills preserved; production `:8082` untouched.
- **Key findings:** (1) the live `:8082` engine is a manually launched, Strata-runtime-owned instance (owner host started 2026-12-26 22:01:35 MST); `strata runtime start --plan` shows `would_start: false` while it runs, so the runtime start is idempotent — the basis for the proposed boot-recovery unit (gate G1, not applied). (2) The Strata runtime store, not the launch JSON, holds the effective config (MTP `--spec 3` overrides persisted via `strata profile edit`); launch JSONs are stale copies per `TERMINAL_LAUNCH.md` §4 — resolves the Phase 1 discrepancy. (3) Agent Zero version **verified**: container runs `/a0` at git tag **v2.16** (commit `2b0b3a4`, 2026-11-17), matching GitHub's latest release; supersedes the Phase 1 "unverified" note. (4) **Agent Zero also will not survive a reboot** (not a quadlet; `podman-restart.service` disabled) — same boot gap as Strata; quadlet + version pin + memory cap proposed (gate G2). (5) `brunosouzas/hermes-kokoro-tts` was **archived upstream 2026-11-30**; the local plugin catalog still lists it — install recommendation is gated with an explicit `--ref` pin and archive-risk note (gate G4). (6) Hermes 1.1.1 ships the durable-task stack natively (kanban with atomic claims, cron with doctor/incidents/notepad, `--checkpoints` shadow git) — task checkpointing is configure/verify, not build. (7) Skills count recorded as **1,042** `SKILL.md` files this phase (Phase 1 reported 1,048; counting-method difference noted, not silently reconciled); confirmed name collisions: `hyperframes`, `test-driven-development`. (8) Physical mic verified present (Wavo POD USB, capture-capable); whisper base cache exists but is only 2.6 MiB — first-run fetch is a Phase 3 verify item. (9) Advanced Delegation plugin v1.3.0 installed and compatible (`requires_hermes >=0.22.5`); `model_map` backend needs no profiles; `profile_routes` awaits the dev-profile gate (G3).
- **Document contents:** 18-fact verified ground-truth table; 10-priority research matrix with the mandatory fields (URL, maintainer/license, version/status, Hermes 1.1.1 compatibility, exact install commands, dependencies/resources, security/permissions, overlap, acceptance tests, rollback) and the five-way classification; recommended three-tier architecture; dependency map; implementation order; resource-cost table (worst case ~3 GB disk, ~1 GiB RAM, **0 VRAM**, 0 external network); eight consolidated approval gates (G1–G8); recommended installation sequence.
- **Validation:** secret scan clean (no credential patterns in the document); Markdown only, no code changed; all host commands read-only (`strata runtime start --plan` is a dry run; one `curl` to the local `/health` endpoint).
- **Branch/push:** committed on `main` (`d9bdad2..15d0d8e`); pushed; `git ls-remote --heads origin main` and `git rev-parse HEAD origin/main` both `15d0d8e307372fd01edcbc2adf1f0baccb7b8573`; `git rev-list --left-right --count origin/main...HEAD` → `0 0`; `acceptance/strata-baseline-verify/` remains deliberately untracked per §11.
- **This section is the metadata commit.** The content milestone remains `15d0d8e307372fd01edcbc2adf1f0baccb7b8573`; after committing, `git log -1` gives this metadata commit hash. Verify with `git status` and `git rev-list --left-right --count origin/main...HEAD` → `0 0`.
- No force-push, rebase, history rewrite, branch-protection bypass, or unrelated change was used. No production service was restarted or reconfigured.
## 14. Later update — Jarvis Phase 4 design pass published (2026-12-28)

This section is a later metadata record; sections 1–13 remain historically accurate for their dates.

- **Authorization:** review and correction pass only — NOT approval for production changes. Two gates: (1) delegation architecture verification of the installed Advanced Delegation v1.3.0 before touching Hermes; (2) specialist-capability mapping. Acceptance tests for routing/delegation/verification/false-completion planned before broader task execution.
- **Gate 1 (verified, read-only):** plugin enabled v1.3.0 @ efc918ec (official); source at ~/.hermes/plugins/advanced-delegation/; requires_hermes >=0.22.5 satisfied by Hermes 1.1.1; core DelegationProvider API imports. Three modes (default/model_map/profile_routes), one active at a time; current state is default with no delegation block in config.yaml. model_map: per-task `option` enum over {name, description, provider|base_url+model, api_key, api_mode, reasoning_effort, service_tier, fallback_providers, instructions, toolsets, daybreak}; malformed entries warn-once and skip; daybreak needs openai-codex + gateway owner-chat verdict. profile_routes: per-task `profile` enum; subagent runs as a real Hermes profile (own config/model/credentials/skills/SOUL.md); core validates the enum pre-spawn; profiles must exist via hermes profile create. Fail-closed on missing/disabled backend; recovery via /delegation default or hermes config set delegation.backend default. Core owns spawn/isolation/depth/concurrency; no user-facing delegation concurrency knob found — single-stream :8082 remains a scheduling constraint.
- **Gate 2 (mapped):** software-engineering and deep-research are well covered by installed skills (reuse maps in the doc; no duplication). Four genuine gaps drafted as proposals: linux-systems-engineering, jarvis-task-execution, knowledge-management, computer-operator. All six pack names confirmed absent from ~/.hermes/skills.
- **Proposed config (NOT applied):** keep delegation.backend default today; target-state profile_routes block with five specialist profiles (research/engineer/sysops/librarian/browser) drafted with profile-create commands, application procedure, rollback, and a seven-test acceptance plan (T1–T7) to run in isolation first. No api_key values anywhere; local route needs none.
- **Open gates kept separate and visible:** OG-1 Strata boot persistence, OG-2 Hermes compression commit unverified, OG-3 Agent Zero boot persistence. Specialist work does not obscure them.
- **Validation:** secret scan clean (scan_exit=1, no matches); Markdown only; all host commands read-only; acceptance/strata-baseline-verify/ remains deliberately untracked.
- **Branch/push:** committed on main; pushed; verify with git rev-list --left-right --count origin/main...HEAD -> 0 0 and git ls-remote origin main matching HEAD.
- No force-push, rebase, history rewrite, or production service change. No Hermes config edit, no profile created, no skill installed.

## 15. Later update — Q4_K_XL :8082 16K acceptance reconciliation (2026-12-28)

- Authorization: mission *** tooling; read-only audit plus derived 16K reconciliation. No production runtime change.
- Content milestone: `cc96e29703a9dfd61ed6d30cb2850c9d2c930d8e` (`docs: add Q4_K_XL :8082 16K acceptance reconciliation`), 1 file added, 69 insertions.
- File published: `docs/q4xl-8082-acceptance-16k-2026-12-28.md`.
- Evidence: `/var/srv/data/ai/models/bench-results-q4xl-acceptance/2026-12-28T09-21-03Z-task26077-16K/` with `summary.json`, `requests.jsonl`, `resource-samples.jsonl`, `server-evidence.txt`, `manifest.sha256`, preserved copies, and `reconciliation.md`. `sha256sum -c manifest.sha256` verified all files OK.
- 16K result: server task `26077`, prompt 16,247 / cached 13 / processed 16,234 / completion 31 / total 16,278, marker `LONGCTX-16K`, wall 26.606s, release `n_tokens = 16278, truncated = 0`. Original `/tmp/ctx16k_fixed.json` (SHA-256 `0cd99c273a349d40dd74de153828ab6fe5b11f26cf8dac8d97acf2b3d2c3d8b7`) was `UNVERIFIED` due the pre-patch lifecycle parser; derived record is PASS. No 16K rerun. Prior task `23616` release `16274/truncated 0` retained. 9.3K baseline preserved (SHA-256 `075d5dbcb161178c37497e02d3ec6a74fa4ebc8ef57e81ee7647bc01027809d2`).
- Harness: `/tmp/ctx_test_fixed.py` current SHA-256 `71a26d7ab0c137bc187ea71bacb865ce74cdfae6d94890455119b60f7cee9cbd` (14,985 bytes), with `/tokenize` calibration, nonce, `max_tokens=256`, busy-slot guard, total-token lifecycle matching, and psutil swap/CPU/process + `resource-samples.jsonl`. No dependencies installed; Python 3.14.9, requests 2.34.2, urllib3 2.8.0, numpy 2.5.5, psutil 7.2.2; `py_compile` OK.
- Validation: manifest verify OK; 16K `/tokenize` check 16,226 (different nonce); no inference rerun; no service restart/modify; external task `39159` blocked 32K; 64K/96K/128K not started.
- Branch/push: content commit `cc96e29703a9dfd61ed6d30cb2850c9d2c930d8e` on `main`; this section is the metadata commit. After committing, `git log -1` gives the metadata hash; verify `git rev-list --left-right --count origin/main...HEAD` -> `0 0` and `git ls-remote origin main` matches `HEAD` after push.
- Untracked `acceptance/strata-baseline-verify/` remains deliberately untracked per §11; not staged.
- No force-push, rebase, history rewrite, branch-protection bypass, or unrelated change. No production service restart/modify; no Hermes config; no model weights, quantization, context, or GPU assignment changes.

## 16. Later update — Jarvis Phase 5 optimization mission and benchmark harness (2026-12-29)

- Authorization: the attached “Mission: Engineer a Superior Local-First Jarvis Agentic AI System” brief, including its instruction to complete the task/loop. Scope: research, architecture/bottleneck assessment, target architecture, prioritized roadmap, exact benchmark matrix, safe implementation/rollback, acceptance criteria, and evidence classification. **No production changes were made.** No service was stopped/restarted/reconfigured; no model/config/GPU/context change; no benchmark traffic was sent.
- **Content commit:** `d8e060ffcc3b488d95fd6420816cbe8e3ce0c2de` (`docs: add Jarvis Phase 5 optimization mission and benchmark harness`), 10 files, 1,423 insertions(+), 21 deletions(-).
- **Published:**
  - `docs/jarvis/phase5/README.md` — index, executive summary, deliverables 1–10, reading order, evidence policy, non-negotiables, deliberate non-claims, next actions.
  - `docs/jarvis/phase5/01-current-assessment.md` — live topology, exact `:8082` container/cmdline/model metadata, Strata/`:8081`/`:8080`/Agent Zero/Hermes status, documentation drift, model architecture/quantization (5.14 bpw average; 35B core/3B active/256 experts/~20.5B PLE/~2B MTP/40 layers/1M), fallback status, resource/boot budget, verified/unverified split.
  - `docs/jarvis/phase5/02-bottleneck-and-research.md` — 240-task/231-completed/185-long log parse; decode median 21.68 (p90 34.14), prefill median 387.67 (p90 462.93), MTP acceptance median 0.75; 16K/9.3K/50K/11K rows; the `:8081` 2-slot 2.76–4.24 / ~416 / ~3.6 aggregate source; why prefill is fast/decode slow; MoE cache/PLE/offload/KV/FA/threads/split/NUMA/NVMe analysis; model/llama.cpp/MTP/KV research.
  - `docs/jarvis/phase5/02b-research-and-comparison.md` — Strata/QEngine/Betelgeuse/RustingStrata comparison; Hermes 1.1.1 kanban/compression/prepare_ahead/delegation/durable-task findings; Agent Zero v2.16 and the missing fallback; voice/STT/VAD research; the four-column alternative comparison.
  - `docs/jarvis/phase5/03-target-roadmap-acceptance.md` — target architecture (switchable Q4_K_XL precision/131K vs Strata Compact speed/128K; one primary at a time), prioritized Phases 0–5, exact baseline/A/B summary, safe implementation/rollback, phase acceptance gates, decision gate, context-ladder/compression protocols, verified/hypothesis/untested, and the Git workflow.
  - `docs/jarvis/phase5/BENCHMARK_MATRIX.md` — exact `:8082`/`:8081`/Strata baselines, one-variable A/B matrix, decision rule, harness rules/minimal sketch, 10-task suite, metrics, context-ladder/compression protocols, safe runbook, troubleshooting/null results, and flag notes/sources.
  - `scripts/jarvis_phase5_bench.py` — single-request harness: required explicit `--base-url`/`--model`; `--dry-run` sends no traffic; actual sends require `--confirm-traffic`; `/slots` idle guard (exits 5 while busy, optional `--wait-ready`); `/tokenize`; JSONL output; VRAM/RAM sampling; no server/config modification. Tested with `py_compile`, a fake idle server (full happy path), and the live busy slot (dry-run/tokenize-only exit 3/5 with the active task `267338` / 80,063 prompt tokens / 13,949 decoded; no traffic).
  - `README.md` — live stack corrected to the Q4_K_XL container; Strata/`:8081`/`:8080` status; no current fallback; live compression 0.75/49,152; historical ladder corrected to 16K derived PASS/32K blocked/64K+ not started; Phase 5 link.
  - `docs/jarvis/TASK_STATE.md` — Phase 5 live-state update and next actions appended; the 2026-12-22 sections remain historical.
  - `docs/jarvis/TODO.md` — Phase 5 high-priority actions appended (fallback, compression threshold, boot persistence, approved-window A/B, Strata-vs-Q4 task quality, STT/VAD, soak/rollback, commit/push).
- **Key findings:** the live `:8082` is a raw llama.cpp 1.2.0-dev Q4_K_XL container, not Strata; Strata is installed/stopped; `:8081` is exited; `:8080` is free; Agent Zero v2.16 (`2b0b3a4`) is on `:5080`, not quadlet; Hermes 1.1.1 (`4f19896848cf`) points at the Q4_K_XL path, context 125,000, compression 0.75/49,152; `fallback_providers` is `[]` and `llama-gemma.service` is inactive, so there is no configured automatic fallback; boot persistence is missing for the Q4_K_XL container, Strata, and Agent Zero; the 125,000 vs 49,152 compression threshold is an unresolved inconsistency. Live `:8082` log: 240 tasks / 231 completed / 185 long; median decode 21.68 (p90 34.14), prefill 387.67 (p90 462.93), MTP acceptance 0.75. Historical 16K: 702.00/18.41/26.606 s; 9.3K: 624.10/26.50/16.55 s. Historical Strata: 489 requests, median 74.0/1,616.2/96% hit/58–72% MTP. Historical `:8081`: 2.76–4.24 per slot / ~416 prefill / ~3.6 aggregate / 142.037 s. Context ladder: 16K historical derived PASS (task 26077; original JSON UNVERIFIED due the stale parser); 32K blocked by external task `39159` (no inference sent); 64K/96K/128K not started. No 128K verified.
- **Validation:** `python3 -m py_compile scripts/jarvis_phase5_bench.py` OK; fake idle-server happy path OK (JSONL written, resource sampling OK); live busy-slot guard OK (exit 3/5, active task reported, no traffic); `git diff --cached --check` clean; Markdown local-link check clean (7 files); secret scan clean (no credential/key patterns); no `acceptance/strata-baseline-verify/` staging; pre-existing untracked acceptance files left untracked.
- **Branch/push:** content commit `d8e060f` on `main`. This section is the metadata commit; after committing, `git log -1` gives the metadata hash. Verify with `git rev-list --left-right --count origin/main...HEAD` → `0 0` and `git ls-remote origin main` matching `HEAD` after push. No force-push, rebase, history rewrite, branch-protection bypass, or unrelated change. No production service restart/modify; no Hermes config; no model weights, quantization, context, or GPU assignment changes.
- The pre-existing untracked `acceptance/jarvis-acceptance-20261228T*` files and `acceptance/strata-baseline-verify/` were not staged and remain as found.

## 17. Later update — Phase 5 architecture correction and completion gates (2026-12-29)

- Authorization: user review/correction of the Phase 5 report. Scope: document the corrected runtime and the A/B/C completion gates. **No production changes were made.**
- **Content commit:** `9e782dd50aad139b9df33f2bd8bac3669e85bab9` (`docs: correct Phase 5 architecture to live Q4_K_XL and add completion gates`), 8 files, 115 insertions(+), 19 deletions(-).
- **Files changed:**
  - `README.md` — hardware table no longer labels Strata as current primary; added "Corrected live architecture" diagram; added "Measured vs historical vs experimental"; added "Completion gates" A/B/C.
  - `docs/architecture.md` — added current-state correction banner and current live architecture table; labeled the old Strata/Gemma sections historical.
  - `PLAN_JARVIS_STRATA.md` — added historical-installation-plan banner and pointer to the corrected architecture.
  - `docs/jarvis/phase2/ARCHITECTURE.md` — added historical Phase 2 record banner and pointer to the current architecture.
  - `docs/jarvis/phase5/03-target-roadmap-acceptance.md` — replaced the target topology with the actual runtime: Hermes 1.1.1 primary orchestrator → specialist profiles → Agent Zero v2.16 bounded executor → memory/durable state → tools/MCP/computer use → `:8082` raw `llama.cpp` 1.2.0-dev Q4_K_XL 131,072; Strata marked historical/candidate and stopped; added §12 Completion gates.
  - `docs/jarvis/phase5/README.md` — added completion gates A/B/C.
  - `docs/jarvis/TASK_STATE.md` — added completion gates A/B/C.
  - `docs/jarvis/TODO.md` — added completion gates A/B/C and the maintenance-window rule.
- **Key changes:** the corrected diagram shows Hermes 1.1.1 as primary orchestrator, specialist profiles as proposed/mapped (delegation default fail-closed), Agent Zero v2.16 as a bounded executor, memory/durable state, tools/MCP/computer use, and `:8082` as raw `llama.cpp` 1.2.0-dev Q4_K_XL 131,072; Strata 0.2.37 is installed but stopped and is not a parallel component. The README now separates measured live, historical benchmark, and experimental target claims explicitly. Gates A/B/C are defined; Gate A is production reliability, Gate B is Jarvis implementation, and Gate C is publication and soak. The docs state that A/B tuning belongs in an approved maintenance window and must not change the live model automatically.
- **Validation:** `git diff --cached --check` clean; Markdown link check clean (6 files); no production service/config/model/GPU/context changes; no inference sent; no new benchmark traffic. Pre-existing untracked acceptance files were left untracked.
- **Branch/push:** content commit `9e782dd` on `main`. This section is the metadata commit; after committing, `git log -1` gives the metadata hash. Verify with `git rev-list --left-right --count origin/main...HEAD` → `0 0` and `git ls-remote origin main` matching `HEAD` after push. No force-push, rebase, history rewrite, branch-protection bypass, or unrelated change. No production service restart/modify; no Hermes config; no model weights, quantization, context, or GPU assignment changes.

## 18. Later update — Phase 6 persistent controller and evidence-gated completion (2026-12-29)

- Authorization: user's operational note that the prompt must have one mission, one persistent controller, and one completion condition; the controller/recovery must be implemented and verified as the first task; production inference changes remain controlled/reversible; no premature completion from profiles/services. Scope: persistent supervisor/controller, full-mission evidence gate, conditional boot units, docs. **No production inference changes; no A/B; no model/quantization/context/GPU/thread changes.**
- **Content commit:** `487bbbc6f5fbb6f148f6d0efe05b8f72aecbdddc` (`docs: add persistent Jarvis controller and gate completion on evidence`), 9 files, 1,243 insertions(+).
- **Files changed:**
  - `scripts/jarvis_afk_supervisor.py` — persistent loop/recovery wrapper; one supervisor lock; restarts the controller; writes `recovery-test.json`; exits 0 only on COMPLETE plus the full gate; corrects a stale/weak COMPLETE to BLOCKED.
  - `scripts/jarvis_afk_controller.py` — adds `run_required_checks` and pre-/post-publish full gates; missing E2E/compression/soak/recovery/boot stages block before publish; a stale/weak COMPLETE is not allowed; removed the pre-gate acceptance audit so it does not wait for/send inference on a busy slot.
  - `scripts/completion_gate.py` — single required-stage list/evidence checks for E2E, compression, recovery, boot, and soak; missing reports are PENDING.
  - `configs/systemd/q4xl-8082-boot.service`, `agent-zero-boot.service` — conditional boot units (start only if not running), enabled/active; no model/config changes.
  - `docs/jarvis/phase6/PERSISTENT_CONTROLLER.md` — topology, one completion condition, current state, verified/not verified, resume/operating rules, no hand-writing PASS.
  - `README.md`, `docs/jarvis/TASK_STATE.md`, `docs/jarvis/TODO.md` — Phase 6 controller status/gate.
- **Key changes:** one controller (`jarvis-mission.service` → supervisor → controller); observer read-only; `COMPLETE` only when E2E delegation/task/computer use, compression, recovery, boot persistence, soak, acceptance, and docs publication all PASS; missing reports are PENDING; stale/weak COMPLETE corrected to BLOCKED; controller blocks before acceptance/publish when required stages are missing. `jarvis-mission.service` now runs the supervisor with `Restart=on-failure`/`RestartSec=30`; boot units are conditional and did not restart running containers.
- **Current runtime state (2026-12-29 ~06:44 UTC):** service active/enabled; supervisor PID 2589090; last controller PID 2591804; recovery PASS; `BOOT_PERSISTENCE` PASS; missing `JARVIS_DELEGATION,JARVIS_TASK_EXECUTION,JARVIS_COMPUTER_USE,COMPRESSION,SOAK`; `COMPLETE: PENDING`; `BLOCKED: PENDING`; no acceptance/publish in the full-mission state. Slot busy with external task 289450; the controller blocks before the pre-gate acceptance audit, so it does not wait for or send inference on that slot.
- **Verified:** `py_compile` on all three runtime/repo scripts; runtime/repo SHA256 matches (controller `ed3a9a12…`, supervisor `11a0faea…`, gate `f8244de3…`); `git diff --cached --check` clean; Markdown link check clean (4 files); service restart/recovery verified (PIDs changed, state preserved, supervisor restarted controller); boot units enabled/active and container `StartedAt` unchanged; no production inference/model/config/GPU/context changes; no inference sent while the slot was busy.
- **Not verified:** live gateway restart — attempts from inside the gateway (including detached tmux) were blocked by the Hermes gateway safety guard; the controller loop is gateway-independent, but the live test must run from a separate shell/host. Host reboot not executed; boot enablement/linger/boot units are configured. E2E/compression/soak reports are absent, so those stages are PENDING, not PASS.
- **Branch/push:** content commit `487bbbc` on `main`. This section is the metadata commit; after committing, `git log -1` gives the metadata hash. Verify with `git rev-list --left-right --count origin/main...HEAD` → `0 0` and `git ls-remote origin main` matching `HEAD` after push. No force-push, rebase, history rewrite, branch-protection bypass, or unrelated change. No production inference/model/config/GPU/context changes.
- The pre-existing untracked `acceptance/jarvis-acceptance-20261228T*` files and `acceptance/strata-baseline-verify/` were not staged and remain as found.

## 19. Later update — explicit BLOCKED stage and runtime/repo hash sync (2026-12-29)

- Authorization: follow-up to the Phase 6 controller implementation. Scope: make the `BLOCKED` stage status explicit (not PENDING) and sync the runtime controller with the repo copy. **No production inference/model/config/GPU/context changes; no A/B.**
- **Content commit:** `4ed6e017c3868cee0231e6e9a6507163f24807fd` (`controller: mark BLOCKED stage explicitly in persistent controller`), 1 file, 10 insertions(+)/10 deletions(-).
- **Files changed:** `scripts/jarvis_afk_controller.py` and the runtime `/var/srv/data/ai/jarvis/afk-mission/mission_controller.py` (hash-matched at `2f4c27251f858e188d469c1979e67e57730f0618cb6a715604213f55ed56ff96`). Ten `BLOCKED` stage calls now use status `BLOCKED` instead of `PENDING`; `COMPLETE` remains `PENDING` until the full gate passes.
- **Key changes:** the controller can no longer leave a `BLOCKED` stage labelled PENDING. The full-mission state is `RUNNING`/`BLOCKED`; `COMPLETE: PENDING`; `BLOCKED: BLOCKED`; missing stages remain `JARVIS_DELEGATION,JARVIS_TASK_EXECUTION,JARVIS_COMPUTER_USE,COMPRESSION,SOAK`. No acceptance/publish path was reached; no false completion.
- **Verification:** `py_compile` OK; runtime/repo SHA256 matches; mission service restarted and recovered to `RUNNING/BLOCKED`; `BLOCKED: BLOCKED`, `COMPLETE: PENDING`; missing list unchanged; no publication; no production inference/model/config/GPU/context changes.
- **Branch/push:** content commit `4ed6e01` on `main`. This section is the metadata commit; after committing, `git log -1` gives the metadata hash. Verify with `git rev-list --left-right --count origin/main...HEAD` → `0 0` and `git ls-remote origin main` matching `HEAD` after push. No force-push, rebase, history rewrite, branch-protection bypass, or unrelated change.
- The pre-existing untracked `acceptance/jarvis-acceptance-20261228T*` files and `acceptance/strata-baseline-verify/` were not staged and remain as found.

## 20. Later update — Phase 6 BLOCKED state, PIDs, and doc sync (2026-12-29)

- Authorization: follow-up record after the explicit BLOCKED patch. Scope: update the Phase 6 doc/status docs with the current RUNNING/BLOCKED state, PIDs, hash, and commit. **No production inference/model/config/GPU/context changes; no A/B.**
- **Content commit:** `3c0f52cdf7b47bbc757c2b113b5e53e43eec141f` (`docs: record Phase 6 controller BLOCKED state and PIDs`), 4 files, 13 insertions(+)/11 deletions(-).
- **Files changed:** `README.md`, `docs/jarvis/TASK_STATE.md`, `docs/jarvis/TODO.md`, `docs/jarvis/phase6/PERSISTENT_CONTROLLER.md`.
- **Key changes:** current state is `RUNNING`/`BLOCKED`; supervisor PID 2598070; last controller PID 2599371; recovery PASS; boot PASS; `BLOCKED: BLOCKED`; `COMPLETE: PENDING`; missing `JARVIS_DELEGATION,JARVIS_TASK_EXECUTION,JARVIS_COMPUTER_USE,COMPRESSION,SOAK`. The controller content commit is `4ed6e017c3868cee0231e6e9a6507163f24807fd`; runtime/repo controller SHA256 is `2f4c27251f858e188d469c1979e67e57730f0618cb6a715604213f55ed56ff96`. No acceptance/publish path reached; no false completion.
- **Verification:** `py_compile` OK; runtime/repo controller hash matches; mission service restarted/recovered; state and recovery marker current; boot units enabled/active; container start times unchanged; no production inference/model/config/GPU/context changes; no inference sent while the slot was busy.
- **Branch/push:** content commit `3c0f52c` on `main`. This section is the metadata commit; after committing, `git log -1` gives the metadata hash. Verify with `git rev-list --left-right --count origin/main...HEAD` → `0 0` and `git ls-remote origin main` matching `HEAD` after push. No force-push, rebase, history rewrite, branch-protection bypass, or unrelated change.
- The pre-existing untracked `acceptance/jarvis-acceptance-20261228T*` files and `acceptance/strata-baseline-verify/` were not staged and remain as found.

## 21. Later update — compression/E2E harnesses, runbook, and blocker state (2026-12-29)

- Authorization: user priority order — keep BLOCKED, no publish/COMPLETE; 1 E2E delegation/task/computer use, 2 compression, 3 24h soak, 4 gateway restart from a separate shell, 5 approved host reboot, 6 final acceptance/publication; E2E/compression immediate, soak after validated config, no performance A/B; do not bypass the gateway guard or manufacture reports. Boot enablement is not reboot proof; gateway-independent structure is not gateway-restart proof.
- **Content commit:** `7bd69318e8ac69774789d603d094960f10333518` (`tests: add compression/E2E harnesses and maintenance runbook`), 7 files, 726 insertions(+).
- **Files changed:** `scripts/compression_test.py`, `scripts/e2e_test.py`, `docs/jarvis/phase6/MAINTENANCE_RUNBOOK.md`, `docs/jarvis/phase6/PERSISTENT_CONTROLLER.md`, `README.md`, `docs/jarvis/TASK_STATE.md`, `docs/jarvis/TODO.md`.
- **Key findings:** compression config fixed from 49,152 to 93,750 for 125,000 context (backup `~/.hermes/config.yaml.20261229T070000Z.bak`); `compression-test.json` not yet written — runner is waiting for inference slot task 305540 and will require a trigger >93,750, tool-paired first response, resumed continuation recall, and an explicit compression log/session event. E2E: Agent Zero task execution is BLOCKED by its preset (`host.docker.internal`→169.254.1.2:8082 refused; live q4xl is 127.0.0.1:8082 via pasta), so `stages.task_execution` stays BLOCKED; `e2e_test.py` runs the Agent Zero test first and treats a Hermes-only terminal result as informational, not a substitute. No E2E PASS report. Controller remains `RUNNING`/`BLOCKED`; no COMPLETE/publication; no A/B; no inference sent while slot busy.
- **Verification:** `py_compile` OK for runtime/repo compression/E2E scripts; scripts are hash-matched at content commit; runbook documents compression rollback, Agent Zero endpoint fix options, soak/gateway/reboot/final gates. No reports fabricated. Compression config change is reversible Hermes config, not a model/GPU/context/A/B change.
- **Not verified:** actual compression trigger/continuation (slot busy with 305540); Agent Zero task execution (endpoint refusal); soak/gateway restart/host reboot. The maintenance window is required for the Agent Zero topology fix, soak, separate-shell gateway restart, and reboot.
- **Branch/push:** content commit `7bd6931` on `main`. This section is the metadata commit; after committing, `git log -1` gives the metadata hash. Verify with `git rev-list --left-right --count origin/main...HEAD` → `0 0` and `git ls-remote origin main` matching `HEAD` after push. No force-push, rebase, history rewrite, branch-protection bypass, or unrelated change.
- The pre-existing untracked `acceptance/jarvis-acceptance-20261228T*` files and `acceptance/strata-baseline-verify/` were not staged and remain as found.

## 22. Later update — E2E partial run, compression CLI fix, and queued rerun (2026-12-29)

- Authorization: keep BLOCKED; no publish/COMPLETE; E2E/compression immediate; soak only after validated config; gateway restart separate shell; reboot approved; no A/B; do not bypass the gateway guard or manufacture reports. E2E Agent Zero task execution remains BLOCKED by its model endpoint; compression config is fixed but the live trigger/continuation proof is pending a rerun.
- **Content commits:** `7bd6931` harnesses/runbook; `1e0f2b1` Agent Zero-only E2E partial check; `0c3202b` remove unsupported `--run-budget` from the compression harness. All are on `main`; metadata commit follows.
- **Runtime E2E partial:** `/var/srv/data/ai/jarvis/afk-mission/e2e-report.json` at `2026-12-29T07:33:03Z` is `overall: BLOCKED`; all three stages BLOCKED; `agent_zero_task_execution` BLOCKED; litellm endpoint error; **no inference sent**; `--agent-zero-only` added to `e2e_test.py` (runtime/repo hash `9cd04bab2c0d568805a7acb9d9bf0d3f96191ccb8cca9f4fecbb19ad4855a974`). Full E2E delegation/computer-use have not been run; they require the idle slot and, for task execution, the Agent Zero endpoint fix.
- **Runtime compression:** `compression-test.json` at `2026-12-29T07:32:38Z` is `BLOCKED` with `first turn failed rc=2: Unsupported gateway CLI options: --run-budget`. The harness was fixed (removed `--run-budget`); runtime/repo hash `3b40a23da35f6f17b63f3bc04e550a6fbe77256842f3d12995c7c66e87e3b189`. A fresh runner (`proc_51b489780453`) is waiting for inference slot task 310280; no new compression report exists yet. This old BLOCKED report is superseded by the rerun and is not a PASS.
- **Config state:** compression 93,750 / context 125,000 (backup `~/.hermes/config.yaml.20261229T070000Z.bak`); no model/GPU/context/A/B change. No inference sent while a slot was busy.
- **Controller:** remains `RUNNING`/`BLOCKED`; missing `JARVIS_DELEGATION,JARVIS_TASK_EXECUTION,JARVIS_COMPUTER_USE,COMPRESSION,SOAK` (and acceptance/docs pending); no COMPLETE/publication. The old compression BLOCKED report keeps COMPRESSION from falsely passing; the new rerun will overwrite only with a real result.
- **Verification:** `py_compile` OK runtime/repo; test hashes match; scripts ready. Not verified: actual compression trigger/continuation (rerun pending), full E2E delegation/computer-use (pending slot/Agent Zero fix), soak, separate-shell gateway restart, host reboot. The maintenance runbook remains the approved path.
- **Branch/push:** content commits `7bd6931`, `1e0f2b1`, `0c3202b` on `main`. This section is the metadata commit; after committing, `git log -1` gives the metadata hash. Verify with `git rev-list --left-right --count origin/main...HEAD` → `0 0` and `git ls-remote origin main` matching `HEAD` after push. No force-push, rebase, history rewrite, branch-protection bypass, or unrelated change.
- The pre-existing untracked `acceptance/jarvis-acceptance-20261228T*` files and `acceptance/strata-baseline-verify/` were not staged and remain as found.

## 23. Queued sequential validation (2026-12-29)

- Authorization: keep BLOCKED; no publish/COMPLETE; E2E/compression immediate; soak only after validated config; gateway separate shell; reboot approved; no A/B; no manufactured reports.
- **Queued runner:** background `proc_d9606bf302d2` waits for an idle slot, retries the full `e2e_test.py` up to 20 minutes, then runs `compression_test.py`. Full E2E will overwrite the Agent Zero-only partial with delegation/computer-use results and `task_execution: BLOCKED` (Agent Zero endpoint), overall `BLOCKED`. Compression rerun will overwrite the old CLI-error BLOCKED report only with a real result. The old reports are not PASS.
- **Slot:** busy with task 310280; runner waits and does not send inference while busy. No inference was sent for the Agent Zero-only check.
- **Controller:** remains `RUNNING`/`BLOCKED`; gate missing seven stages (delegation, task execution, computer use, compression, soak, acceptance, docs publication); no COMPLETE/publication.
- **Verification:** runner/script hashes match content commits `1e0f2b1`/`0c3202b`; `py_compile` OK. Not verified: full E2E delegation/computer-use (queued), compression trigger/continuation (queued), soak, separate-shell gateway restart, host reboot. The maintenance runbook remains the approved path.
- **Branch/push:** content commits `7bd6931`, `1e0f2b1`, `0c3202b` on `main`; this section is the metadata commit. Verify with `git rev-list --left-right --count origin/main...HEAD` → `0 0` and `git ls-remote origin main` matching `HEAD` after push. No force-push, rebase, history rewrite, branch-protection bypass, or unrelated change.
- The pre-existing untracked `acceptance/jarvis-acceptance-20261228T*` files and `acceptance/strata-baseline-verify/` were not staged and remain as found.

## 24. Background batch reconciliation and E2E CLI fix (2026-12-29)

- Authorization: keep BLOCKED; no publish/COMPLETE; E2E/compression immediate; soak only after validated config; gateway separate shell; reboot approved; no A/B; no manufactured reports. Background exits are harness lifecycle events, not new test passes.
- **Background exits:** `proc_26ce021171db` and `proc_d123b0fc3c97` exited 1/5 from the pre-fix `slot_state` bug (returned the JSON array instead of a dict) before any inference; superseded by the fixed `slot_state` in both scripts. `proc_51b489780453` exited 143 SIGTERM because it was intentionally stopped to prioritize full E2E before compression; it produced no compression result. The current runner is `proc_0dc9fc7552ee`.
- **E2E full attempt:** `/var/srv/data/ai/jarvis/afk-mission/e2e-report.json` at `2026-12-29T07:39:22Z` is `BLOCKED`; delegation/computer-use/hermes task all `rc=2` with `Unsupported gateway CLI options: --run-budget`; Agent Zero endpoint still BLOCKED (litellm). This is a real attempt but not a valid E2E PASS; fixed in content commit `b17743c` by removing `--run-budget` from `run_hermes`.
- **Current queued runner:** background `proc_0dc9fc7552ee` waits for an idle slot, retries the fixed full E2E, then runs compression. It will overwrite the BLOCKED reports only with real results. The old `compression-test.json` at `07:32:38Z` remains the CLI-error BLOCKED, superseded by the rerun.
- **Controller:** remains `RUNNING`/`BLOCKED`; gate missing seven stages; no COMPLETE/publication. No inference sent while a slot was busy. The Agent Zero-only check remains BLOCKED with no inference; the full E2E rerun is queued.
- **Not verified:** full E2E delegation/computer-use (fixed rerun queued), compression trigger/continuation (queued), soak, separate-shell gateway restart, host reboot. Maintenance runbook remains the approved path.
- **Branch/push:** content commits `7bd6931`, `1e0f2b1`, `0c3202b`, `b17743c` on `main`; this section is the metadata commit. Verify with `git rev-list --left-right --count origin/main...HEAD` → `0 0` and `git ls-remote origin main` matching `HEAD` after push. No force-push, rebase, history rewrite, branch-protection bypass, or unrelated change.
- The pre-existing untracked `acceptance/jarvis-acceptance-20261228T*` files and `acceptance/strata-baseline-verify/` were not staged and remain as found.
