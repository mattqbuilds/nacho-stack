from __future__ import annotations

from rocky_ops.adapters.base import Adapter


class MessagingGatewayAdapter(Adapter):
    """Disabled placeholder.

    No Discord/Telegram token or gateway URL is configured. The old
    implementation returned fabricated notification payloads and then crashed
    on an invalid enum attribute; that behavior is removed. Register only with
    a real gateway client.
    """

    name = "messaging-gateway"
    cadence_s = 3.0

    def poll(self) -> list:
        raise RuntimeError("messaging-gateway disabled: no credentials/endpoints configured")