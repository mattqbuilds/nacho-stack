#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""coach.py — proposes exactly ONE change to an agent prompt, into a candidate file.

Reads the live agent file + a verifier report. Writes:
  - a candidate prompt file (never overwrites the live one)
  - a rationale file explaining the single change

HARD RULES:
  - never touches the live agent file, the answer key, or the verifier
  - exactly one change per candidate (change eight things and you cannot
    tell which one made the difference)
Promotion is a human decision at level 2; loop.py promotes on strict
improvement at level 3.
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify import DEFAULT_BASE_URL, DEFAULT_MODEL, chat  # noqa: E402

CANDIDATE_MAX_TOKENS = 2048
COACH_TEMPERATURE = 0.4
MAX_AGENT_CHARS = 12000
CANDIDATE_MARKER = "===CANDIDATE==="
CANDIDATE_LINE_RE = re.compile(r"(?im)^\s*={0,3}\s*CANDIDATE\s*={0,3}\s*$")


def build_failures(report: dict) -> list:
    fails = []
    for case in report.get("cases", []):
        if case.get("pass"):
            continue
        failed = [c for c in case.get("checks", []) if not c.get("pass")]
        fails.append({
            "id": case["id"],
            "input": case["input"],
            "output": case["output"],
            "expected": case.get("expected", ""),
            "failed_checks": failed,
        })
    return fails


def propose(agent_text: str, report: dict, base_url: str, model: str) -> tuple:
    fails = build_failures(report)
    if not fails:
        raise SystemExit("[coach] all cases pass — nothing to coach")
    agent_block = agent_text if len(agent_text) <= MAX_AGENT_CHARS else \
        agent_text[:MAX_AGENT_CHARS] + "\n...[truncated]..."
    failure_lines = []
    for f in fails:
        failure_lines.append(
            f"- case {f['id']}\n"
            f"  input: {f['input']}\n"
            f"  actual output: {f['output']}\n"
            f"  reference: {f['expected']}\n"
            f"  failed checks: " + "; ".join(f"{c['type']} ({c['detail']})" for c in f["failed_checks"])
        )
    prompt = (
        "You are a careful prompt coach. You improve agent prompts with minimal, targeted changes.\n\n"
        "CURRENT AGENT PROMPT:\n---\n" + agent_block + "\n---\n\n"
        "VERIFIER FAILURES (from the read-only verifier):\n" + "\n".join(failure_lines) + "\n\n"
        "RULES:\n"
        "1. Propose exactly ONE change to the agent prompt.\n"
        "2. Never propose changing, weakening, or relaxing the answer key or grading criteria — "
        "the easiest way to pass a test is to change the test, and that is forbidden.\n"
        "3. Keep every part of the prompt that already works.\n"
        "4. Output format is strict:\n"
        "RATIONALE: <2-4 sentences: what you observed and what single change you propose>\n"
        + CANDIDATE_MARKER + "\n"
        "<the full revised agent prompt, nothing else after it>\n"
    )
    messages = [
        {"role": "system", "content": "You are a precise engineering coach. Follow the output format exactly."},
        {"role": "user", "content": prompt},
    ]
    raw = chat(base_url, model, messages, CANDIDATE_MAX_TOKENS, COACH_TEMPERATURE)

    rationale, candidate = "", ""
    if CANDIDATE_MARKER in raw:
        head, candidate = raw.split(CANDIDATE_MARKER, 1)
        rationale = head.replace("RATIONALE:", "", 1).strip()
        candidate = candidate.strip()
    else:
        match = CANDIDATE_LINE_RE.search(raw)
        if match:
            head = raw[:match.start()]
            rationale = head.replace("RATIONALE:", "", 1).strip()
            candidate = raw[match.end():].strip()
    if not candidate:
        debug_path = Path("coach-debug-" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".txt")
        debug_path.write_text(raw, encoding="utf-8")
        raise SystemExit(
            "[coach] model did not emit the candidate block; raw reply saved to "
            + str(debug_path.resolve()))
    return rationale, candidate


def write_outputs(stem: str, candidate_text: str, rationale_text: str,
                  out_dir: Path) -> tuple:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    cand_path = out_dir / f"{stem}.candidate-{stamp}.md"
    rat_path = out_dir / f"{stem}.candidate-{stamp}.rationale.md"
    out_dir.mkdir(parents=True, exist_ok=True)
    cand_path.write_text(candidate_text + "\n", encoding="utf-8")
    rat_path.write_text(rationale_text + "\n", encoding="utf-8")
    return cand_path, rat_path


def print_diff(original: str, candidate: str, max_lines: int = 60) -> None:
    diff = list(difflib.unified_diff(
        original.splitlines(), candidate.splitlines(),
        lineterm="", fromfile="live", tofile="candidate"))
    if not diff:
        print("[coach] candidate is identical to the live prompt — no change proposed")
        return
    print("\n".join(diff[:max_lines]))
    if len(diff) > max_lines:
        print(f"... ({len(diff) - max_lines} more diff lines)")


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Propose ONE change to an agent prompt based on a verifier report.")
    ap.add_argument("--agent", required=True, help="live agent prompt file (read-only)")
    ap.add_argument("--report", required=True, help="verifier report JSON (read-only)")
    ap.add_argument("--out-dir", default=None,
                    help="where to write the candidate (default: next to the agent file)")
    ap.add_argument("--base-url", default=DEFAULT_BASE_URL)
    ap.add_argument("--model", default=DEFAULT_MODEL)
    args = ap.parse_args()

    agent_path = Path(args.agent)
    report_path = Path(args.report)
    if not agent_path.is_file():
        print(f"[coach] missing agent file: {agent_path}", file=sys.stderr)
        return 2
    if not report_path.is_file():
        print(f"[coach] missing report: {report_path}", file=sys.stderr)
        return 2

    agent_text = agent_path.read_text(encoding="utf-8")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    rationale, candidate = propose(agent_text, report, args.base_url, args.model)

    out_dir = Path(args.out_dir) if args.out_dir else agent_path.parent
    cand_path, rat_path = write_outputs(agent_path.stem, candidate, rationale, out_dir)

    print(f"[coach] rationale -> {rat_path}")
    print(f"[coach] candidate -> {cand_path}")
    print()
    print_diff(agent_text, candidate)
    print()
    print("[coach] next step (level 2): review the diff, then promote manually:")
    print(f'[coach]   approve: copy "{cand_path}" "{agent_path}"')
    print(f'[coach]   reject:  delete the candidate file (live agent untouched)')
    return 0


if __name__ == "__main__":
    sys.exit(main())