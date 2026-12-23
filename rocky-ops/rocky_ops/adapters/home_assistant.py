from __future__ import annotations

from rocky_ops.adapters.base import Adapter


class HomeAssistantAdapter(Adapter):
    """Disabled placeholder.

    No Home Assistant URL/token is configured. The old adapter returned
    fabricated light/switch states; that is removed. Register only with a real
    HA integration that reports its own states.
    """

    name = "home-assistant"
    cadence_s = 5.0

    def poll(self) -> list:
        raise RuntimeError("home-assistant disabled: no integration URL/token configured")