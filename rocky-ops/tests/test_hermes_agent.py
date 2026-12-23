"""Phase C: real Hermes agent lifecycle projection.

Fixtures are minimal OTel/span rows, not recorded production telemetry. The
tests assert the projection rules — especially that a tool call is not a
completed task and that missing plan/retry data is never replaced by zero.
"""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

import pytest

from rocky_ops.adapters.hermes_agent import HermesAgentAdapter


def _otel_schema(con: sqlite3.Connection) -> None:
    con.executescript(
        """
        CREATE TABLE events (
          seq INTEGER PRIMARY KEY,
          kind TEXT NOT NULL,
          ts INTEGER NOT NULL,
          data TEXT NOT NULL,
          trace_id TEXT,
          span_id TEXT,
          parent_span_id TEXT,
          session_id TEXT,
          name TEXT,
          status TEXT,
          start_ns INTEGER,
          end_ns INTEGER,
          duration_ms REAL,
          level TEXT,
          logger TEXT,
          value TEXT
        );
        """
    )


def _span(
    con: sqlite3.Connection,
    *,
    seq: int,
    name: str,
    trace: str,
    session: str,
    start_ns: int,
    duration_ms: float,
    status: str = "OK",
    attrs: dict | None = None,
    end_ns: int | None = None,
) -> None:
    con.execute(
        """
        INSERT INTO events
          (seq, kind, ts, data, trace_id, span_id, parent_span_id, session_id,
           name, status, start_ns, end_ns, duration_ms, level, logger, value)
        VALUES (?, 'span', ?, ?, ?, ?, NULL, ?, ?, ?, ?, ?, ?, NULL, NULL, NULL)
        """,
        (
            seq,
            start_ns // 1_000_000,
            json.dumps({"attributes": attrs or {}}),
            trace,
            f"span-{seq}",
            session,
            name,
            status,
            start_ns,
            end_ns if end_ns is not None else start_ns + int(duration_ms * 1_000_000),
            duration_ms,
        ),
    )


def _state_schema(con: sqlite3.Connection) -> None:
    con.executescript(
        """
        CREATE TABLE sessions (
          id TEXT PRIMARY KEY,
          title TEXT,
          model TEXT,
          started_at REAL,
          ended_at REAL,
          message_count INTEGER,
          tool_call_count INTEGER,
          last_activity_at REAL,
          last_activity_description TEXT,
          archived INTEGER,
          hidden INTEGER
        );
        """
    )


def _fixture(
    tmp_path: Path,
    spans: list[tuple],
    *,
    session: bool = True,
) -> HermesAgentAdapter:
    otel = tmp_path / "otel.db"
    state = tmp_path / "state.db"
    con = sqlite3.connect(otel)
    _otel_schema(con)
    for row in spans:
        _span(con, **row)
    con.commit()
    con.close()

    if session:
        con = sqlite3.connect(state)
        _state_schema(con)
        con.execute(
            """
            INSERT INTO sessions
              (id, title, model, started_at, ended_at, message_count,
               tool_call_count, last_activity_at, last_activity_description,
               archived, hidden)
            VALUES (?, ?, ?, ?, NULL, 12, 7, ?, NULL, 0, 0)
            """,
            (
                "s1",
                "Evolve Rocky into local autonomous AI assistant",
                "upstage/solar-mini-4-5:free",
                time.time() - 3600,
                time.time() - 5,
            ),
        )
        con.commit()
        con.close()
    return HermesAgentAdapter(otel_path=otel, state_db_path=state)


def _span_spec(
    *,
    seq: int,
    name: str,
    offset_ms: int,
    duration_ms: int = 100,
    status: str = "OK",
    attrs: dict | None = None,
    open_span: bool = False,
    end_ns: int | None = None,
) -> dict:
    start = time.time_ns() - offset_ms * 1_000_000
    if open_span:
        # 0 is the adapter's "no end yet" sentinel; _is_open treats it as open.
        end = 0
    else:
        end = end_ns if end_ns is not None else start + duration_ms * 1_000_000
    return dict(
        seq=seq,
        name=name,
        trace="t1",
        session="s1",
        start_ns=start,
        duration_ms=duration_ms,
        status=status,
        attrs=attrs or {},
        end_ns=end,
    )


