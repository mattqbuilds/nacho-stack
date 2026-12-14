"""Adapter interface — doc 06 §5.

Each adapter polls (or watches) one real source and emits validated
Envelopes. Implementations arrive in Phase 2+ per doc 07/08:
strata_metrics, strata_health, nvidia_smi, voice_health, voice_events,
gateway_state, hermes_logs, health_watch, kanban, hermes_state, cron.

Contract: poll() raises on source failure. The runner (Phase 2 bus) catches
it and degrades the adapter's subjects to STALE with a reason — an adapter
must NEVER fabricate data and must never crash the backend.
"""
from __future__ import annotations

from abc import ABC, abstractmethod

from rocky_ops.envelope import Envelope


class Adapter(ABC):
    #: unique adapter name, also used as envelope `source` prefix
    name: str = "adapter"
    #: poll cadence in seconds (doc 08 §4)
    cadence_s: float = 5.0

    @abstractmethod
    def poll(self) -> list[Envelope]:
        """Return envelopes for this cycle. Raise on source failure."""
        raise NotImplementedError

    def view(self) -> dict | None:
        """Optional richer projection for /api/snapshot (doc 07 Phase 1).

        Adapters whose envelopes carry everything the UI needs leave this at
        None; kanban-style adapters override it to expose titles/assignees
        that the schema-strict StatePayload cannot carry.
        """
        return None