"""Cron (no-agent): create the periodic bug-scan kanban card for the scanner profile.

Every run creates ONE card assigned to 'scanner', skill bug-scan forced,
workspace pinned to C:\\AI. Idempotency key = bug-scan-<UTC hour>, so a
re-run within the same hour is a no-op (returns the existing task).

Empty stdout = silent (cron --no-agent delivers nothing).
Prints a short alert string only on failure.
"""
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

HERMES = r"C:\Users\sidur\AppData\Local\hermes\hermes-agent\.hermes\bin\hermes.exe"
SCAN_ROOT = r"C:\AI"
BODY = """Scheduled bug sweep. Target folder: C:\\AI (contains nacho-local-ai and llama-cpp).

Follow the bug-scan skill exactly: READ-ONLY. Never modify any project file.

Priorities for this sweep:
1. C:\\AI\\nacho-local-ai — full pass (this is the user's own code; check recent
   git log for fresh changes first).
2. C:\\AI\\llama-cpp — LIGHT pass only: build config, local patches/scripts,
   anything that is not upstream source. Do not deep-scan upstream code.

Report findings as one structured card comment (severity, file:lines,
evidence, mechanism, suggested fix). If clean, say clean. Then complete the card.
"""


def main() -> int:
    now = datetime.now(timezone.utc)
    key = f"bug-scan-{now:%Y%m%d%H}"
    title = f"Bug sweep {now:%Y-%m-%d %H:%M} UTC"
    body_file = Path(r"C:\Users\sidur\AppData\Local\hermes\cache\scratch\bug_scan_body.txt")
    body_file.parent.mkdir(parents=True, exist_ok=True)
    body_file.write_text(BODY, encoding="utf-8")

    cmd = [
        HERMES, "kanban", "create", title,
        "--assignee", "scanner",
        "--skill", "bug-scan",
        f"--workspace=dir:{SCAN_ROOT}",
        "--idempotency-key", key,
        "--max-runtime", "25m",
        "--body-file", str(body_file),
        "--json",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        print("bug-scan-dispatch: hermes kanban create timed out")
        return 1
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip().splitlines()
        print(f"bug-scan-dispatch: create failed: {err[-1] if err else 'unknown'}")
        return 1
    # Success: silent. (Card id is in stdout JSON; not needed for delivery.)
    return 0


if __name__ == "__main__":
    sys.exit(main())