# PROJECT NACHO — ARCHITECTURE

> **Historical Phase 2 record.** The current live runtime is raw `llama.cpp` Q4_K_XL on `:8082`, not Strata. See `README.md` §Corrected live architecture and `docs/jarvis/phase5/03-target-roadmap-acceptance.md` §5.2. This file is retained for historical traceability; those are authoritative for the current architecture.

**Updated:** 2026-12-27T01:35:55Z
**Principle:** one coherent assistant, Hermes primary; Agent Zero isolated specialist; existing Qwen4 backend reused. No duplicate inference service.

## Logical view

```
┌──────────────────────────────────────────────────────────────┐
│ Host: Bazzite / KDE Plasma / Ryzen 5 5600X / 64 GiB           │
│                                                              │
│  Hermes gateway :8742 (primary entry, messaging)              │
│        │                                                     │
│        ▼                                                     │
│  Hermes agent ── memory, skills, planning, tools, voice hooks │
│        │                                                     │
│        ▼                                                     │
│  Strata / Qwen4-35B-A3B Compact ── :8082, 131,072 ctx        │
│        ▲                     GPU1 RTX 3060 12 GiB             │
│        │                                                     │
│  Agent Zero container (Podman rootless) :5080 on loopback     │
│    ├─ sandbox /a0/usr  ← /var/srv/archive/ai/a0/usr           │
│    ├─ browser / file / terminal tools (sandboxed)              │
│    └─ model preset → http://host.docker.internal:8082/v1       │
│        ▲                                                     │
│        │ A0 CLI v2.17 (host connector)                        │
│        └─ F3 file rw / F4 code exec / /computer-use            │
│                                                              │
│  Samba :445 (LAN) — media share, preserved                    │
└──────────────────────────────────────────────────────────────┘
```

GPU 0 (RTX 3060 Ti 8 GiB) drives the three monitors and desktop. GPU 1 (RTX 3060 12 GiB) is reserved for Qwen4 and is not used for display. Agent Zero is CPU/container work plus API calls to Qwen4; it does not load a second model onto GPU 1.

## Responsibilities

**Hermes Agent — primary**
- Persistent memory, long-term project context, skills/procedures.
- Planning, task orchestration, web research, tool execution, scheduling.
- Messaging gateway on `:8742`, desktop/TUI entry, ACP/API surfaces.
- Voice integration points exist; the live microphone/speaker pipeline is not wired in this build.
- Must remain the primary entry point. It is not reinstalled or replaced.

**Agent Zero — isolated specialist**
- Browser automation, local terminal/file work, multi-step computer workflows inside its container.
- Computer-use/desktop control only when the A0 CLI host connector enables it (`/computer-use on`), with explicit toggles and scope limits.
- Owns its sandbox and persistent `/a0/usr` workspace; model calls go to Strata/Qwen4.
- Is callable as a specialist via the A0 CLI (`a0 headless`) and interactively via `a0`.

**Strata / Qwen4 — shared inference backend**
- Qwen4-35B-A3B Compact, 131,072 context, KV int8, spec 2, vision, GPU 1.
- Serves Hermes and Agent Zero over OpenAI-compatible HTTP on `:8082`.
- Currently bound to `0.0.0.0:8082` so the rootless Podman container can reach it through `host.docker.internal`. Loopback also works for Hermes. This is a LAN-reachable bind, not an internet-facing one; see SECURITY.md.

**A0 CLI — host connector**
- Installed on the host (`~/.local/bin/a0`, v2.17).
- Connects to the Agent Zero UI/Web API; exposes host file read/write (`F3`) and remote code execution (`F4`) only when toggled, and desktop control via `/computer-use`.
- In the tested state, `F3`/`F4` are off and computer use is off. Host access is explicit and reversible.

## Data flows

1. **Primary chat:** user → Hermes gateway/TUI → Hermes agent → Qwen4 on `:8082` → response. Memory/skills are loaded by Hermes; no model duplication.
2. **Delegation:** Hermes → `a0 --host http://127.0.0.1:5080 headless --new-chat --output jsonl --print "<task>"` → Agent Zero → its tools/sandbox → Qwen4 on `:8082` → JSONL result back to Hermes. This is the verified specialist path.
3. **Interactive computer use:** user → `a0` TUI → Agent Zero → host connector (`/computer-use on`) → desktop/keyboard/window actions → result. Host access is off by default; the test enabled it, completed one Kate operation, and disabled it.
4. **Browser:** Agent Zero browser tool inside the container (tested on `https://example.com`) or host-browser mode via `/browser host` when explicitly configured. The tested path used the container browser.
5. **Voice:** TTS/STT engines inside the container (Kokoro/Whisper) via terminal tools; file-based round trip verified. Live mic/speaker audio is not wired.

## Integration decisions

