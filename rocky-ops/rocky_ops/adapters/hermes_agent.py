"""Hermes agent lifecycle adapter — reads real OTel + session state (Phase C).

Source of truth: ~/.hermes/hermes_otel_live.db (spans) and ~/.hermes/state.db
(session metadata). Read-only, via rocky_ops.db.open_ro. The adapter does not
execute anything and does not decide task outcomes: it projects the strongest
real evidence onto the Rocky lifecycle and labels what is not exposed.

Lifecycle rule
--------------
REQUESTED/PLANNING   model call only, no tool/approval
AWAITING_APPROVAL    an approval span is still open
EXECUTING            a tool span is open, or an approval was just granted and
                     its execution span has not landed inside the grace window
VERIFYING            latest tool is OK but no verification command was observed
COMPLETED            latest tool is a successful verification command
FAILED               latest tool errored, or the latest approval was denied/timed out
IDLE                 no activity in the OTel store

A tool call is not a completed task. VERIFYING is the honest state whenever
the last thing observed was a tool result and no verification command is in
the same trace. `plan_step` is deliberately null: Hermes does not expose a
plan-step field, and inferring one from tool names would be fabrication.
"""
from __future__ import annotations

import json
import os
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from rocky_ops.adapters.base import Adapter
from rocky_ops.db import open_ro
from rocky_ops.envelope import Domain, Envelope, Freshness, Kind, Severity

DEFAULT_OTEL = Path.home() / ".hermes" / "hermes_otel_live.db"
DEFAULT_STATE_DB = Path.home() / ".hermes" / "state.db"

#: Command shapes that count as verification, not just execution. Kept
#: explicit so a plain `tool.terminal` cannot be mistaken for a passed check.
VERIFICATION_MARKERS = (
    "pytest",
    "npm run build",
    "npm test",
    "npm run test",
    "tsc --noEmit",
    "git diff --check",
    "ruff",
    "mypy",
    "node --check",
    "cargo test",
    "vitest",
    "jest",
    "go test",
    "make check",
)


def _iso_ns(ns: int | None) -> str | None:
    if ns is None:
        return None
    return datetime.fromtimestamp(ns / 1_000_000_000, timezone.utc).isoformat()


def _iso_epoch(ts: float | None) -> str | None:
    if ts is None:
        return None
    return datetime.fromtimestamp(float(ts), timezone.utc).isoformat()


def _as_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _as_bool(value: Any) -> bool | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    text = str(value).strip().lower()
    if text in {"true", "1", "yes", "granted", "approved"}:
        return True
    if text in {"false", "0", "no", "denied", "rejected"}:
        return False
    return None


def _preview(text: Any, limit: int = 240) -> str | None:
    if text is None:
        return None
    collapsed = " ".join(str(text).split())
    return collapsed[:limit] + ("…" if len(collapsed) > limit else "")


def _is_open(span: dict[str, Any], now_ns: int) -> bool:
    end = span.get("end_ns")
    start = span.get("start_ns")
    if end is None or int(end) == 0:
        return True
    if start is not None and int(end) < int(start):
        return True
    # A span whose end is in the future is not open; clocks can skew, but an
    # end after now is not evidence that work is still running.
    return False


def _span_ts(span: dict[str, Any]) -> int:
    return int(span.get("end_ns") or span.get("start_ns") or 0)


def _tool_failed(span: dict[str, Any]) -> bool:
    if span.get("status") == "ERROR":
        return True
    attrs = span.get("attributes") or {}
    rc = _as_int(attrs.get("hermes.terminal.returncode"))
    if rc is not None and rc != 0:
        return True
    return attrs.get("hermes.tool.outcome") == "error"


def _is_terminal(span: dict[str, Any]) -> bool:
    return span.get("name") == "tool.terminal"


def _is_verification(span: dict[str, Any]) -> bool:
    if not _is_terminal(span) or span.get("status") != "OK":
        return False
    attrs = span.get("attributes") or {}
    rc = _as_int(attrs.get("hermes.terminal.returncode"))
    if rc != 0:
        return False
    outcome = attrs.get("hermes.tool.outcome")
    if outcome not in (None, "completed", "success"):
        return False
    command = attrs.get("hermes.tool.command") or attrs.get("hermes.terminal.command") or ""
    lowered = command.lower()
    return any(marker.lower() in lowered for marker in VERIFICATION_MARKERS)


