"""NVIDIA GPU adapter — per-GPU utilization, VRAM, temperature and power.

Runs `nvidia-smi` directly; no daemon, no cloud. Missing values (reported as
N/A by the driver, e.g. power on some virtual GPUs) become an explicit UNAVAILABLE
state with a reason instead of zero.
"""
from __future__ import annotations

import subprocess
from datetime import datetime, timezone

from rocky_ops.adapters.base import Adapter
from rocky_ops.envelope import Domain, Envelope, Freshness, Kind, Severity

_QUERY = (
    "index,name,utilization.gpu,memory.used,memory.total,"
    "temperature.gpu,power.draw,power.limit"
)


def _num(raw: str) -> float | None:
    try:
        return float(raw.strip())
    except (TypeError, ValueError):
        return None


class NvidiaSmiAdapter(Adapter):
    name = "nvidia-smi"
    cadence_s = 2.0

    def poll(self) -> list[Envelope]:
        try:
            out = subprocess.check_output(
                ["nvidia-smi", f"--query-gpu={_QUERY}", "--format=csv,noheader,nounits"],
                text=True,
                timeout=5,
            )
        except FileNotFoundError as exc:
            raise RuntimeError("nvidia-smi not found on PATH") from exc
        except subprocess.SubprocessError as exc:
            raise RuntimeError(f"nvidia-smi failed: {exc}") from exc

        now = datetime.now(timezone.utc)
        bucket = int(now.timestamp())
        envs: list[Envelope] = []
        for line in out.splitlines():
            parts = [p.strip() for p in line.split(",")]
            if len(parts) < 8:
                raise RuntimeError(f"unexpected nvidia-smi row: {line!r}")
            index, name, util, used, total, temp, power_draw, power_limit = parts[:8]
            idx = index.lstrip("#")
            subject = f"gpu[{idx}] {name}"

            values = {
                "utilization_percent": _num(util),
                "memory_used_mib": _num(used),
                "memory_total_mib": _num(total),
                "temperature_c": _num(temp),
            }
            values = {k: v for k, v in values.items() if v is not None}
            if not values:
                raise RuntimeError(f"nvidia-smi returned no usable telemetry for {subject}")
            envs.append(
                Envelope(
                    id=f"nvidia-smi:{idx}:{bucket}",
                    ts=now,
                    domain=Domain.hardware,
                    kind=Kind.metric,
                    source=self.name,
                    freshness=Freshness.MEASURED,
                    subject=subject,
                    payload={"values": values, "unit": "percent/MiB/C"},
                )
            )

            draw = _num(power_draw)
            limit = _num(power_limit)
            if draw is not None and limit is not None:
                envs.append(
                    Envelope(
                        id=f"nvidia-smi:{idx}:power:{bucket}",
                        ts=now,
                        domain=Domain.hardware,
                        kind=Kind.metric,
                        source=self.name,
                        freshness=Freshness.MEASURED,
                        subject=f"{subject} power",
                        payload={
                            "values": {
                                "power_draw_w": draw,
                                "power_limit_w": limit,
                            },
                            "unit": "W",
                        },
                    )
                )
            else:
                envs.append(
                    Envelope(
                        id=f"nvidia-smi:{idx}:power:{bucket}",
                        ts=now,
                        domain=Domain.hardware,
                        kind=Kind.state,
                        source=self.name,
                        freshness=Freshness.UNAVAILABLE,
                        severity=Severity.warn,
                        subject=f"{subject} power",
                        reason="nvidia-smi reported N/A for power.draw/power.limit",
                        payload={"state": "unavailable", "phase": "power telemetry unavailable"},
                    )
                )
        return envs