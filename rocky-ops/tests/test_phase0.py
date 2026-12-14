"""Phase 0 acceptance: envelope integrity, DB schema, ro-safety, health."""
import importlib
import os
import sqlite3
from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from rocky_ops.adapters.base import Adapter
from rocky_ops.db import init_db, open_ro
from rocky_ops.envelope import (
    AlertPayload,
    Domain,
    Envelope,
    EventPayload,
    Freshness,
    Kind,
    MetricPayload,
    validate_payload,
)

NOW = datetime(2026, 12, 12, 8, 0, 0, tzinfo=timezone.utc)


def make(**over):
    base = dict(
        id="evt_test", ts=NOW, domain=Domain.llm, kind=Kind.metric,
        source="strata.metrics", freshness=Freshness.MEASURED,
        subject="strata", payload={"values": {"tok_s": 75.0}, "unit": "tok/s"},
    )
    base.update(over)
    return Envelope(**base)


def test_valid_envelope():
    e = make()
    assert e.freshness is Freshness.MEASURED
    assert e.domain is Domain.llm


def test_unavailable_requires_reason():
    with pytest.raises(ValidationError):
        make(freshness=Freshness.UNAVAILABLE)


def test_stale_requires_reason():
    with pytest.raises(ValidationError):
        make(freshness=Freshness.STALE)


def test_unavailable_with_reason_ok():
    e = make(freshness=Freshness.UNAVAILABLE,
             reason="no microphone state source on this host")
    assert e.reason


def test_payload_validation():
    m = validate_payload(Kind.metric, {"values": {"gpu_util": 26.0}, "unit": "%"})
    assert isinstance(m, MetricPayload)
    a = validate_payload(Kind.alert, {"severity": "warn", "title": "xtts crash loop"})
    assert isinstance(a, AlertPayload)
    ev = validate_payload(Kind.event, {"tool": "terminal", "operation": "run"})
    assert isinstance(ev, EventPayload)
    with pytest.raises(ValidationError):
        validate_payload(Kind.metric, {"unit": "%"})  # missing values


def test_db_init_creates_schema(tmp_path):
    db = tmp_path / "rocky-ops.sqlite3"
    init_db(db)
    con = sqlite3.connect(db)
    tables = {r[0] for r in con.execute(
        "select name from sqlite_master where type='table'")}
    con.close()
    assert {"events", "approvals", "rollups", "alerts", "audit_log",
            "events_fts"} <= tables


def test_open_ro_rejects_writes(tmp_path):
    db = tmp_path / "seed.sqlite3"
    init_db(db)
    ro = open_ro(db)
    with pytest.raises(sqlite3.OperationalError):
        ro.execute("create table x (a)")
    ro.close()


def test_adapter_is_abstract():
    with pytest.raises(TypeError):
        Adapter()  # type: ignore[abstract]


def test_health_endpoint(tmp_path, monkeypatch):
    monkeypatch.setenv("ROCKY_OPS_DATA", str(tmp_path / "data"))
    import rocky_ops.main as m
    importlib.reload(m)
    from fastapi.testclient import TestClient
    with TestClient(m.app) as client:
        r = client.get("/api/health")
        assert r.status_code == 200
        body = r.json()
        assert body["status"] == "ok"
        # Phase 1 transition (doc 07): phase string advanced from 0-scaffold
        # to 1-kanban; the honest-degradation note contract is unchanged.
        assert body["phase"] == "1-kanban"
        assert "UNAVAILABLE" in body["note"]