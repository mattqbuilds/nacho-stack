# PROJECT NACHO — MISSION

**Host:** `nacho` — Bazzite NVIDIA Open, KDE Plasma
**Updated:** 2026-12-27T01:35:55Z
**Status:** Acceptance complete for the installed scope, with named open items. Not a claim that every long-term objective is met.

## Mission

Turn `nacho` into a reliable, local-first, voice-enabled Jarvis assistant that can reason, remember, use tools, control the computer, and complete real tasks.

Hermes Agent is the primary entry point. Agent Zero is an isolated computer-use/browser/file specialist. Strata/Qwen4-35B-A3B is the shared local inference backend. The A0 CLI is the documented host connector for Agent Zero. The system must work as one assistant experience, not two disconnected chatbots.

## Hardware and existing production

- AMD Ryzen 5 5600X, 6c/12t, 64 GiB DDR4.
- GPU 0: RTX 3060 Ti 8 GB — three monitors (DP-3, DP-4, HDMI-A-3), desktop/compositor.
- GPU 1: RTX 3060 12 GB — Qwen4-35B-A3B inference (11.1–11.2 GiB used while loaded).
- AI storage: `/var/srv/archive/ai/`.
- Hermes Agent v1.1.1 (2026.9.24), gateway on `:8742`, model pinned to Qwen4 on `:8082`.
- Strata/Qwen4 on `:8082`, 131,072 context, KV int8, spec 2, vision.
- Samba on `:445`, `media` share.
- Legacy Gemma on `:8080` intentionally disabled. `:8080` is free.

## Hard constraints (non-negotiable)

1. **No model below 4-bit average weight precision.** Inspect tensor metadata/manifests, not filenames. Mixed precision only if documented and higher-precision tensors are intentional architectural components.
2. **Do not downgrade the 200K–225K long-context objective to 125K.** That objective is UNMET and must be reported as unmet. The engine maximum is 131,072.
3. **Never leave the system silently routing to Solar while reporting local inference is working.** Solar Mini 4.5 Free remains emergency fallback only. Production inference is local Strata/Qwen4 on `:8082`.
4. **Preserve production:** do not reinstall Hermes over its data; do not delete/overwrite models; do not replace working configs without a tested rollback; do not stop Qwen4, Hermes gateway, or Samba unnecessarily; do not change NVIDIA drivers/CUDA; do not reboot; do not modify monitor settings; do not run simultaneous GPU-heavy model tests; do not install a second inference server just because a new agent recommends one.
5. **Back up configs before changing them.** Preserve existing backups/documentation. Credentials/tokens are `[REDACTED]` and must not be reproduced.
6. **Bounded retries:** 3 attempts per failure class. Three failures for the same reason = candidate failed; capture evidence and move on.
7. **No public exposure** of local agent ports. No transmission of private files to external services without authorization. Optional cloud services are disabled by default unless explicitly authorized.
8. **Do not pretend a capability works** because an integration is installed. Test it and record actual results.

## Authorization

Authorized to: install the selected companion agent; create isolated persistent containers; configure supported integrations; create service definitions; configure permissions/workspaces; run acceptance tests; update documentation.

Not authorized to: destroy or replace the working Hermes installation; delete existing AI models; break production inference; change GPU drivers; reboot; remove existing backups; expose services publicly; make irreversible security or system changes. If an operation requires a destructive change or a permission decision beyond this authorization, stop and document the exact blocker.

## Current status

| Area | Status |
|---|---|
| Strata/Qwen4 restored on `:8082` | Running, 131,072 ctx, responsive |
| Agent Zero installed under Podman, persistent workspace | Running, UI on `127.0.0.1:5080` |
| Agent Zero pointed at local Qwen4 | Verified (preset `api_base` + 131,072 ctx) |
| A0 CLI v2.17 installed and connected | Verified |
| Tests A–F | Pass |
| Test G file-based TTS/STT round-trip | Pass; live microphone/speaker path not wired |
| Test H production sweep | Pass with named residual notes |
| 200K–225K long context | **UNMET** — engine max 131,072; not downgraded |
| Automatic compression acceptance | Pending (not claimed) |
| NemoChonk Ultra | Deferred — not installed |

## Definition of done

The installed scope is done when: Hermes remains the primary entry point; Agent Zero is an isolated specialist with a verified host connector; Strata/Qwen4 is the shared backend; acceptance tests A–H have actual recorded results; rollback is documented; and every unmet objective is named rather than silently downgraded.

Open items are tracked in `STATE.json` and `ACCEPTANCE.md`. Do not close them by assumption.