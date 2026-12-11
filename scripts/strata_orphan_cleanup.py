"""Strata orphan-process watchdog for Hermes cron.

Runs `strata runtime cleanup --json` and prints output ONLY when it
actually ended/removed something or hit a problem. Empty stdout = silent
(cron --no-agent delivers nothing). Never touches running instances —
Strata's cleanup verifies owner-gone by PID + start time + command line.
"""
import json
import subprocess
import sys
from datetime import datetime

STRATA = r"C:\Users\sidur\AppData\Local\Strata\terminal\current\bin\strata.cmd"


def main() -> int:
    try:
        r = subprocess.run(
            f'"{STRATA}" runtime cleanup --json',
            shell=True,
            capture_output=True,
            text=True,
            timeout=120,
        )
    except subprocess.TimeoutExpired:
        print("Strata watchdog: `runtime cleanup` timed out after 120s — "
              "the Strata CLI may be wedged. Check manually.")
        return 0

    try:
        data = json.loads(r.stdout)
    except Exception:
        print(f"Strata watchdog: cleanup returned unparseable output "
              f"(exit {r.returncode}):\n{r.stdout[:400]}\n{r.stderr[:400]}")
        return 0

    ended = data.get("ended") or []
    gone = data.get("gone") or []
    stuck = data.get("stuck") or []
    unverifiable = data.get("unverifiable") or []
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    killed = ended + gone + stuck
    if killed:
        print(f"Strata watchdog ({now}): cleaned up {len(killed)} leftover "
              f"process(es):\n" + json.dumps(killed, indent=2)[:1500])
    elif unverifiable:
        print(f"Strata watchdog ({now}): found leftover(s) it could NOT "
              f"verify — inspect manually (`strata runtime status`):\n"
              + json.dumps(unverifiable, indent=2)[:1500])
    elif r.returncode != 0:
        print(f"Strata watchdog ({now}): cleanup exited {r.returncode}:\n"
              f"{r.stderr[:400]}")
    # else: all clean — stay silent.
    return 0


if __name__ == "__main__":
    sys.exit(main())