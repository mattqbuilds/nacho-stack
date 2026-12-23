"""Host hardware adapter — CPU, RAM, load and sensor availability (doc 06 §5).

Real probes only. psutil is read-only and cheap; no root, no hwmod access.
A missing sensor bus is reported as an UNAVAILABLE state with a reason, never
as zero degrees or "OK".
"""
from __future__ import annotations

import psutil
from datetime import datetime, timezone

from rocky_ops.adapters.base import Adapter
from rocky_ops.envelope import Domain, Envelope, Freshness, Kind, Severity

_GIB = 1024 ** 3


def _now() -> datetime:
    return datetime.now(timezone.utc)


class HostMetricsAdapter(Adapter):
    name = "host"
    cadence_s = 2.0

    def poll(self) -> list[Envelope]:
        now = _now()
        bucket = int(now.timestamp())
        cpu_pct = float(psutil.cpu_percent(interval=0.1))
        load1, load5, load15 = psutil.getloadavg()
        vm = psutil.virtual_memory()
        swap = psutil.swap_memory()

        envs = [
            Envelope(
                id=f"host.cpu:{bucket}",
                ts=now,
                domain=Domain.hardware,
                kind=Kind.metric,
                source=self.name,
                freshness=Freshness.MEASURED,
                subject="host.cpu",
                payload={
                    "values": {
                        "cpu_percent": cpu_pct,
                        "load1": float(load1),
                        "load5": float(load5),
                        "load15": float(load15),
                        "cpu_count": float(psutil.cpu_count() or 0),
                    },
                    "unit": "percent/load/count",
                },
            ),
            Envelope(
                id=f"host.ram:{bucket}",
                ts=now,
                domain=Domain.hardware,
                kind=Kind.metric,
                source=self.name,
                freshness=Freshness.MEASURED,
                subject="host.ram",
                payload={
                    "values": {
                        "ram_used_gb": vm.used / _GIB,
                        "ram_total_gb": vm.total / _GIB,
                        "ram_available_gb": vm.available / _GIB,
                        "swap_used_gb": swap.used / _GIB,
                        "swap_total_gb": swap.total / _GIB,
                    },
                    "unit": "GB",
                },
            ),
        ]

        sensors = psutil.sensors_temperatures()
        if sensors:
            values: dict[str, float] = {}
            for chip, entries in sensors.items():
                for entry in entries:
                    label = f"{chip}.{entry.label or 'temp'}"
                    if entry.current is not None:
                        values[label] = float(entry.current)
            if values:
                envs.append(
                    Envelope(
                        id=f"host.sensors:{bucket}",
                        ts=now,
                        domain=Domain.hardware,
                        kind=Kind.metric,
                        source=self.name,
                        freshness=Freshness.MEASURED,
                        subject="host.sensors",
                        payload={"values": values, "unit": "C"},
                    )
                )
            else:
                envs.append(
                    Envelope(
                        id=f"host.sensors:{bucket}",
                        ts=now,
                        domain=Domain.hardware,
                        kind=Kind.state,
                        source=self.name,
                        freshness=Freshness.MEASURED,
                        severity=Severity.warn,
                        subject="host.sensors",
                        payload={
                            "state": "unavailable",
                            "phase": "sensor bus present but no temperature readings",
                        },
                    )
                )
        else:
            envs.append(
                Envelope(
                    id=f"host.sensors:{bucket}",
                    ts=now,
                    domain=Domain.hardware,
                    kind=Kind.state,
                    source=self.name,
                    freshness=Freshness.UNAVAILABLE,
                    severity=Severity.warn,
                    subject="host.sensors",
                    reason="psutil.sensors_temperatures() returned no entries; "
                    "no sensor exposure on this host",
                    payload={
                        "state": "unavailable",
                        "phase": "no sensor bus",
                    },
                )
            )
        return envs