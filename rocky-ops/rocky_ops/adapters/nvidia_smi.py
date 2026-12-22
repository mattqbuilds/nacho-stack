from __future__ import annotations
from typing import List
from datetime import datetime, timezone
import subprocess
import json
from rocky_ops.adapters.base import Adapter
from rocky_ops.envelope import Envelope, Domain, Kind, Freshness, Severity

class NvidiaSmiAdapter(Adapter):
    name = "nvidia-smi"
    cadence_s = 5.0

    def poll(self) -> list[Envelope]:
        try:
            # Query nvidia-smi for GPU info in JSON format
            # We want utilization, memory, and temperature
            cmd = ["nvidia-smi", "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu", "--format=csv,noheader,nounits"]
            result = subprocess.check_output(cmd, text=True).strip().split('\n')
            
            envelopes = []
            for line in result:
                parts = line.split(',')
                if len(parts) >= 5:
                    name, util, used, total, temp = parts
                    
                    # Create metric for utilization
                    envelopes.append(Envelope(
                        id=f"nvidia-smi-{datetime.now(timezone.utc).timestamp()}",
                        ts=datetime.now(timezone.utc),
                        domain=Domain.hardware,
                        kind=Kind.metric,
                        source=self.name,
                        freshness=Freshness.MEASURED,
                        severity=Severity.ok,
                        subject=f"GPU {name}",
                        payload={
                            "values": {
                                "utilization": float(util),
                                "memory_used": float(used),
                                "memory_total": float(total),
                                "temperature": float(temp)
                            },
                            "unit": "percent/MB"
                        }
                    ))
            return envelopes
        except Exception as exc:
            # This will be caught by the runner and degrade to STALE
            raise RuntimeError(f"Nvidia-smi query failed: {exc}")

    def view(self) -> dict | None:
        # Optional richer projection
        return {"summary": "GPU utilization and memory status"}
