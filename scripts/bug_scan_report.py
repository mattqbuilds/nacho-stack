"""Cron (no-agent): report NEW bug-scan findings from the kanban board.

Runs ~30 min after the dispatch job. Lists kanban tasks assigned to
'scanner' that are done since the last run, pulls each task's comments,
and prints the report comment(s) for any task that found something.
Clean scans and already-reported tasks are skipped silently.

State: C:\\nacho-eval\\bug_scan_state.json (last reported task ids + timestamp).
Empty stdout = nothing new / all clean (cron --no-agent delivers nothing).
"""
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

HERMES = r"C:\Users\sidur\AppData\Local\hermes\hermes-agent\.hermes\bin\hermes.exe"
STATE = Path(r"C:\nacho-eval\bug_scan_state.json")


def run(args, timeout=60):
    proc = subprocess.run([HERMES] + args, capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout or "").strip()[-200:])
    return proc.stdout


def load_state():
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except Exception:
        return {"reported": []}


def save_state(state):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, indent=1), encoding="utf-8")


def main() -> int:
    try:
        out = run(["kanban", "ls", "--assignee", "scanner", "--status", "done", "--json"])
        tasks = json.loads(out)
        if isinstance(tasks, dict):
            tasks = tasks.get("tasks", tasks.get("items", []))
    except Exception as e:
        print(f"bug-scan-report: kanban ls failed: {e}")
        return 1

    state = load_state()
    reported = set(state.get("reported", []))
    new = [t for t in tasks if str(t.get("id")) not in reported]
    if not new:
        return 0

    lines = []
    for t in new:
        tid = str(t.get("id"))
        title = t.get("title", "?")
        try:
            detail = json.loads(run(["kanban", "show", tid, "--json"]))
        except Exception as e:
            lines.append(f"[!] Bug sweep {title}: could not read card ({e})")
            reported.add(tid)
            continue
        comments = detail.get("comments") or []
        # Find the scanner's report comment
        report = None
        for c in comments:
            body = c.get("body", "") if isinstance(c, dict) else str(c)
            if "BUG SCAN REPORT" in body:
                report = body
        if report and "— clean" not in report and "- clean" not in report:
            lines.append(f"=== NEW BUG FINDINGS — card #{tid}: {title} ===")
            lines.append(report)
        # clean or no report: still mark as seen, stay silent
        reported.add(tid)

    state["reported"] = sorted(reported)[-200:]
    state["last_run"] = datetime.now(timezone.utc).isoformat()
    save_state(state)

    if lines:
        print("\n\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())