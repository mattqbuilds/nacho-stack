"""Phase 2 snapshot integration: real sources, honest partial/unavailable."""
from __future__ import annotations

import importlib
import json
import sqlite3
from pathlib import Path

import pytest


def _kanban_db(tmp_path: Path) -> Path:
    db = tmp_path / "kanban.db"
    con = sqlite3.connect(db)
    con.executescript(
        """
        CREATE TABLE tasks (
          id TEXT PRIMARY KEY, title TEXT, status TEXT, assignee TEXT, priority INTEGER,
          created_at REAL, started_at REAL, completed_at REAL,
          current_step_key TEXT, block_kind TEXT, block_recurrences INTEGER
        );
        INSERT INTO tasks VALUES
          ('t1','Done','done','scanner',0,1,2,3,NULL,NULL,0),
          ('t2','Running','running','writer',1,3,4,NULL,'draft',NULL,0);
        """
    )
    con.commit()
    con.close()
    return db


class FakeResponse:
    def __init__(self, payload: dict, status_code: int = 200):
        self._payload = payload
        self.status_code = status_code

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


def _strata_payload() -> dict:
    return {
        "engine": {"model": "qwen4-35b-a3b-compact", "max_context": 65536, "version": "0.1.89"},
        "live": {"state": "idle", "queued": 0, "tok_s": None, "tok_s_mean": None},
        "requests": [
            {
                "time": 1797984240.0,
                "duration_s": 95.4,
                "prompt_tokens": 9560,
                "engine_generated": 9699,
                "first_engine_token_s": 4.171,
                "decode_tok_s": 106.3,
                "hit_rate": 0.962,
            }
        ],
    }


def _fake_get(url, timeout=None):
    if "strata.test" not in url:
        raise ConnectionError(f"no fake adapter for {url}")
    if url.endswith("/health"):
        return FakeResponse({"status": "ok", "loaded": True})
    if url.endswith("/metrics"):
        return FakeResponse(_strata_payload())
    raise ConnectionError(f"no fake adapter for {url}")


def _hermes_empty_dbs(tmp_path: Path) -> tuple[Path, Path]:
    otel = tmp_path / "otel.db"
    con = sqlite3.connect(otel)
    con.executescript(
        """
        CREATE TABLE events (
          seq INTEGER PRIMARY KEY, kind TEXT, ts INTEGER, data TEXT,
          trace_id TEXT, span_id TEXT, parent_span_id TEXT, session_id TEXT,
          name TEXT, status TEXT, start_ns INTEGER, end_ns INTEGER,
          duration_ms REAL, level TEXT, logger TEXT, value TEXT
        );
        """
    )
    con.commit()
    con.close()

    state = tmp_path / "state.db"
    con = sqlite3.connect(state)
    con.executescript(
        """
        CREATE TABLE sessions (
          id TEXT PRIMARY KEY, title TEXT, model TEXT, started_at REAL,
          ended_at REAL, message_count INTEGER, tool_call_count INTEGER,
          last_activity_at REAL, last_activity_description TEXT,
          archived INTEGER, hidden INTEGER
        );
        """
    )
    con.commit()
    con.close()
    return otel, state


def _reload_main(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("ROCKY_OPS_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("ROCKY_KANBAN_DB", str(_kanban_db(tmp_path)))
    monkeypatch.setenv("ROCKY_STRATA_URL", "http://strata.test")
    otel, state = _hermes_empty_dbs(tmp_path)
    monkeypatch.setenv("ROCKY_HERMES_OTEL_DB", str(otel))
    monkeypatch.setenv("ROCKY_HERMES_STATE_DB", str(state))
    monkeypatch.setattr(
        "rocky_ops.adapters.strata_metrics.requests.get", _fake_get
    )
    import rocky_ops.main as m
    importlib.reload(m)
    return m


def test_snapshot_has_real_strata_and_no_constants(monkeypatch, tmp_path):
    m = _reload_main(monkeypatch, tmp_path)
    from fastapi.testclient import TestClient

    with TestClient(m.app) as client:
        body = client.get("/api/snapshot").json()

    strata = body["sources"]["strata_metrics"]
    assert strata["status"] == "ok"
    values = next(
        e["payload"]["values"]
        for e in strata["envelopes"]
        if e["subject"] == "strata.llm.request"
    )
    assert values["decode_tok_s"] == 106.3
    assert all(v != 10.0 for v in values.values())

    voice = body["sources"]["voice"]
    assert voice["status"] == "unavailable"
    assert voice["reason"]

    frigate = body["sources"]["frigate"]
    assert frigate["status"] == "unavailable"
    assert frigate["reason"]

    assert body["sources"]["host"]["status"] == "ok"
    assert body["sources"]["nvidia-smi"]["status"] == "ok"
    assert body["sources"]["hermes.gateway"]["status"] == "ok"
    assert body["sources"]["hermes.agent"]["status"] == "ok"
    agent = body["sources"]["hermes.agent"]
    assert agent["view"]["lifecycle"] == "IDLE"
    assert agent["view"]["task"] is None
    assert body["sources"]["hermes.kanban"]["status"] == "ok"


def test_health_is_phase3_agent_lifecycle(monkeypatch, tmp_path):
    m = _reload_main(monkeypatch, tmp_path)
    from fastapi.testclient import TestClient

    with TestClient(m.app) as client:
        body = client.get("/api/health").json()
    assert body["phase"] == "3-agent-lifecycle"
    assert "no mock telemetry" in body["note"]
    assert set(body["adapters"]) == {
        "hermes.kanban",
        "host",
        "nvidia-smi",
        "strata_metrics",
        "voice",
        "hermes.gateway",
        "hermes.agent",
        "frigate",
    }