def test_tool_call_is_not_completed_without_verification(tmp_path: Path):
    now = time.time_ns()
    ad = _fixture(
        tmp_path,
        [
            _span_spec(
                seq=1,
                name="api.upstage/test",
                offset_ms=30_000,
                duration_ms=1000,
                attrs={"hermes.turn.number": 3, "gen_ai.request.model": "test-model"},
            ),
            _span_spec(
                seq=2,
                name="tool.terminal",
                offset_ms=20_000,
                duration_ms=500,
                attrs={
                    "hermes.terminal.returncode": 0,
                    "hermes.tool.outcome": "completed",
                    "hermes.tool.command": "echo hello",
                    "gen_ai.tool.call.id": "call-1",
                },
            ),
        ],
    )
    view = ad.view()
    assert view["lifecycle"] == "VERIFYING"
    assert view["basis"] == "tool result without an observed verification command"
    assert view["verification"]["latest"] is None
    assert "no successful verification" in view["verification"]["reason"]
    assert view["plan_step"]["value"] is None
    assert view["plan_step"]["status"] == "unavailable"
    assert view["task"]["title"] == "Evolve Rocky into local autonomous AI assistant"
    assert view["task"]["turn"] == 3
    assert view["task"]["model"] == "test-model"


def test_completed_only_after_successful_verification(tmp_path: Path):
    ad = _fixture(
        tmp_path,
        [
            _span_spec(
                seq=1,
                name="tool.terminal",
                offset_ms=20_000,
                duration_ms=500,
                attrs={
                    "hermes.terminal.returncode": 0,
                    "hermes.tool.outcome": "completed",
                    "hermes.tool.command": "npm run build",
                    "gen_ai.tool.call.id": "call-build",
                },
            ),
        ],
    )
    view = ad.view()
    assert view["lifecycle"] == "COMPLETED"
    assert view["basis"] == "latest tool is a successful verification command"
    verification = view["verification"]["latest"]
    assert verification is not None
    assert verification["tool"] == "terminal"
    assert verification["returncode"] == 0
    assert verification["command_preview"] is not None
    assert "npm run build" in verification["command_preview"]


def test_open_tool_is_executing(tmp_path: Path):
    ad = _fixture(
        tmp_path,
        [
            _span_spec(
                seq=1,
                name="tool.terminal",
                offset_ms=30_000,
                duration_ms=500,
                attrs={
                    "hermes.terminal.returncode": 0,
                    "hermes.tool.outcome": "completed",
                    "hermes.tool.command": "echo done",
                },
            ),
            _span_spec(
                seq=2,
                name="tool.terminal",
                offset_ms=5_000,
                duration_ms=1000,
                status="UNSET",
                attrs={
                    "hermes.tool.command": "echo still running",
                    "gen_ai.tool.call.id": "call-live",
                },
                open_span=True,
            ),
        ],
    )
    view = ad.view()
    assert view["lifecycle"] == "EXECUTING"
    assert view["basis"] == "1 open tool span(s)"
    assert view["tool_executing"] is not None
    assert view["tool_executing"]["tool"] == "terminal"
    assert view["tool_executing"]["status"] == "UNSET"
    assert view["tool_executing"]["tool_call_id"] == "call-live"
    assert view["tool_result"]["tool_call_id"] != "call-live"


def test_open_approval_is_awaiting(tmp_path: Path):
    ad = _fixture(
        tmp_path,
        [
            _span_spec(
                seq=1,
                name="approval.script execution via heredoc",
                offset_ms=5_000,
                duration_ms=1000,
                attrs={
                    "hermes.approval.pattern_key": "script execution via heredoc",
                    "hermes.approval.granted": False,
                    "hermes.approval.timed_out": False,
                    "hermes.approval.choice": "pending",
                    "gen_ai.tool.call.id": "call-approval",
                },
                open_span=True,
            ),
        ],
    )
    view = ad.view()
    assert view["lifecycle"] == "AWAITING_APPROVAL"
    assert view["approvals"]["pending"] == 1
    assert view["approvals"]["latest"]["granted"] is False
    assert view["tool_executing"] is None


