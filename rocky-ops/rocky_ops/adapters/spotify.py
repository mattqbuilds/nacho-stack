from __future__ import annotations

from rocky_ops.adapters.base import Adapter


class SpotifyAdapter(Adapter):
    """Disabled placeholder.

    No Spotify OAuth/device integration is configured. The old adapter returned
    a fabricated track payload; that is removed. Register only with a real
    Spotify client that reports its own playback state.
    """

    name = "spotify"
    cadence_s = 10.0

    def poll(self) -> list:
        raise RuntimeError("spotify disabled: no OAuth/device integration configured")