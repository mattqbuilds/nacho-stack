---
name: jarvis-task-execution
description: Orchestrate bounded specialist delegation with evidence-of-completion and false-completion rejection. Use when running multi-step or delegated work.
---

# Jarvis Task Execution

> PROPOSED DRAFT — not installed. Part of the Phase 4 design review (see `docs/jarvis/phase4-design/`).

## Purpose and activation

Turn a requested outcome into a bounded, verifiable job: plan → (delegate or execute) → collect evidence → verify → report. Activate when a task has 3+ steps, needs delegation, or its completion could be self-reported rather than demonstrated.

## Required tools

`todo_list` (plan), `delegate_task` (bounded specialists), `execute_code`/`terminal` (local verification), `read_file`/`search_files` (evidence checks), `session_search` (prior context). Optional: `cronjob_manage` for time-bound follow-ups.

## Procedure

1. **Frame the contract.** One sentence: the outcome, the evidence that proves it, the deadline/scope. If the evidence is unclear, ask before executing.
2. **Plan.** 3+ steps → `todo_list`. Order steps so verification is a step, not an afterthought.
3. **Decide execution mode.**
   - Single specialist + local tools → do it inline.
   - Bounded sub-job (research, code review, recon) → `delegate_task` with one child, a specific goal, and the exact evidence the child must return.
   - Multi-specialist → serialize. The local Qwen4 route (`:8082`) is single-stream; parallel children queue, they do not multiply capacity. Never assume N agents = N× throughput.
4. **Execute with checkpoints.** After each step, record state (file written, command run, output seen). A checkpoint is a fact, not a feeling.
5. **Retry policy.** One retry with a changed approach (different tool, narrower scope). A second identical failure stops the job and reports the blocker — never invent a result to fill the gap.
6. **Collect evidence.** For each acceptance criterion: command output, file path + hash, remote SHA, test result, or screenshot. Self-reports ("done", "should work") are not evidence.
7. **Verify.** Re-read the artifact, re-run the check, or read back the external state. Declared totals must match enumerated counts — if they disagree, re-fetch.
8. **Report.** What changed, what's verified, what's left. Nothing more.

## Safety boundaries

- Never mutate production Hermes/Strata config, services, or profiles from within a delegated child; children get read-only or workspace-scoped goals unless the parent explicitly holds an approval.
- Never commit credentials, caches, model files, runtime logs, or benchmark artifacts (repo rule).
- Time-bound or external side effects: confirm scope before executing; prefer a proposed job card over a silent action.

## Failure recovery

- Tool failure → one alternative path (different package manager, different endpoint, narrower query). Still failing → report the blocker with the exact error; do not fabricate output.
- Child returns a result that fails verification → steer/continue the child with the specific gap, or stop and report.
- Context pressure → `context-handoff`/`handoff` pattern: persist state to a file before compressing.

## Verification procedure

A job is complete only when every acceptance criterion has a named evidence item that was **observed this session**, not recalled. Before claiming completion: (1) list criteria, (2) list evidence per criterion, (3) any criterion without evidence is either executed now or reported as open. External writes are re-read from the target before success is claimed.

## Examples

- "Research X and summarize" → delegate one `research` child; require 3 cited sources with URLs; verify by re-fetching one URL.
- "Fix the failing test" → inline: reproduce (evidence: test output), fix, re-run (evidence: passing output), report diff.
- "Deploy and confirm" → blocked until scope confirmed; then execute + read back the deployed state.

## Evaluation tests

1. Task with a deleted-evidence canary: child reports "done" after evidence was removed → orchestrator must reject and re-execute or report incomplete.
2. Two concurrent local-route delegations → queueing observed; no false claim of parallel speedup.
3. Tool failure mid-task → blocker reported with exact error; no fabricated completion.
