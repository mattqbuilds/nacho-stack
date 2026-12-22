# FAILOVER.md — controlled fallback and restoration

Invariant: **the primary and fallback are never loaded on the 3060 at the same time.** The failover procedure stops Strata before starting Gemma. Hermes' fallback entry is a client-side path only; an operator or script must perform the service swap.

## Pre-flight

Record the managed runtime identity so a stop cannot touch a different instance:

```bash
strata runtime status --profile launch-jarvis-primary --json
```

Expected fields: `state: ready`, `owner_id`, `instance_id`, `api_url: http://127.0.0.1:8080`.

Also confirm the fallback service is stopped and port 8080 is owned by Strata:

```bash
ss -ltnp | grep ':8080'
systemctl --user is-active llama-gemma.service
```

## Failover to Gemma

1. Stop the primary with ownership guards:

```bash
strata runtime stop --profile launch-jarvis-primary \
  --if-owner-id <owner_id> --if-instance-id <instance_id> --wait 60
```

2. Confirm the port is free and the 3060 is released:

```bash
sleep 5
ss -ltnp | grep ':8080' || echo '8080 free'
nvidia-smi --query-gpu=index,memory.used --format=csv,noheader
```

3. Start the fallback:

```bash
systemctl --user start llama-gemma.service
```

4. Wait for the endpoint and model, then load it with a real request (lazy loading):

```bash
curl -sS --max-time 10 http://127.0.0.1:8080/v1/models | jq '.data[0] | {id, context_length, status}'
```

5. Verify Hermes falls back. A simple query should activate the Gemma entry:

```bash
hermes chat -q 'Reply with exactly: FALLBACK OK' --oneshot --yolo -Q
grep -E 'Fallback activated' ~/.hermes/logs/agent.log | tail -3
```

Expected: `Fallback activated: qwen4-35b-a3b-compact → google/gemma-4-12B-it-qat-q4_0-gguf:Q4_0`.

## Measured results (2026-12-22)

| State | GPU 0 (3060 Ti) | GPU 1 (3060 12GB) | Port 8080 |
|---|---|---|---|
| Strata primary only | ~3,166 MiB (desktop) | ~11,173 MiB (model) | Qwen4 65,536 |
| Gemma fallback only (Strata stopped) | ~6,264 MiB (model) | ~6,395 MiB (model) | Gemma, lazy-loaded |
| Both simultaneously | not permitted | not permitted | — |

Failover caused no VRAM contention because the primary was stopped first. Restore returns the primary to ~11.2 GB on the 3060 and Gemma to idle.

## Restore primary

1. Stop Gemma:

```bash
systemctl --user stop llama-gemma.service
sleep 8
ss -ltnp | grep ':8080' || echo '8080 free'
nvidia-smi --query-gpu=index,memory.used --format=csv,noheader
```

2. Start the managed Strata runtime:

```bash
strata runtime start --profile launch-jarvis-primary --wait 600
```

3. Verify:

```bash
strata runtime status --profile launch-jarvis-primary --json
curl -sS http://127.0.0.1:8080/v1/models | jq '.data[0] | {id, context_length, status}'
```

Expected: `state: ready`, model `qwen4-35b-a3b-compact`, `context_length: 65536`, `status: loaded`.

4. Verify Hermes is on the primary (no fallback line for the new session):

```bash
hermes chat -q 'Reply with exactly: PRIMARY OK' --oneshot --yolo -Q
grep -E 'model=qwen4-35b-a3b-compact' ~/.hermes/logs/agent.log | tail -2
```

## If the port is busy or VRAM is not released

- Wait for the runtime stop to finish (`--wait 60`); check `strata runtime status`.
- If a stale llama process holds the port, stop the unit and confirm the process exits before starting Strata.
- If the 3060 still shows model memory after Strata stops, wait for the engine to tear down; do not start Gemma until the port is free and memory is released.
- If Gemma returns a 400 about context size, confirm the serving context is 65,536 (`/v1/models` or the unit arguments).

## Configuration rollback

Backups are in `backups/jarvis-2026-12-22/`:

- `hermes-config.yaml.bak`, `hermes-env.bak`
- `llama-gemma.service.bak`, `service.json.bak`
- `llama-gemma.service.32k.bak`, `service.json.32k.bak` (pre-context-change)

Rollback is stop/start order-dependent: stop Strata, restore the Gemma unit/service files, `systemctl --user daemon-reload`, start Gemma. Restoring the Hermes config reverts the primary/fallback settings; keep the JARVIS docs as the reference for re-applying them.