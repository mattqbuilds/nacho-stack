# PROJECT NACHO — RESEARCH

**Date:** 2026-12-27
**Scope:** Current agent ecosystem evaluation for a local-first Jarvis assistant on Ryzen 5 5600X / 64 GiB / RTX 3060 Ti 8 GB (desktop) + RTX 3060 12 GB (inference).
**Method:** Official documentation and release notes, live version commands, and direct installation/testing of the selected stack. Goose and OpenHands were evaluated from official sources and were **not** installed.

## Versions found

| Project | Version | Release date | Source of truth |
|---|---|---|---|
| Hermes Agent (Nous Research) | v1.1.1, stable | 2026-09-24 | `hermes --version` |
| Agent Zero | v2.16 (UI build 2026-11-17 14:28:13) | 2026-11-17 | Agent Zero UI / image metadata |
| Agent Zero CLI (A0 CLI) | v2.17 | installed 2026-12-27 | `a0 --version` |
| Goose (Block / AAIF) | v1.64.0 | 2026-12-17 | Goose releases / official docs |
| OpenHands Agent Canvas | 1.59.0 | 2026-12-23 | OpenHands release notes |

## Supported platforms / install constraints

- Hermes: Linux (this Bazzite host), existing git install; desktop/TUI/gateway.
- Agent Zero: Linux container (Docker/Podman); A0 CLI host support per official docs (Linux/macOS/Windows).
- Goose: Linux/macOS/Windows packages, Flatpak on Linux, ACP/CLI; not installed.
- OpenHands: self-hosted/local or Agent Canvas; runtime/platform dependent; not installed.

## Evaluation summary

| Criterion | Hermes Agent | Agent Zero | Goose | OpenHands Agent Canvas |
|---|---|---|---|---|
| Role in this build | Primary assistant | Isolated computer-use/browser/file specialist | Evaluated, not installed | Evaluated, not installed |
| Local model support | Yes — custom OpenAI-compatible endpoint | Yes — OpenAI-compatible preset to Strata | Yes — local model providers | Yes — multiple LLM backends/runtimes |
| Persistent memory / skills | Yes — production memory, skills, MCP | Yes — knowledge/memory, skills, MCP/A2A | Skills/plugins, MCP | Memory/context, skills/tools |
| Computer use | Browser/terminal/tools; GUI computer use depends on connected host tooling | Yes — sandbox + A0 CLI host connector, `/computer-use` | Developer/terminal focus | Software-development/runtime focus; browser/tools |
| Voice | Voice plugins exist; not the primary path in this build | Local Kokoro/TTS and Whisper/STT engines present; not exposed as tools by default | Not a voice-first fit | Not a voice-first fit |
| Isolation | Host process/service | Containerized sandbox, host access only via explicit toggles | Host install | Runtime/host depending on deployment |
| Resource fit | Already running; reuses Qwen4 | Light container; reuses Qwen4 | Would add a runtime | Would add a runtime/platform |
| Selected? | **Yes — primary** | **Yes — specialist** | No | No |

## Hermes Agent — primary

- **Version:** v1.1.1 (2026.9.24), stable, git install at `/var/home/nacho/.hermes/hermes-agent`.
- **Installation:** existing production git install; not reinstalled. Official docs describe installer/git setups; this build was already working and was preserved.
- **Features:** persistent memory, skills/procedures, MCP tool servers, ACP/API server, messaging gateway, scheduling/automation, web research, tool execution, desktop/TUI entry.
- **Local inference:** configured to the custom Strata endpoint on `:8082` (`qwen4-35b-a3b-compact`, 131,072 ctx). Compression was previously failing while `:8082` was down and recovering on the main model; it is expected to use the local backend now.
- **Computer use:** strong terminal/browser/tool use; GUI desktop control is not assumed to be built into Hermes. The verified specialist path is Agent Zero plus the A0 CLI host connector.
- **Voice:** voice plugins exist in the Hermes installation, but this build did not get a live microphone/speaker pipeline wired. Voice was tested through Agent Zero's local engines (see ACCEPTANCE.md).
- **Security/isolation:** runs as the user with tool permissions; gateway on `:8742`; no public exposure changes were made. The gateway has an invalid Discord bot token (platform credential issue, not a gateway failure).
- **Why primary:** already production-hardened for this machine, with memory/skills/gateway and the existing model integration. Reinstalling or replacing it would violate the brief and risk production.

## Agent Zero — isolated specialist

- **Version:** v2.16 (UI build 2026-11-17 14:28:13); A0 CLI v2.17.
- **Installation:** official Docker-style deployment, run here under **Podman** because Docker is not installed and installing Docker over Podman was out of scope. Image `docker.io/agent0ai/agent-zero:latest` digest `59b1a995f5626cbb5805d74632ff22372752c759e98f88b2292aba7043f74a58`, created 2026-11-17.
- **Sandbox:** rootless Podman container; `/a0/usr` bind-mounted from `/var/srv/archive/ai/a0/usr`; UI bound to `127.0.0.1:5080`; restart policy `unless-stopped`.
- **Features:** browser automation, terminal/code execution inside the sandbox, file management, memory/knowledge, skills, MCP/A2A, plugins, model presets, local TTS/STT engine integration.
- **Local inference:** the Default preset now points at `http://host.docker.internal:8082/v1` with model `qwen4-35b-a3b-compact` and 131,072 context. This reuses the existing Qwen4 backend; no second inference server was installed.
- **Computer use:** the A0 CLI is the documented host connector. `F3` toggles host file read/write, `F4` toggles remote code execution, and `/computer-use on|off` toggles desktop control. All are off by default in the tested session. Computer use uses the Wayland portal/AT-SPI backend when run from the graphical session.
- **Voice:** Kokoro TTS and Whisper STT engines are present in the container; the voice plugins are not exposed as tools by default. The test invoked the engines directly and verified a file-based round trip.
- **Security/isolation:** agent stays in the container; host access requires explicit toggles. The host workspace `/var/srv/archive/ai/a0-host` is used for approved host files. The UI/CLI is not exposed beyond `127.0.0.1` in the tested setup.
- **Why selected:** it is the best fit for an isolated specialist that can do browser/terminal/file work and, when explicitly enabled, desktop control, while reusing the existing model. Its documented host connector matches the brief's permission-controlled requirement.

