#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""loop.py — orchestrates the self-improving loop: verify -> coach -> approve/apply.

Levels of autonomy (pick per task, not per mood):
  1  verify only. You spot the problem, describe the improvement yourself.
  2  verify -> coach -> STOP. A candidate + rationale is written for your
     approval. Nothing is auto-applied. This is the recommended default.
  3  verify -> coach -> auto-apply, but ONLY when the candidate strictly
     improves the verifier score. Every promoted version is snapshotted to
     versions/. Hard iteration cap (--max-iters, default 10). Suitable mainly
     for keys with deterministic pass/fail checks; rubric-only keys are
     noise-prone.

Hard rules inherited from the playbook:
  - the verifier is read-only (verify.py never edits the agent or the key)
  - the coach never touches the live agent, the key, or the verifier
  - one change per candidate
  - the answer key is the source of truth; every new failure becomes a new row
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify import DEFAULT_BASE_URL, DEFAULT_MODEL, grade, render_markdown  # noqa: E402
from coach import propose, write_outputs, print_diff  # noqa: E402


def snapshot(agent_path: Path, versions_dir: Path, n: int) -> Path:
    versions_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    dest = versions_dir / f"{agent_path.stem}-v{n}-{stamp}.md"
    shutil.copy2(agent_path, dest)
    return dest


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--agent", required=True, help="agent prompt file")
    ap.add_argument("--key", required=True, help="answer key JSONL")
    ap.add_argument("--level", type=int, choices=[1, 2, 3], default=2)
    ap.add_argument("--max-iters", type=int, default=10)
    ap.add_argument("--data-dir", default="C:/nacho-eval/self_improve",
                    help="where reports/candidates/versions live")
    ap.add_argument("--base-url", default=DEFAULT_BASE_URL)
    ap.add_argument("--model", default=DEFAULT_MODEL)
    args = ap.parse_args()

    agent_path = Path(args.agent).resolve()
    key_path = Path(args.key).resolve()
    for p in (agent_path, key_path):
        if not p.is_file():
            print(f"[loop] missing file: {p}", file=sys.stderr)
            return 2

    data_dir = Path(args.data_dir)
    reports_dir = data_dir / "reports"
    candidates_dir = data_dir / "candidates"
    versions_dir = data_dir / "versions"
    candidates_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")

    def run_verify(agent: Path, tag: str) -> dict:
        report_path = reports_dir / f"{agent.stem}-{tag}-{stamp}.json"
        print(f"[loop] verifying ({tag}) ...", flush=True)
        report = grade(agent, key_path, args.base_url, args.model)
        report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        md_path = report_path.with_suffix(".md")
        md_path.write_text(render_markdown(report), encoding="utf-8")
        print(f"[loop] {tag}: {report['passed']}/{report['total']} ({report['score']}%) -> {report_path}")
        return report

    if args.level == 1:
        run_verify(agent_path, "l1")
        print()
        print("[loop] LEVEL 1: verify only. Describe the improvement you noticed to your")
        print("[loop] agent, or run coach.py by hand, then re-run. Nothing is auto-proposed.")
        return 0

    report = run_verify(agent_path, "l2-base" if args.level == 2 else "l3-base")
    if report["all_pass"]:
        print("[loop] all cases pass — nothing to improve.")
        print("[loop] when the agent slips in real use, add a new row to the answer key.")
        return 0

    if args.level == 2:
        agent_text = agent_path.read_text(encoding="utf-8")
        rationale, candidate = propose(agent_text, report, args.base_url, args.model)
        cand_path, rat_path = write_outputs(agent_path.stem, candidate, rationale, candidates_dir)
        print()
        print_diff(agent_text, candidate)
        print()
        print("[loop] LEVEL 2: candidate awaiting YOUR approval. Nothing was auto-applied.")
        print(f'[loop]   approve: copy "{cand_path}" "{agent_path}"')
        print(f"[loop]   reject:  delete the candidate (live agent untouched)")
        return 0

    # ---- level 3 ----
    has_checks = any(case.get("checks") for case in report["cases"])
    rubric_only = has_checks and all(
        c.get("type") == "rubric" for case in report["cases"] for c in case.get("checks", []))
    if rubric_only:
        print("[loop] WARNING: this key has only rubric checks — level 3 auto-apply is")
        print("[loop]         noise-prone on judge variance. Consider level 2.")

    current = report
    current_text = agent_path.read_text(encoding="utf-8")
    for it in range(1, args.max_iters + 1):
        rationale, candidate = propose(current_text, current, args.base_url, args.model)
        cand_path, _ = write_outputs(agent_path.stem, candidate, rationale, candidates_dir)
        scratch = versions_dir / f"{agent_path.stem}-candidate-iter{it}.md"
        versions_dir.mkdir(parents=True, exist_ok=True)
        scratch.write_text(candidate + "\n", encoding="utf-8")
        print(f"[loop] L3 iter {it}: trial-running candidate {scratch.name} ...", flush=True)
        trial = grade(scratch, key_path, args.base_url, args.model)
        print(f"[loop] L3 iter {it}: candidate {trial['passed']}/{trial['total']} "
              f"vs current {current['passed']}/{current['total']}", flush=True)
        if trial["score"] > current["score"]:
            snap = snapshot(agent_path, versions_dir, it)
            agent_path.write_text(candidate + "\n", encoding="utf-8")
            current = trial
            current_text = candidate + "\n"
            print(f"[loop] L3 iter {it}: strict improvement — promoted. Snapshot: {snap}")
        else:
            print(f"[loop] L3 iter {it}: no strict improvement — stopping (guard).")
            print(f"[loop]        candidate kept for inspection: {cand_path}")
            break
    else:
        print(f"[loop] L3: hit iteration cap ({args.max_iters}); "
              f"live agent is now at {current['score']}%")
    print(f"[loop] final live score: {current['score']}%")
    return 0


if __name__ == "__main__":
    sys.exit(main())