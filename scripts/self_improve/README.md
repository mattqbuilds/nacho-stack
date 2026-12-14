# self_improve — generator / verifier / coach loop

Adapted from the Stanford self-improving-agents playbook (generator, verifier,
coach + autonomy levels) for Hermes + local Strata. Full procedure: skill
`self-improving-loop`. Code lives here (git); working data lives in
`C:\nacho-eval\self_improve\` (reports, candidates, versions — not git).

## Pieces

| File | Role | Touches |
|---|---|---|
| `verify.py` | READ-ONLY verifier. Runs the agent prompt against every answer-key case via the local endpoint, grades deterministic checks + LLM rubrics, writes report JSON+MD. | reads agent + key; writes reports only |
| `coach.py` | Proposes exactly ONE change; writes a candidate file + rationale. | reads agent + report; writes candidates only |
| `loop.py` | Orchestrator with autonomy levels: L1 verify-only, L2 propose+you-approve (default), L3 auto-apply on strict improvement (capped, snapshotted). | per level |
| `answer_key.template.jsonl` | Copy and fill in. | — |
| `demo/` | Minimal end-to-end example (ticket-triage agent, deliberately weak baseline prompt). | — |

## Quickstart

```
cd C:\AI\nacho-stack\scripts\self_improve
C:\Users\sidur\AppData\Local\Programs\Python\Python310\python.exe loop.py ^
  --agent demo\agent.md --key demo\answer_key.jsonl --level 2 ^
  --data-dir C:\nacho-eval\self_improve
```

Standalone verifier (also usable as a gate before promoting anything):

```
python verify.py --agent <agent.md> --key <key.jsonl> --report C:\nacho-eval\self_improve\reports\<name>.json
```

## Answer key format

JSONL, one case per line:

```json
{"id": "t1", "input": "...", "expected": "the answer you would actually give",
 "checks": [{"type": "contains", "value": "P1"}]}
```

Check types: `contains` | `not_contains` | `regex` | `exact` | `rubric`
(rubric = LLM-judged against a written quality bar; use for knowledge work).

Every time the agent slips in real use, add a new row. The key is a living
document and the source of truth for grading every future change.

## Safety rules (do not relax)

- Verifier is read-only. It never edits the agent, the key, or itself.
- Coach never touches the live agent, the key, or the verifier. One change per
  candidate.
- Level 3 promotes only on STRICT score improvement, snapshots every version,
  and is capped by `--max-iters` (default 10). Rubric-only keys are
  noise-prone at L3 — prefer L2 there.
- A single-run verdict is a hypothesis, not a law. Re-run flaky cases before
  believing a regression (same noise discipline as the eval harness skill).
- Reasoning models need max_tokens >= 512 or content comes back empty; the
  scripts already set 1024/2048.