- **Verified integration, not invented:** the A0 CLI is the documented host connector. `a0 headless` is the non-interactive delegation command; `/computer-use` and `/browser` are documented interactive commands. No custom MCP server or undocumented API was fabricated.
- **Model routing:** both Hermes and Agent Zero use the same Qwen4 model/backend. Agent Zero's Default preset was corrected to the local `api_base` and 131,072 ctx; without that, litellm defaulted to OpenAI and returned 401.
- **No second inference server:** installing another server/model would duplicate VRAM/CPU work and contend with Qwen4 on the 12 GiB card. NemoChonk Ultra remains deferred.
- **Isolation boundary:** Agent Zero runs in a rootless container; host access is opt-in via F3/F4 and `/computer-use`. The container's `/a0/usr` is the only bind-mounted workspace; the host connector workspace is `/var/srv/archive/ai/a0-host`.
- **Persistence:** Agent Zero data/config/conversations live in the bind-mounted `/a0/usr`; the container restarts with `unless-stopped`. The preset file is inside that persistent tree. Strata is a host process; its profile is backed up, but the `:8082` runtime is currently manual and not boot-enabled (see RESIDUAL RISKS).

## Resource allocation

- GPU 0: desktop/compositor/monitors; not used for inference.
- GPU 1: Qwen4 (~11.1–11.2 GiB of 12 GiB while loaded); no simultaneous second model.
- CPU/RAM: Agent Zero container and Kokoro/Whisper voice work are CPU-bound; 64 GiB host RAM is ample. The voice test used CPU engines.
- Context: 131,072 for both Hermes and Agent Zero Default preset. The 200K–225K objective remains unmet because the engine max is 131,072.
- Quantization: Qwen4 Compact is a Q4-style pack; the MISSION 4-bit floor is enforced by manifest/tensor inspection, not filenames. No sub-4-bit model was used.

## Failure modes / behavior

| Failure | Effect | Behavior |
|---|---|---|
| Strata `:8082` down | Hermes and Agent Zero cannot infer | Hermes recovers/compresses or reports; Agent Zero delegation fails. Restart profile from backup. |
| Agent Zero container down | Specialist unavailable; Hermes primary still works | Container restart policy `unless-stopped`; restart manually if needed. |
| A0 CLI not connected | Delegation/computer use unavailable | Sandboxed browser/file/terminal still works via UI; host actions unavailable. |
| F3/F4 off | No host file/code exec | Agent Zero stays in sandbox; use CLI toggles for a specific task. |
| Computer use on/off | Desktop control risk | Explicit `/computer-use on|off`; off after tests. |
| 8082 down for container | Agent Zero model calls fail | Fix Strata first; do not start a second server. |

## Persistence / boot notes

- Agent Zero container: `restart: unless-stopped`, bind mount `/var/srv/archive/ai/a0/usr` → `/a0/usr`, UI `127.0.0.1:5080`.
- A0 CLI: host binary in `~/.local/bin/a0`; no service required for ad-hoc use.
- Strata `:8082`: currently started manually from profile `jarvis-qwen4-8082`; not boot-enabled. A systemd user unit can be created, but starting it while the server is live would restart the instance. This is a residual risk after reboot.
- Samba, Hermes gateway, and display settings were not changed.

## Phase 2 — Integration and runtime topology (actual)

**Hermes → Agent Zero delegation.** Verified through Hermes's terminal tool invoking the documented A0 CLI:

```
/var/home/nacho/.local/bin/a0 --host http://127.0.0.1:5080 headless \
  --new-chat --output jsonl --print "<task>"
```

Hermes plans, runs only that command, and retrieves the JSONL/final result. Tests B (261 s, 21-byte file) and E (178 s, file+browser) passed. No MCP server, custom API, or recursive delegation was invented; Agent Zero remains the isolated specialist, and its sandbox tools are used by default. Host F3/F4/computer use are off unless explicitly enabled for a controlled task and revoked.

**Voice topology.** Host audio stack (PipeWire/PulseAudio, USB Wavo POD default source, analog stereo default sink) plus container Kokoro/Whisper CLIs. The demonstrated path is host monitor capture → container Whisper → Hermes response → container Kokoro → host `paplay`. This is an orchestrated shell/container pipeline, not a persistent streaming voice service. The physical USB mic input is digital silence and the motherboard input is room-noise only; live user voice is therefore not verified. The test null sink was unloaded and Brave was restored to the PCI sink; no recorder/player processes remain.

**Compression topology.** Hermes's main model is pinned at 125,000 tokens even though Strata advertises 131,072. Auxiliary compression is correctly routed to `qwen4-35b-a3b-compact` at `127.0.0.1:8082/v1`, but the compressor's prune/target behavior does not reclaim context adequately; logs show `prune:nothing_eligible`, `reclaim_below_minimum`, `tail_only`, and preflight progress of only ~1–3%. Historical logs show compression-model connection/model-not-found errors and Solar fallback; a direct compression-model check now returns `COMP_MODEL_OK`. Automatic compression is failing/blocked; the 200K–225K objective remains UNMET. The engine itself has accepted 128,560 tokens and rejected 196K+.

**Isolation/resources.** No second inference server; 8080 is free. The container reaches only 8082 through the host gateway; firewalld allows only 445 from the LAN. Agent Zero host access was off after tests; temporary audio sink unloaded; Brave routing restored. The Hermes 125K pin, failing compression, silent mic, and Discord token are documented limitations, not hidden successes.

## Why this architecture

It keeps the trusted primary (Hermes) and the isolated specialist (Agent Zero) on one model backend, with explicit host-access boundaries. It avoids a second inference server, duplicate GPU load, and an unverified integration. The specialist can be escalated only when a real task needs host/desktop control, and the primary still works when the specialist is down.