## Goose — evaluated, not installed

- **Version:** v1.64.0 (2026-12-17), Apache-2.0, Block / Agentic AI Foundation.
- **Official install:** Linux/macOS/Windows packages, Flatpak on Linux, and ACP/CLI paths; official docs are the source of truth. No installation was performed here.
- **Fit:** strong local-first developer agent with MCP extensions and local model providers. It is coding/terminal-oriented, not a voice-first or persistent-personal-memory assistant. It would add a second agent runtime and a second model/tool surface without a clear capability gain over Hermes + Agent Zero for this machine.
- **Why not selected:** the brief requires the best solution for the combined assistant use case, not the newest or most popular. Goose is a credible developer agent, but it does not replace Hermes' existing memory/gateway/voice surface or Agent Zero's isolated computer-use connector.

## OpenHands Agent Canvas — evaluated, not installed

- **Version:** Agent Canvas 1.59.0 (2026-12-23).
- **Official docs:** `docs.openhands.dev`; Agent Canvas is a hosted/self-hosted agent interface with runtimes and tool integrations.
- **Fit:** capable agent platform for software development and collaborative workflows, with multiple LLM backends and runtime isolation. It is heavier/platform-oriented and not voice-first or a drop-in personal-memory assistant for this desktop.
- **Why not selected:** it would add a platform/runtime and a different integration model. The existing Hermes gateway/memory and the Agent Zero sandbox already cover the required roles with less new surface area.

## Resource requirements / fit

- Hermes: existing gateway process ~5.8 GiB RSS (peak 8.2 GiB) and CPU use; the model occupies ~11.1–11.2 GiB of GPU 1. No additional inference model was added.
- Agent Zero: rootless Podman container, CPU/RAM bound; reuses Qwen4 over HTTP; no second GPU model. Image is ~8.8 GB; persistent data lives under `/a0/usr`. The voice test used CPU (Kokoro/Whisper).
- Goose: would add a host runtime and potentially another model/tool surface; not installed. Not justified for this combined use case.
- OpenHands: would add a platform/runtime; not installed. Heavier platform surface for this desktop.
- Hardware limits: GPU 1 (12 GiB) is occupied by Qwen4 (~11.1–11.2 GiB); GPU 0 (8 GiB) is the desktop; 64 GiB RAM. No simultaneous GPU-heavy tests. 131,072 ctx is the engine ceiling.
- Quantization: Qwen4 Compact is a Q4-style pack; the MISSION 4-bit floor is enforced via manifest/tensor inspection. No sub-4-bit model was used.

## Official install paths (summary)

- Hermes: existing git install; official docs describe installer/git setups; not reinstalled.
- Agent Zero: official Docker image; run here under Podman with a persistent `/a0/usr` bind mount.
- Goose: official release packages/Flatpak/CLI; docs are the source of truth; not installed.
- OpenHands: official docs/self-hosted or Agent Canvas; not installed.

## Selection rationale

1. **Hermes remains primary** because it is the existing production assistant with memory, skills, gateway, and the local model already wired. Replacing it would break production and violate the brief.
2. **Agent Zero is the specialist** because it runs in an isolated container, has a documented host connector with permission toggles, and can do browser/terminal/file/desktop work when explicitly enabled. It reuses Qwen4 rather than demanding a new model.
3. **No second inference server** was installed. The existing Qwen4 endpoint is sufficient for chat, delegation, and file/browser work. NemoChonk Ultra remains deferred; the 12 GB GPU is occupied by Qwen4 and must not be contended.
4. **No genuinely superior project was found** for the combined use case. Goose/OpenHands are credible but narrower or heavier for this machine; Agent Zero + Hermes is the best fit.

## Caveats / not tested

- Goose and OpenHands were not installed or exercised; their rows are documentation-based evaluations.
- Agent Zero's voice plugins were not exposed as tools; the voice test used the installed Kokoro/Whisper engines directly. Live microphone/speaker audio was not wired.
- The 200K–225K objective remains UNMET (engine max 131,072). No long-context claim is made.

## Sources

- Hermes: https://hermesagent.com/docs and https://github.com/NousResearch/hermes-agent
- Agent Zero: https://www.agent-zero.ai/p/docs/get-started/ and https://www.agent-zero.ai/p/docs/a0-cli-connector/
- Goose: https://block.github.io/goose/ and https://github.com/aaif-goose/goose/releases
- OpenHands: https://docs.openhands.dev/overview/introduction and Agent Canvas release notes
- Local checks: `hermes --version`, `a0 --version`, container image metadata, Agent Zero UI version, official release notes.

Accessed 2026-12-27.