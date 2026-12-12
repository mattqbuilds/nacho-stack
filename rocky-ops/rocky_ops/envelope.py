"""Envelope models — doc 06 §1 (Backend Event Schema).

Single normalized shape for every telemetry item the bridge emits.
Integrity rules enforced here (doc 06 §6):
  - freshness UNAVAILABLE/STALE REQUIRES a non-null reason
  - payloads are validated per kind via validate_payload()
  - invalid payloads are dropped + logged to the 'system' domain (Phase 2 bus)
"""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, model_validator


class Domain(str, Enum):
    llm = "llm"
    hardware = "hardware"
    voice = "voice"
    vision = "vision"
    agent = "agent"
    service = "service"
    approval = "approval"
    alert = "alert"
    system = "system"


class Kind(str, Enum):
    metric = "metric"
    state = "state"
    event = "event"
    alert = "alert"
    approval = "approval"


class Freshness(str, Enum):
    MEASURED = "MEASURED"
    DERIVED = "DERIVED"
    ESTIMATED = "ESTIMATED"
    HISTORICAL = "HISTORICAL"
    STALE = "STALE"
    UNAVAILABLE = "UNAVAILABLE"


class Severity(str, Enum):
    info = "info"
    ok = "ok"
    warn = "warn"
    crit = "crit"
    none = "none"


class MetricPayload(BaseModel):
    values: dict[str, float]
    unit: str | None = None
    derived_from: list[str] = []


class StatePayload(BaseModel):
    state: str
    phase: str | None = None
    since: str | None = None


class EventPayload(BaseModel):
    """Tool-operation record (doc 06 §1, spec §8)."""

    tool: str
    operation: str
    args: dict[str, Any] = {}
    result: Any = None
    duration_ms: int | None = None
    error: dict[str, Any] | None = None
    resources: list[str] = []
    verification: Literal["pass", "fail", "pending", "na"] = "na"
    evidence: list[str] = []


class AlertPayload(BaseModel):
    severity: Literal["warn", "crit"]
    title: str
    detail: str = ""
    ack: bool = False


class ApprovalPayload(BaseModel):
    action: str
    params: dict[str, Any] = {}
    risk: Literal["low", "high"]
    requested_by: str | None = None
    status: Literal["pending", "approved", "rejected", "expired"] = "pending"
    decided_by: str | None = None


PAYLOAD_MODELS: dict[Kind, type[BaseModel]] = {
    Kind.metric: MetricPayload,
    Kind.state: StatePayload,
    Kind.event: EventPayload,
    Kind.alert: AlertPayload,
    Kind.approval: ApprovalPayload,
}


class Envelope(BaseModel):
    id: str
    ts: datetime
    domain: Domain
    kind: Kind
    source: str
    freshness: Freshness
    severity: Severity = Severity.none
    subject: str | None = None
    payload: dict[str, Any] = {}
    reason: str | None = None

    @model_validator(mode="after")
    def _stale_or_unavailable_requires_reason(self) -> "Envelope":
        if self.freshness in (Freshness.UNAVAILABLE, Freshness.STALE) and not self.reason:
            raise ValueError(
                "freshness UNAVAILABLE/STALE requires a non-null reason (doc 06 §6.2)")
        return self


def validate_payload(kind: Kind, payload: dict[str, Any]) -> BaseModel:
    """Validate a payload dict against its kind's shape (doc 06 §1).

    Raises pydantic.ValidationError on mismatch — the Phase 2 event bus must
    drop + log invalid payloads to the 'system' domain, never persist them.
    """
    return PAYLOAD_MODELS[kind].model_validate(payload)