def _approval_granted(span: dict[str, Any]) -> bool:
    attrs = span.get("attributes") or {}
    granted = _as_bool(attrs.get("hermes.approval.granted"))
    timed_out = _as_bool(attrs.get("hermes.approval.timed_out"))
    return bool(granted) and not bool(timed_out)


class HermesAgentAdapter(Adapter):
    """Real Hermes agent lifecycle projection from OTel spans + sessions.

    The OTel store is the execution record; the session store only supplies
    display metadata (title/model/turn counts). Missing OTel raises so the
    snapshot marks this source UNAVAILABLE with a reason. A missing session
    store degrades task metadata to UNAVAILABLE but keeps the execution
    evidence, rather than inventing a title.
    """

    name = "hermes.agent"
    cadence_s = 5.0

    def __init__(
        self,
        otel_path: Path | str | None = None,
        state_db_path: Path | str | None = None,
        *,
        activity_window_s: float | None = None,
        stale_after_s: float | None = None,
        execution_grace_s: float | None = None,
    ) -> None:
        self.otel_path = Path(otel_path) if otel_path else Path(
            os.environ.get("ROCKY_HERMES_OTEL_DB", DEFAULT_OTEL)
        )
        self.state_db_path = Path(state_db_path) if state_db_path else Path(
            os.environ.get("ROCKY_HERMES_STATE_DB", DEFAULT_STATE_DB)
        )
        self.activity_window_s = (
            float(activity_window_s)
            if activity_window_s is not None
            else float(os.environ.get("ROCKY_AGENT_ACTIVITY_S", "30"))
        )
        self.stale_after_s = (
            float(stale_after_s)
            if stale_after_s is not None
            else float(os.environ.get("ROCKY_AGENT_STALE_S", "300"))
        )
        self.execution_grace_s = (
            float(execution_grace_s)
            if execution_grace_s is not None
            else float(os.environ.get("ROCKY_AGENT_EXEC_GRACE_S", "15"))
        )
        self._last_view: dict | None = None

    # ------------------------------------------------------------------ read
    def _read_spans(self) -> list[dict[str, Any]]:
        if not self.otel_path.exists():
            raise FileNotFoundError(f"Hermes OTel store not found: {self.otel_path}")
        con = open_ro(self.otel_path)
        con.row_factory = None  # default tuples; explicit indices below
        try:
            # The adapter projects only the strongest (latest) trace, so read
            # its trace id first and then that trace. Scanning every span in
            # the 500 MB OTel store to ORDER BY timestamp is slow and buys
            # nothing: the projection ignores every older trace.
            latest = con.execute(
                """
                SELECT trace_id
                  FROM events
                 WHERE kind = 'span'
                   AND trace_id IS NOT NULL
                   AND trace_id != ''
                 ORDER BY COALESCE(end_ns, start_ns) DESC
                 LIMIT 1
                """
            ).fetchone()
            if latest is None:
                return []
            rows = con.execute(
                """
                SELECT seq, trace_id, session_id, name, status,
                       start_ns, end_ns, duration_ms, data
                  FROM events
                 WHERE kind = 'span'
                   AND trace_id = ?
                 ORDER BY COALESCE(end_ns, start_ns) DESC
                 LIMIT 5000
                """,
                (latest[0],),
            ).fetchall()
        except sqlite3.Error as exc:  # schema drift / lock / corruption
            raise RuntimeError(f"Hermes OTel store unreadable: {exc}") from exc
        finally:
            con.close()

        spans: list[dict[str, Any]] = []
        for row in rows:
            seq, trace_id, session_id, name, status, start_ns, end_ns, duration_ms, data = row
            attrs: dict[str, Any] = {}
            if data:
                try:
                    parsed = json.loads(data)
                    if isinstance(parsed, dict):
                        raw_attrs = parsed.get("attributes")
                        if isinstance(raw_attrs, dict):
                            attrs = raw_attrs
                except (TypeError, ValueError):
                    # Malformed span data is still a real span; keep the
                    # structural fields and let status/errors speak.
                    attrs = {}
            spans.append(
                {
                    "seq": int(seq),
                    "trace_id": str(trace_id),
                    "session_id": session_id,
                    "name": str(name),
                    "status": str(status or "UNSET"),
                    "start_ns": int(start_ns) if start_ns is not None else None,
                    "end_ns": int(end_ns) if end_ns is not None else None,
                    "duration_ms": float(duration_ms) if duration_ms is not None else None,
                    "attributes": attrs,
                }
            )
        return spans

    def _session_metadata(self, session_id: str | None) -> tuple[dict | None, str | None]:
        if not session_id:
            return None, "latest span has no session id"
        if not self.state_db_path.exists():
            return None, f"session store not found: {self.state_db_path}"
        con = open_ro(self.state_db_path)
        try:
            try:
                row = con.execute(
                    """
                    SELECT id, title, model, started_at, ended_at, message_count,
                           tool_call_count, last_activity_at, last_activity_description,
                           archived, hidden
                      FROM sessions
                     WHERE id = ?
                    """,
                    (session_id,),
                ).fetchone()
            except sqlite3.Error as exc:
                return None, f"session store unreadable: {exc}"
        finally:
            con.close()
        if row is None:
            return None, f"session {session_id} not found in session store"
        (
            sid,
            title,
            model,
            started_at,
            ended_at,
            message_count,
            tool_call_count,
            last_activity_at,
            last_activity_description,
            archived,
            hidden,
        ) = row
        return (
            {
                "session_id": sid,
                "title": title,
                "model": model,
                "started_at": _iso_epoch(started_at),
                "ended_at": _iso_epoch(ended_at),
                "message_count": message_count,
                "tool_call_count": tool_call_count,
                "last_activity_at": _iso_epoch(last_activity_at),
                "last_activity_description": last_activity_description,
                "archived": bool(archived) if archived is not None else False,
                "hidden": bool(hidden) if hidden is not None else False,
            },
            None,
        )

    # --------------------------------------------------------------- projection
    def _collect(self) -> tuple[list[Envelope], dict[str, Any]]:
        now_dt = datetime.now(timezone.utc)
        now_ns = time.time_ns()
        now_s = now_dt.timestamp()
        bucket = int(now_s)
        spans = self._read_spans()

        def envelope(
            subject: str,
            kind: Kind,
            payload: dict[str, Any],
            *,
            freshness: Freshness = Freshness.MEASURED,
            severity: Severity = Severity.none,
            reason: str | None = None,
        ) -> Envelope:
            return Envelope(
                id=f"hermes.agent.{subject}:{bucket}",
                ts=now_dt,
                domain=Domain.agent,
                kind=kind,
                source=self.name,
                freshness=freshness,
                severity=severity,
                subject=subject,
                payload=payload,
                reason=reason,
            )

        if not spans:
            view = {
                "source": self.name,
                "freshness": "MEASURED",
                "state": "IDLE",
                "lifecycle": "IDLE",
                "basis": "no OTel spans in the Hermes store",
                "updated_at": _iso_ns(now_ns),
                "age_s": 0,
                "task": None,
                "plan_step": {
                    "value": None,
                    "status": "unavailable",
                    "reason": "Hermes does not expose a plan-step field; not inferred",
                },
                "tool_executing": None,
                "tool_result": None,
                "approvals": {
                    "latest": None,
                    "recent": [],
                    "pending": 0,
                    "count": 0,
                    "reason": "no approval spans",
                },
                "verification": {
                    "latest": None,
                    "reason": "no tool spans",
                },
                "errors": {
                    "latest": None,
                    "count": 0,
                    "retry_count": None,
                    "retry_reason": "Hermes OTel does not expose retry attempt metadata",
                },
            }
            return (
                [
                    envelope("state", Kind.state, view, severity=Severity.ok),
                    envelope(
                        "metrics",
                        Kind.metric,
                        {
                            "values": {
                                "tool_count": 0.0,
                                "approval_count": 0.0,
                                "pending_approvals": 0.0,
                                "error_count": 0.0,
                            },
                            "unit": "count",
                        },
                    ),
                ],
                view,
            )

        # Strongest trace: the one with the latest end/start. Open spans keep
        # their start so a live trace is still selected.
        latest_trace_id = max(spans, key=_span_ts)["trace_id"]
        trace = [s for s in spans if s["trace_id"] == latest_trace_id]
        latest_span = max(trace, key=_span_ts)
        tools = [s for s in trace if s["name"].startswith("tool.")]
        approvals = [s for s in trace if s["name"].startswith("approval.")]
        api_spans = [s for s in trace if s["name"].startswith(("api.", "llm."))]
        open_tools = [s for s in tools if _is_open(s, now_ns)]
        open_approvals = [s for s in approvals if _is_open(s, now_ns)]
        closed_tools = [s for s in tools if not _is_open(s, now_ns)]
        latest_tool = max(closed_tools, key=_span_ts, default=None)
        latest_approval = max(approvals, key=_span_ts, default=None)
        latest_api = max(api_spans, key=_span_ts, default=None)
        latest_error = max(
            (s for s in trace if s.get("status") == "ERROR"),
            key=_span_ts,
            default=None,
        )
        verification_tool = max(
            (s for s in closed_tools if _is_verification(s)),
            key=_span_ts,
            default=None,
        )
        error_spans = [s for s in trace if s.get("status") == "ERROR"]

        latest_session_id = (
            latest_span.get("session_id")
            or (latest_span.get("attributes") or {}).get("session.id")
            or (latest_span.get("attributes") or {}).get("session_id")
            or (latest_span.get("attributes") or {}).get("gen_ai.conversation.id")
        )
        task_meta, task_reason = self._session_metadata(latest_session_id)

        # Turn/model are display metadata from the trace, not guesses.
        turn: int | None = None
        model: str | None = None
        provider: str | None = None
        for span in reversed(trace):
            attrs = span.get("attributes") or {}
            if turn is None:
                raw_turn = attrs.get("hermes.turn.number")
                parsed_turn = _as_int(raw_turn)
                if parsed_turn is not None:
                    turn = parsed_turn
            if model is None:
                model = attrs.get("gen_ai.request.model") or attrs.get("llm.model_name")
            if provider is None:
                provider = attrs.get("llm.provider")

        latest_end = _span_ts(latest_span)
        age_s = max(0, int((now_s - latest_end / 1_000_000_000))) if latest_end else 0
        if open_tools or open_approvals:
            activity = "ACTIVE"
        elif age_s <= self.activity_window_s:
            activity = "ACTIVE"
        elif age_s <= self.stale_after_s:
            activity = "STALE"
        else:
            activity = "IDLE"

        # ---- lifecycle projection (see module docstring) ----
        if open_approvals:
            lifecycle = "AWAITING_APPROVAL"
            basis = f"{len(open_approvals)} open approval span(s)"
        elif open_tools:
            lifecycle = "EXECUTING"
            basis = f"{len(open_tools)} open tool span(s)"
        elif (
            latest_approval is not None
            and (latest_tool is None or _span_ts(latest_approval) > _span_ts(latest_tool))
        ):
            approval_age = max(0, int((now_s - _span_ts(latest_approval) / 1_000_000_000)))
            if _approval_granted(latest_approval) and approval_age <= self.execution_grace_s:
                lifecycle = "EXECUTING"
                basis = "approval granted; execution span not yet observed within grace"
            elif not _approval_granted(latest_approval):
                lifecycle = "FAILED"
                basis = "approval not granted"
            else:
                lifecycle = "VERIFYING"
                basis = "approval granted; no execution/verification span observed within grace"
        elif latest_tool is not None:
            if _tool_failed(latest_tool):
                lifecycle = "FAILED"
                basis = "latest tool span errored"
            elif _is_verification(latest_tool):
                lifecycle = "COMPLETED"
                basis = "latest tool is a successful verification command"
            else:
                lifecycle = "VERIFYING"
                basis = "tool result without an observed verification command"
        elif latest_api is not None:
            lifecycle = "PLANNING"
            basis = "model call; no tool/approval span in latest trace"
        else:
            lifecycle = "IDLE"
            basis = "no tool/approval/API spans in latest trace"

        # ---------- metadata builders (no command text / no full output) ----------
        def tool_meta(span: dict[str, Any] | None) -> dict | None:
            if span is None:
                return None
            attrs = span.get("attributes") or {}
            return {
                "tool": attrs.get("tool.name") or span["name"].removeprefix("tool."),
                "status": span.get("status"),
                "duration_ms": span.get("duration_ms"),
                "returncode": _as_int(attrs.get("hermes.terminal.returncode")),
                "outcome": attrs.get("hermes.tool.outcome"),
                "result_chars": _as_int(attrs.get("hermes.tool.result.chars")),
                "output_chars": _as_int(attrs.get("hermes.terminal.output.chars")),
                "truncated": bool(
                    attrs.get("hermes.terminal.output.truncated")
                    or attrs.get("hermes.preview.output.truncated")
                ),
                "tool_call_id": attrs.get("gen_ai.tool.call.id"),
                "session_id": attrs.get("session.id") or span.get("session_id"),
                "start": _iso_ns(span.get("start_ns")),
                "end": _iso_ns(span.get("end_ns")),
                "command_preview": (
                    _preview(attrs.get("hermes.tool.command") or attrs.get("hermes.terminal.command"))
                    if _is_terminal(span)
                    else None
                ),
                **({"error_message": attrs.get("error.message")} if span.get("status") == "ERROR" else {}),
            }

        def approval_meta(span: dict[str, Any] | None) -> dict | None:
            if span is None:
                return None
            attrs = span.get("attributes") or {}
            name = span.get("name") or ""
            pattern = attrs.get("hermes.approval.pattern_key")
            if not pattern and name.startswith("approval."):
                pattern = name.removeprefix("approval.")
            return {
                "pattern_key": pattern,
                "choice": attrs.get("hermes.approval.choice"),
                "granted": _as_bool(attrs.get("hermes.approval.granted")),
                "timed_out": _as_bool(attrs.get("hermes.approval.timed_out")),
                "decided_by": attrs.get("hermes.approval.decided_by"),
                "duration_ms": attrs.get("hermes.approval.duration_ms", span.get("duration_ms")),
                "surface": attrs.get("hermes.approval.surface"),
                "tool_call_id": attrs.get("gen_ai.tool.call.id"),
                "conversation_id": attrs.get("gen_ai.conversation.id") or span.get("session_id"),
                "start": _iso_ns(span.get("start_ns")),
                "end": _iso_ns(span.get("end_ns")),
                # Deliberately not included: hermes.approval.command (full
                # shell text). The pattern key + decision is the audit surface.
            }

        def error_meta(span: dict[str, Any] | None) -> dict | None:
            if span is None:
                return None
            attrs = span.get("attributes") or {}
            return {
                "name": span.get("name"),
                "status": span.get("status"),
                "duration_ms": span.get("duration_ms"),
                "tool": attrs.get("tool.name")
                or (span["name"].removeprefix("tool.") if span["name"].startswith("tool.") else None),
                "returncode": _as_int(attrs.get("hermes.terminal.returncode")),
                "session_id": attrs.get("session.id") or span.get("session_id"),
                "start": _iso_ns(span.get("start_ns")),
                "end": _iso_ns(span.get("end_ns")),
                "error_message": attrs.get("error.message"),
            }

        def recent_approvals(limit: int = 5) -> list[dict]:
            return [
                approval_meta(s)
                for s in sorted(approvals, key=_span_ts, reverse=True)[:limit]
                if s is not None
            ]

        view = {
            "source": self.name,
            "freshness": "MEASURED",
            "state": activity,
            "lifecycle": lifecycle,
            "basis": basis,
            "updated_at": _iso_ns(latest_end) if latest_end else _iso_ns(now_ns),
            "age_s": age_s,
            "task": (
                {
                    "session_id": latest_session_id,
                    "title": (task_meta or {}).get("title"),
                    "model": model,
                    "provider": provider,
                    "turn": turn,
                    "started_at": (task_meta or {}).get("started_at"),
                    "last_activity_at": (task_meta or {}).get("last_activity_at"),
                    "message_count": (task_meta or {}).get("message_count"),
                    "tool_call_count": (task_meta or {}).get("tool_call_count"),
                    "last_activity_description": (task_meta or {}).get(
                        "last_activity_description"
                    ),
                    "reason": task_reason,
                }
                if latest_session_id
                else None
            ),
            "plan_step": {
                "value": None,
                "status": "unavailable",
                "reason": "Hermes does not expose a plan-step field; not inferred",
            },
            "tool_executing": tool_meta(open_tools[0] if open_tools else None),
            "tool_result": tool_meta(latest_tool),
            "approvals": {
                "latest": approval_meta(latest_approval),
                "recent": recent_approvals(),
                "pending": len(open_approvals),
                "count": len(approvals),
                "reason": None if approvals else "no approval spans in latest trace",
            },
            "verification": {
                "latest": tool_meta(verification_tool),
                "reason": None
                if verification_tool is not None
                else "no successful verification command observed in latest trace",
            },
            "errors": {
                "latest": error_meta(latest_error),
                "count": len(error_spans),
                "retry_count": None,
                "retry_reason": "Hermes OTel does not expose retry attempt metadata",
                "reason": None if error_spans else "no ERROR spans in latest trace",
            },
        }

        envelopes = [
            envelope(
                "state",
                Kind.state,
                view,
                severity=(
                    Severity.crit
                    if lifecycle == "FAILED"
                    else Severity.warn
                    if lifecycle in {"VERIFYING", "AWAITING_APPROVAL"}
                    else Severity.info
                    if lifecycle in {"EXECUTING", "PLANNING"}
                    else Severity.ok
                ),
            ),
            envelope(
                "approvals",
                Kind.state,
                {
                    "latest": view["approvals"]["latest"],
                    "recent": view["approvals"]["recent"],
                    "pending": view["approvals"]["pending"],
                    "count": view["approvals"]["count"],
                    "reason": view["approvals"]["reason"],
                },
                severity=Severity.warn if view["approvals"]["pending"] else Severity.none,
            ),
            envelope(
                "tool",
                Kind.state,
                {
                    "executing": view["tool_executing"],
                    "result": view["tool_result"],
                },
                severity=Severity.warn
                if view["tool_result"] is not None
                and view["tool_result"].get("status") == "ERROR"
                else Severity.none,
            ),
            envelope(
                "verification",
                Kind.state,
                {
                    "latest": view["verification"]["latest"],
                    "reason": view["verification"]["reason"],
                },
                severity=Severity.ok if verification_tool is not None else Severity.warn,
            ),
            envelope(
                "errors",
                Kind.state,
                {
                    "latest": view["errors"]["latest"],
                    "count": view["errors"]["count"],
                    "retry_count": view["errors"]["retry_count"],
                    "retry_reason": view["errors"]["retry_reason"],
                    "reason": view["errors"]["reason"],
                },
                severity=Severity.crit if view["errors"]["count"] else Severity.none,
            ),
            envelope(
                "metrics",
                Kind.metric,
                {
                    "values": {
                        "tool_count": float(len(tools)),
                        "approval_count": float(len(approvals)),
                        "pending_approvals": float(len(open_approvals)),
                        "error_count": float(len(error_spans)),
                        "verification_found": 1.0 if verification_tool is not None else 0.0,
                    },
                    "unit": "count",
                },
            ),
        ]

        # A missing/unreadable session store is a real gap in task metadata,
        # not a reason to fabricate a title. Keep the source partial so the UI
        # shows why the task block is unavailable.
        if latest_session_id and task_meta is None:
            envelopes.append(
                envelope(
                    "task",
                    Kind.state,
                    {"session_id": latest_session_id, "task": None, "reason": task_reason},
                    freshness=Freshness.UNAVAILABLE,
                    severity=Severity.warn,
                    reason=task_reason or "task metadata unavailable",
                )
            )
        return envelopes, view

    # ------------------------------------------------------------------- API
    def poll(self) -> list[Envelope]:
        envelopes, view = self._collect()
        self._last_view = view
        return envelopes

    def view(self) -> dict | None:
        if self._last_view is None:
            _, self._last_view = self._collect()
        return self._last_view