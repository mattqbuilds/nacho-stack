r"""Hermes health watch for cron (no-agent script mode, improvement ③).

Checks three conditions and prints SHORT FIXED alert strings only when a
condition is NEW since the last check (and at most once per hour each):

  1. overflow      - new 'exceeds the context window' lines in errors.log
  2. compression   - new would_grow / blocked:ineffective failures in agent.log
  3. commit        - commit charge >= COMMIT_PCT of the commit limit
                     (percent of limit, per review condition)

State: C:\nacho-eval\health_watch_state.json. First run seeds counts
silently (no alert storm from history). Empty stdout = silent
(cron --no-agent delivers nothing). Never prints log excerpts.
"""
import ctypes
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

STATE = Path(r"C:\nacho-eval\health_watch_state.json")
ERRORS_LOG = Path(os.path.expandvars(r"%LOCALAPPDATA%\hermes\logs\errors.log"))
AGENT_LOG = Path(os.path.expandvars(r"%LOCALAPPDATA%\hermes\logs\agent.log"))
COMMIT_PCT = 90.0        # alert threshold: percent of commit limit
ALERT_COOLDOWN_S = 3600  # at most one alert per hour per condition


class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_ulong),
        ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


def count_matches(path: Path, needles: list) -> int:
    """Count lines containing any needle (tolerates missing file)."""
    if not path.exists():
        return 0
    n = 0
    try:
        with path.open("r", encoding="utf-8", errors="replace") as f:
            for line in f:
                if any(nd in line for nd in needles):
                    n += 1
    except OSError:
        return 0
    return n


def commit_pct() -> float:
    ms = MEMORYSTATUSEX()
    ms.dwLength = ctypes.sizeof(ms)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms))
    if not ms.ullTotalPageFile:
        return 0.0
    committed = ms.ullTotalPageFile - ms.ullAvailPageFile
    return committed / ms.ullTotalPageFile * 100.0


def main() -> int:
    now = time.time()
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")

    state = {}
    if STATE.exists():
        try:
            state = json.loads(STATE.read_text(encoding="utf-8"))
        except Exception:
            state = {}
    seeded = "overflow" in state  # first run seeds silently

    ov = count_matches(ERRORS_LOG, ["exceeds the context window"])
    cc = count_matches(
        AGENT_LOG, ['"failure_class":"would_grow"', '"failure_class":"blocked:ineffective"']
    )
    pct = commit_pct()

    prev_ov = state.get("overflow", ov)
    prev_cc = state.get("cannot_compress", cc)
    last_alert = state.get("last_alert", {})

    def due(key: str) -> bool:
        return (now - last_alert.get(key, 0)) >= ALERT_COOLDOWN_S

    alerts = []
    if seeded and ov > prev_ov and due("overflow"):
        alerts.append(
            f"HERMES watch ({stamp}): {ov - prev_ov} new context-overflow error(s) "
            "since last check"
        )
        last_alert["overflow"] = now
    if seeded and cc > prev_cc and due("compression"):
        alerts.append(
            f"HERMES watch ({stamp}): {cc - prev_cc} new compression refusal(s) "
            "since last check"
        )
        last_alert["compression"] = now
    if pct >= COMMIT_PCT and due("commit"):
        alerts.append(
            f"HERMES watch ({stamp}): commit at {pct:.0f}% of limit "
            f"(threshold {COMMIT_PCT:.0f}%)"
        )
        last_alert["commit"] = now

    state["overflow"] = ov
    state["cannot_compress"] = cc
    state["commit_pct"] = round(pct, 1)
    state["last_alert"] = last_alert
    STATE.write_text(json.dumps(state, indent=1), encoding="utf-8")

    for a in alerts:
        print(a)
    return 0


if __name__ == "__main__":
    sys.exit(main())