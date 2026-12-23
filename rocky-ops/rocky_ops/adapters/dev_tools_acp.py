from __future__ import annotations

from rocky_ops.adapters.base import Adapter


class DevToolsACPAdapter(Adapter):
    """Disabled placeholder.

    No ACP server/IDE bridge is configured. The old implementation returned a
    fabricated task-count metric; that is removed. Register this only with a
    real ACP client that reports its own state.
    """

    name = "dev-tools-acp"
    cadence_s = 2.0

    def poll(self) -> list:
        raise RuntimeError("dev-tools-acp disabled: no ACP bridge configured")