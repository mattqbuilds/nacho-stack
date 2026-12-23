"""Phase 1 acceptance: kanban adapter + /api/snapshot (read-only, honest).

Fixture DB mirrors the subset of the real Hermes kanban.db tasks schema the
adapter reads. Every emitted envelope must pass validate_payload() (doc 06 §1)
and a failing source must degrade to UNAVAILABLE *with a reason* (doc 06 §6).
"""
import importlib
import sqlite3

import pytest

from rocky_ops.adapters.kanban import KanbanAdapter
from rocky_ops.envelope import Kind, validate_payload

COLS = """
CREATE TABLE tasks (
  id TEXT PRIMARY KEY, title TEXT, status TEXT, assignee TEXT, priority INTEGER,
  created_at REAL, started_at REAL, completed_at REAL,
  current_step_key TEXT, block_kind TEXT, block_recurrences INTEGER
)
"""


@pytest.fixture()
def kanban_db(tmp_path):
    db = tmp_path / "kanban.db"
    con = sqlite3.connect(db)
    con.executescript(COLS)
    now = 1797277512.0
    rows = [
        ("t1", "Bug sweep A", "done", "scanner", 0, now - 900, now - 800,
         now - 100, None, None, 0),
        ("t2", "Bug sweep B", "done", "scanner", 0, now - 600, now - 500,
         now - 200, None, None, 0),
        ("t3", "Nightly docs pass", "blocked", "writer", 1, now - 300, None,
         None, "review", "merge_conflict", 2),
        ("t4", "Release notes", "running", "scanner", 0, now - 100,
         now - 50, None, "draft", None, 0),
    ]
    con.executemany("INSERT INTO tasks VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows)
    con.commit()
    con.close()
    return db


def _reload_main(monkeypatch, tmp_path):
    monkeypatch.setenv("ROCKY_OPS_DATA", str(tmp_path / "data"))
    import rocky_ops.main as m
    importlib.reload(m)
    return m


def test_poll_state_envelopes_for_open_tasks(kanban_db):
    envs = KanbanAdapter(kanban_db).poll()
    states = [e for e in envs if e.kind is Kind.state]
    assert {e.subject for e in states} == {"t3", "t4"}  # done tasks excluded
    blocked = next(e for e in states if e.subject == "t3")
    assert blocked.payload["state"] == "blocked"
    assert blocked.payload["phase"] == "review"
    assert blocked.severity.value == "warn"
    running = next(e for e in states if e.subject == "t4")
    assert running.payload["phase"] == "draft"
    for e in envs:
        validate_payload(e.kind, e.payload)  # schema-strict payloads


def test_poll_rollup_counts(kanban_db):
    envs = KanbanAdapter(kanban_db).poll()
    rollup = next(e for e in envs if e.kind is Kind.metric)
    assert rollup.payload["unit"] == "tasks"
    assert rollup.payload["values"]["done"] == 2
    assert rollup.payload["values"]["blocked"] == 1
    assert rollup.payload["values"]["running"] == 1
    assert rollup.payload["values"]["total"] == 4


def test_view_projects_tasks(kanban_db):
    view = KanbanAdapter(kanban_db).view()
    assert len(view["tasks"]) == 4
    t3 = next(t for t in view["tasks"] if t["id"] == "t3")
    assert t3["block_kind"] == "merge_conflict"
    assert view["rollup"]["total"] == 4


def test_poll_missing_db_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        KanbanAdapter(tmp_path / "nope.db").poll()


def test_snapshot_endpoint_ok(kanban_db, monkeypatch, tmp_path):
    monkeypatch.setenv("ROCKY_KANBAN_DB", str(kanban_db))
    m = _reload_main(monkeypatch, tmp_path)
    from fastapi.testclient import TestClient
    with TestClient(m.app) as client:
        r = client.get("/api/snapshot")
        assert r.status_code == 200
        src = r.json()["sources"]["hermes.kanban"]
        assert src["status"] == "ok"
        assert src["reason"] is None
        assert src["envelopes"]
        assert src["view"]["rollup"]["done"] == 2


def test_snapshot_endpoint_unavailable_with_reason(monkeypatch, tmp_path):
    monkeypatch.setenv("ROCKY_KANBAN_DB", str(tmp_path / "missing.db"))
    m = _reload_main(monkeypatch, tmp_path)
    from fastapi.testclient import TestClient
    with TestClient(m.app) as client:
        src = client.get("/api/snapshot").json()["sources"]["hermes.kanban"]
        assert src["status"] == "unavailable"
        assert src["reason"]  # doc 06 §6: UNAVAILABLE requires a reason
        assert src["envelopes"] == []


def test_health_reports_phase3(monkeypatch, tmp_path):
    m = _reload_main(monkeypatch, tmp_path)
    from fastapi.testclient import TestClient
    with TestClient(m.app) as client:
        body = client.get("/api/health").json()
    assert body["phase"] == "3-agent-lifecycle"
    assert "no mock telemetry" in body["note"]