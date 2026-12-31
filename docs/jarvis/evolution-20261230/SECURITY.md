# Gateway & Service Security Review — 2026-12-30

Orchestrator (default Hermes) · evidence: live `ss`, `firewall-cmd`, `stat` output below.

## Findings

### S1 — 0.0.0.0:8742 = **Housemate hub** (corrected 2026-12-30 pass 2; user decision: investigate, don't rebind)

**Correction:** 8742 is NOT the Hermes gateway API. Verified: it serves the **Housemate hub** web app (HTTP 200, `<title>Housemate</title>`, self-signed cert `CN=Housemate hub`, valid Dec 2026–Mar 2029). Owner: hermes gateway process (current pid 158036). The plugin's `core/config.py` sets `DEFAULT_PORT = 8742` (control port 8743, loopback) under `platforms.housemate` — the 0.0.0.0 bind is the plugin's **designed LAN behavior** for room devices, not a gateway default.

- **Auth model (verified in `core/hub.py`):** pairing-based. Wrong/absent key → socket closed with 4401; unkeyed devices get a 6-digit pairing code, approved via Desktop Rooms page or `hermes housemate pair`; denied devices get 4403 + deny TTL. The hub HTML itself loads without auth (it's the pairing/rooms UI), but device connections require pairing approval.
- **Firewall:** FedoraWorkstation zone, no open ports, no 8742 rule; full nft ruleset not enumerable without root (`Operation not permitted`) — zone config is the best available evidence.
- **Reachability:** responds 200 via LAN IP `192.168.0.32:8742` from this host (local stack path). True external (another machine) reachability is **unverified** — one-liner for Nacho from a phone/laptop: `curl -sk https://192.168.0.32:8742/ -o /dev/null -w '%{http_code}\n'` (200 = reachable; connection refused/timeout = firewall blocks).
- **Verdict:** bind is intentional by design + pairing auth exists → **no change made** (per user decision). Residual risk: LAN devices can request pairing codes; approval is owner-gated. If external exposure is ever observed, re-test the firewall one-liner first.

### S2 — Telemetry stores: verified state (2026-12-30 pass 2; user decision: hold deletion)

- **`hermes_otel_live.db` (525 MB) — DORMANT 1.x leftover, confirmed:** main file + WAL both dated Dec 23 07:38/08:11; `lsof` shows **no process holds it** (only `hermes_otel_local.db` is held, by gateway pid 158036). Contents: 2,032 events (1,017 spans + 1,015 metrics), avg payload **248 KB/event, max 7.6 MB** — i.e., full-content 1.x-era telemetry. **No backup exists** for this file (state.db has `.bak` files; otel does not). No retention/prune policy found in the otel plugin config.
- **`hermes_otel_local.db` (543 MB + 35 MB WAL) — ACTIVE 2.0 store:** 128k events, current timestamps, includes `chat /models/...` and `hermes.logical_llm_call` spans. `content_capture` has **no explicit override** in config.yaml → running at plugin default **`full`** (every prompt/response stored unclipped; `preview` clips to 1,200 chars per plugin.yaml).
- **Recommendation (unchanged, now evidence-backed):** set `content_capture: preview` — reversible config change, preserves span/metric debugging value, cuts prompt-content-at-rest from unclipped to 1,200-char previews. Deletion of `live.db` remains **on hold** per user decision; when authorized, the clean path is the otel plugin's own `old-store --delete` (or `rm` the three files while Hermes is stopped — it is not open by anything).

### S3 — 8083 LAN proxy is intentional (INFO)

- `socat` binds `192.168.0.32:8083 → 127.0.0.1:8082` (jarvis-8083-proxy.service). Documented in the mission history as the LAN inference path for other devices. Accepted risk, LAN-only, no auth on the proxy — noted: anything on the LAN can use the inference endpoint. If that is not desired, add firewall restriction or auth in front.

### S4 — Secret file permissions OK (PASS)

- `~/.hermes/.env` → `600 nacho:nacho`; `~/.hermes/config.yaml` → `600 nacho:nacho`.
- `HONCHO_AUTH` token in `.env` is **invalid** (verified against Honcho API) and the MCP server consuming it was removed 2026-12-30 (D2). Dead secret remains in `.env`; harmless, can be rotated/removed by user at leisure.

### S5 — Stale `qwen4-8081` container (PASS — retained per D8)

- Exited cleanly (exit 0), no runtime resource use, no network exposure while stopped. Owned by the documented OpenJarvis rollout; OpenJarvis config still references `:8081`. Retain; removal only via user decision (frees ~32 GiB).

### S6 — Other listeners (PASS)

- Production inference `127.0.0.1:8082` (pasta) — loopback only ✓
- Agent Zero `127.0.0.1:5080` — loopback only ✓
- navidrome/jellyfin on 0.0.0.0 — pre-existing media stack, out of mission scope; listed for completeness.

## Summary

| ID | Severity | Status |
|----|----------|--------|
| S1 8742 = Housemate hub | LOW (corrected) | investigated per user decision; pairing auth verified; bind intentional by design; external-reachability one-liner provided |
| S2 otel stores | MEDIUM→managed | live.db verified dormant (no process, Dec 23), no backup; deletion ON HOLD per user; content_capture=preview recommended |
| S3 8083 LAN proxy | INFO | accepted, documented |
| S4 secret perms | PASS | verified 600 |
| S5 stale container | PASS | retained per D8 |
| S6 other listeners | PASS | loopback-only where expected |

No changes made without authorization; all items are either verified-clean or flagged for user decision.