def test_error_tool_is_failed_and_retry_not_zero(tmp_path: Path):
    ad = _fixture(
        tmp_path,
        [
            _span_spec(
                seq=1,
                name="tool.terminal",
                offset_ms=30_000,
                duration_ms=500,
                attrs={
                    "hermes.terminal.returncode": 0,
                    "hermes.tool.outcome": "completed",
                    "hermes.tool.command": "echo ok",
                },
            ),
            _span_spec(
                seq=2,
                name="tool.terminal",
                offset_ms=10_000,
                duration_ms=500,
                status="ERROR",
                attrs={
                    "hermes.terminal.returncode": 2,
                    "hermes.tool.outcome": "error",
                    "hermes.tool.command": "npm run build",
                    "error.message": "build failed",
                },
            ),
        ],
    )
    view = ad.view()
    assert view["lifecycle"] == "FAILED"
    assert view["errors"]["count"] == 1
    assert view["errors"]["latest"] is not None
    assert view["errors"]["latest"]["returncode"] == 2
    assert view["errors"]["latest"]["error_message"] == "build failed"
    # Missing retry metadata is not reported as zero retries.
    assert view["errors"]["retry_count"] is None
    assert "does not expose retry" in view["errors"]["retry_reason"]


def test_approval_granted_pending_execution_is_executing(tmp_path: Path):
    now = time.time_ns()
    ad = _fixture(
        tmp_path,
        [
            _span_spec(
                seq=1,
                name="tool.terminal",
                offset_ms=30_000,
                duration_ms=500,
                attrs={
                    "hermes.terminal.returncode": 0,
                    "hermes.tool.outcome": "completed",
                    "hermes.tool.command": "echo ok",
                },
            ),
            _span_spec(
                seq=2,
                name="approval.script execution via heredoc",
                offset_ms=1_000,
                duration_ms=500,
                attrs={
                    "hermes.approval.pattern_key": "script execution via heredoc",
                    "hermes.approval.granted": True,
                    "hermes.approval.timed_out": False,
                    "hermes.approval.choice": "smart_approve",
                    "hermes.approval.decided_by": "aux_llm",
                    "hermes.approval.command": "rm -rf /should/not/appear",
                    "gen_ai.tool.call.id": "call-approval",
                },
                end_ns=now - 1_000_000,  # 1 ms ago, inside grace
            ),
        ],
    )
    view = ad.view()
    assert view["lifecycle"] == "EXECUTING"
    assert "approval granted" in view["basis"]
    # Full command text stays in the OTel store; the audit projection does not
    # copy it into the UI payload.
    assert "command" not in view["approvals"]["latest"]
    assert "rm -rf" not in json.dumps(view)


def test_missing_session_store_keeps_trace_and_marks_task_unavailable(tmp_path: Path):
    ad = _fixture(
        tmp_path,
        [
            _span_spec(
                seq=1,
                name="tool.terminal",
                offset_ms=10_000,
                duration_ms=100,
                attrs={
                    "hermes.terminal.returncode": 0,
                    "hermes.tool.outcome": "completed",
                    "hermes.tool.command": "echo hi",
                },
            ),
        ],
        session=False,
    )
    view = ad.view()
    assert view["lifecycle"] == "VERIFYING"
    assert view["task"] is not None
    assert view["task"]["title"] is None
    assert view["task"]["reason"]
    envs = ad.poll()
    task_env = next(e for e in envs if e.subject == "task")
    assert task_env.freshness.value == "UNAVAILABLE"
    assert task_env.reason


def test_missing_otel_raises(tmp_path: Path):
    ad = HermesAgentAdapter(
        otel_path=tmp_path / "missing.db",
        state_db_path=tmp_path / "state.db",
    )
    with pytest.raises(FileNotFoundError):
        ad.poll()


def test_empty_otel_is_idle_not_fabricated(tmp_path: Path):
    ad = _fixture(tmp_path, [])
    view = ad.view()
    assert view["lifecycle"] == "IDLE"
    assert view["task"] is None
    assert "no OTel spans" in view["basis"]
    envs = ad.poll()
    assert all(e.freshness.value in {"MEASURED", "UNAVAILABLE"} for e in envs)
    assert not any(e.freshness.value == "UNAVAILABLE" for e in envs)