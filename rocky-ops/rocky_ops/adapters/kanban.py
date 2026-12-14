"""Hermes kanban adapter — read-only view of the agent task board (doc 07 Phase 1).

Reads the Hermes kanban.db (tasks table) strictly via open_ro() (doc 06 §2
integrity rule 5: the bridge never writes to foreign DBs). Emits:
  - one `state` envelope per non-done task (blocked tasks carry severity=warn)
  - one `metric` rollup envelope with per-status task counts

Source failure (missing DB, lock, schema drift) RAISES — the snapshot runner
degrades the subject to UNAVAILABLE with a reason (base.py contract); the
adapter never fabricates data.
"""
from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from rocky_ops.adapters.base import Adapter
from rocky_ops.db import open_ro
from rocky_ops.envelope import Domain, Envelope, Freshness, Kind, Severity

#: SELECT column order used by both poll() and view()
_ROW_SQL = (
    "SELECT id, title, status, assignee, priority, created_at,"
    " started_at, completed_at, current_step_key, block_kind,"
    " block_recurrences FROM tasks"
)


def kanban_db_path() -> Path:
    """Resolve the Hermes kanban DB: ROCKY_KANBAN_DB override, then HERMES_HOME,
    then the standard Windows profile location. Read at call time so tests can
    monkeypatch the environment."""
    override = os.environ.get("ROCKY_KANBAN_DB")
    if override:
        return Path(override)
    hermes_home = os.environ.get("HERMES_HOME") or str(
        Path.home() / "AppData" / "Local" / "hermes")
    return Path(hermes_home) / "kanban.db"


def _iso(v: object) -> str | None:
    """kanban timestamps are epoch seconds; tolerate ISO strings too."""
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return datetime.fromtimestamp(float(v), timezone.utc).isoformat()
    return str(v)


class KanbanAdapter(Adapter):
    name = "hermes.kanban"
    cadence_s = 5.0

    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = Path(db_path) if db_path else kanban_db_path()

    def _rows(self) -> list[tuple]:
        if not self.db_path.exists():
            raise FileNotFoundError(f"kanban db not found: {self.db_path}")
        con = open_ro(self.db_path)
        try:
            return con.execute(_ROW_SQL).fetchall()
        except sqlite3.Error as exc:  # schema drift, lock, corruption
            raise RuntimeError(f"kanban db unreadable: {exc}") from exc
        finally:
            con.close()

    def poll(self) -> list[Envelope]:
        rows = self._rows()
        now = datetime.now(timezone.utc)
        bucket = int(now.timestamp())
        envs: list[Envelope] = []
        counts: dict[str, float] = {}
        for r in rows:
            tid, status, assignee = r[0], r[2], r[3]
            counts[status] = counts.get(status, 0) + 1
            if status == "done":
                continue  # completed history stays in the DB, not on the board
            envs.append(Envelope(
                id=f"kanban:{tid}:{bucket}",
                ts=now,
                domain=Domain.agent,
                kind=Kind.state,
                source=self.name,
                freshness=Freshness.MEASURED,
                severity=Severity.warn if status == "blocked" else Severity.none,
                subject=tid,
                payload={
                    "state": status,
                    "phase": r[8] or assignee or "unassigned",
                    "since": _iso(r[6] or r[5]),
                },
            ))
        counts["total"] = float(len(rows))
        envs.append(Envelope(
            id=f"kanban.rollup:{bucket}",
            ts=now,
            domain=Domain.agent,
            kind=Kind.metric,
            source=self.name,
            freshness=Freshness.MEASURED,
            subject="kanban.rollup",
            payload={"values": {k: float(v) for k, v in counts.items()},
                     "unit": "tasks"},
        ))
        return envs

    def view(self) -> dict:
        """Richer projection for the UI (titles, assignees) — same read-only
        source, honestly labeled MEASURED by the snapshot endpoint."""
        rows = self._rows()
        tasks = [
            {
                "id": r[0], "title": r[1], "status": r[2], "assignee": r[3],
                "step": r[8], "block_kind": r[9],
                "created": _iso(r[5]), "completed": _iso(r[7]),
            }
            for r in rows
        ]
        rollup: dict[str, float] = {}
        for r in rows:
            rollup[r[2]] = rollup.get(r[2], 0) + 1
        rollup["total"] = float(len(rows))
        return {"tasks": tasks, "rollup": rollup}