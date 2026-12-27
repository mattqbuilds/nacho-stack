# PROJECT NACHO — ACCEPTANCE

**Date:** 2026-12-27
**Standard:** actual commands/results only. No “installed therefore works” claims. Out-of-scope/blocked items are named separately.

## Summary

| Test | Result | Evidence |
|---|---|---|
| A — Assistant date/time + plan | PASS | Hermes CLI returned date/time and a 5-step plan |
| B — Memory save/retrieve | PASS | Saved `NACHO_TEST_ONE=alpha-7f3`; new session returned `alpha-7f3` |
| C — Computer control | PASS (controlled, then revoked) | Kate opened, text typed, saved, 29 bytes, closed; computer use/F4 off afterward |
| D — File operation | PASS | 15-byte file created/read on host, then removed; absence verified |
| E — Browser | PASS | `example.com` title `Example Domain`; correct “no h1” finding |
| F — Delegation | PASS | A0 JSONL final response `DELEGATED_OK`, exit 0 |
| G — Voice | PARTIAL — file-based TTS/STT PASS; live mic/speaker not wired | Kokoro+Whisper round trip, WAV SHA/transcript verified |
| H — Production | PASS with residual notes | 8082 responsive, gateway active, Samba anonymous login, 8080 free, no GPU errors, 3 outputs enabled |

## Test A — Assistant

Command:

```bash
hermes -z "What is the current date and time? Then give a concise 5-step plan for completing the Jarvis acceptance tests. Reply in plain text."
```

Actual result (abridged):

```
Current date/time: Saturday, 2026-12-26 18:34:21 MST (Phoenix).
Jarvis acceptance plan ... 1. Close the blocking prerequisites ... 2. Run the automatic compression acceptance test at 125K ... 3. Resolve the 200K–225K long-context objective ... 4. Rerun the full acceptance suite ... 5. Only after acceptance fully passes ...
```

Exit 0. The plan correctly named the open 200K–225K and compression items instead of claiming them done.

## Test B — Memory

Save (new CLI session):

```bash
hermes -z "Remember this test fact exactly: NACHO_TEST_ONE=alpha-7f3. Reply only: saved."
```

Actual: `saved.`

Retrieve (separate new session):

```bash
hermes -z "What is the value of NACHO_TEST_ONE? Reply only the value."
```

Actual: `alpha-7f3`

Cross-session persistence verified.

## Test C — Computer control (controlled, then revoked)

Setup: interactive `a0` shell connected to `http://127.0.0.1:5080`; host workspace `/var/srv/archive/ai`; computer use initially off; F3/F4 off.

Attempt 1 (blocked, evidence captured):

- Requested `gnome-text-editor`, type exact text, save to `/var/srv/archive/ai/a0-host/computer-use-test.txt`, close, verify.
- The agent reported `gnome-text-editor` is not installed and that computer use has no “launch application” action; it refused to substitute container execution for host desktop work. It offered to continue after F4 was enabled or for the user to open the editor.
- This was a real blocker, not a guessed success.

Attempt 2 (passed):

- `kate` was confirmed installed (`/usr/bin/kate`); `gnome-text-editor`/`gedit` were not.
- F4 was enabled for the test (`Remote execution enabled for this CLI session`).
- The agent launched Kate on the target file with `QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1` because the plain launch did not register with AT-SPI; it focused the window, typed the exact text, pressed Ctrl+S, and verified the file.
- Actual host artifact:

```
/var/srv/archive/ai/a0-host/computer-use-test.txt
29 bytes
content: jarvis computer use test 123
sha256: 958c8f4a54da40ffce75a2af5d3508c1cb4977ee706f0f7ef35c58f8030b4062
```

- Kate was closed (window list showed only Bazzite Portal and pre-existing Brave windows; the agent noted a final `pgrep` check was not re-verified after F4 was disabled, but the close was confirmed by the window list).
- Revocation: `/computer-use off` → “Computer use disabled for this CLI session (Allow)”; F4 → “Code-exec OFF.” F3 remained off throughout.

Notes: the first attempt is counted as a blocked attempt, not a pass; the retry used a newly available capability (F4) and an installed app (Kate), within the bounded-retry rule. Computer use was not left enabled.

## Test D — File operation

Prompt: create `/a0/usr/workdir/jarvis-test/hello.txt` with exactly `jarvis test 123` (no quotes/newline), read it back, report content/byte count, leave it in place.

Actual agent report: exact content `jarvis test 123`, 15 bytes, no trailing newline, written with `printf`; host-side verification:

```
-rw-r--r--. 1 nacho nacho 15 ... /var/srv/archive/ai/a0/usr/workdir/jarvis-test/hello.txt
jarvis test 123
15 /var/srv/archive/ai/a0/usr/workdir/jarvis-test/hello.txt
```

Cleanup: `rm -rf /var/srv/archive/ai/a0/usr/workdir/jarvis-test`; verified the path was absent. Only that test artifact was removed.

## Test E — Browser

Prompt: open `https://example.com`, extract the page title and first heading, report both exactly.

Actual result:

- Page title: `Example Domain`
- First heading: none — the page contains no `h1`–`h6`; the agent verified this via DOM query and raw HTML, and explicitly declined to invent a classic `<h1>`.
- The tab was closed after extraction.

This is a pass with a correct negative finding, not a failure.

## Test F — Delegation

Command (machine-readable):

```bash
a0 --host http://127.0.0.1:5080 headless --new-chat --output jsonl \
  --print "Reply exactly: DELEGATED_OK"
```

Actual: exit 0. JSONL contained an assistant tool call with `tool_name: response`, `tool_args.text: DELEGATED_OK`, and the final output `DELEGATED_OK`. This verifies Hermes → A0 CLI → Agent Zero → Qwen4 → result, with no manual chat copy.

## Test G — Voice (file-based round trip; live path not wired)

Prompt: synthesize a short speech file saying exactly `Jarvis voice test 123` to `/a0/usr/workdir/voice-test.wav`, then transcribe that same file and report the exact transcript; if no voice tool is available, say so precisely.

Actual agent behavior: there is no TTS/STT tool exposed in the Agent Zero tool list. The voice plugins `_kokoro_tts` and `_whisper_stt` are present but `always_enabled: false`; the STT plugin directory is a stub/config only. The agent used the installed engines directly via terminal:

- TTS: Kokoro v0.9.4 (`hexgrad/Kokoro-82M`, voice `af_heart`, speed 1.0), exit 0. Weights downloaded on first run.
- STT: OpenAI Whisper CLI `base`, `en`, CPU, exit 0. Weights downloaded on first run.

Artifact:

```
Path:   /var/srv/archive/ai/a0/usr/workdir/voice-test.wav
Size:   145,244 bytes
Format: PCM s16le, 24,000 Hz, mono
Duration: 3.025 s
SHA-256: f17f5c0adcdfbd9eb70bf2337a29032b0fcfb95e8630d53c657be702f75a067e
Transcript: Jarvis voice test 123
```

Verification: `cat -A` showed `Jarvis voice test 123$` — 21 characters plus one newline = 22 bytes for the transcript text. Whisper returned the same text for segment `[00:00.000 --> 00:02.000]`.

Result: **PASS for file-based speech output and speech input** (synthesis + transcription of the produced audio). **PARTIAL for live voice:** microphone input and speaker output were not wired; the container has no audio device/socket in this setup, and the voice plugins are not exposed as tools. The agent did not claim live voice. Next step: host audio bridge or host-side voice pipeline, then test mic/speaker independently.

## Test H — Production

| Check | Actual | Result |
|---|---|---|
| Qwen4 on `:8082` | `/v1/models`: `qwen4-35b-a3b-compact`, `max_context_length: 131072`, status `loaded`; chat returned `PROD_OK` (94 tokens) | PASS |
| Hermes gateway on `:8742` | `hermes-gateway.service` active, PID 1860, running since 17:42:36; `hermes gateway status`: “User gateway service is running”; `hermes status`: Gateway ✓ running, Model qwen4-35b-a3b-compact | PASS |
| Samba on `:445` | Listening on 127.0.0.1 and 192.168.0.32; `smbclient -L 127.0.0.1 -N -m SMB3`: anonymous login successful; shares `media`, `IPC$`; SMB1 disabled | PASS |
| No unintended listener on `:8080` | `ss` shows no `:8080` listener | PASS |
| No new GPU errors | `dmesg` grep for nvidia/xid/oom returned no entries | PASS |
| No display regression | `kscreen-doctor -o` with session env: DP-3, DP-4, HDMI-A-3 all enabled/connected; no settings changed | PASS |
| Agent Zero container | `agent-zero Up`, UI 200, restart `unless-stopped`, `/a0/usr` bind mount present | PASS |
| Memory/disk | 62 GiB total, 19 GiB used, 43 GiB available; `/var/srv/archive` 1.8 T free; `/var/home` 639 G free | PASS |

Residual notes for H:

- Discord bot token is invalid/revoked in the gateway logs. The gateway itself is running; this is a platform credential issue, not a gateway failure. Do not paste the token; regenerate if Discord use is required.
- `:8082` and `:8742` are bound to `0.0.0.0` (LAN), not loopback. This is required/accepted for the container and production gateway; no internet/port-forward was created. If LAN exposure is unacceptable, restrict with the host firewall and retest.
- Strata `:8082` is not boot-enabled; after a reboot it must be started from the profile. This is a residual availability risk, not an acceptance failure of the current running state.
- The 200K–225K long-context objective is **UNMET** (engine max 131,072); prior 196K/204.8K/225K requests returned HTTP 400. It was not downgraded to 125K.
- Automatic compression acceptance is failing/blocked (see the Phase 2 investigation); it was not claimed as passing.

## Phase 2 — Integrated acceptance (A–F)

| Test | Result | Actual evidence |
|---|---|---|
| A — voice input → transcription → Hermes → local speech | PARTIAL — live monitor-loopback pipeline works; physical mic silent/dead | live audio capture → transcript → Hermes response → Kokoro 9.125 s/438,044 B → `paplay` exit 0 |
| B — Hermes plans and delegates to Agent Zero | PASS | 261 s; exact `a0 headless`; 21-byte file; Agent Zero result reported |
| C — Agent Zero computer use with explicit controls | PASS, with temporary F4 enabled then revoked | Kate PID 126893; 24-byte file; F3 read-only, F4 ON, computer use ON; both off after |
| D — persistent memory in a new session | PASS | 8 s; `alpha-7f3`; new session ID |
| E — multi-step, no second inference server | PASS | 178 s; 16-byte file; `example.com`/no h1; only 8082/8742 present |
| F — security controls after the task | PASS | `evidence/phase2/F-security-after.txt`; only 445 LAN; container only 8082; no stray processes; 8080 free |

### A — Voice (partial; live loopback, not physical microphone)

The live input was a monitor capture of Brave’s sports audio on the PCI sink, not a microphone or a user utterance. Whisper transcribed it as:

```
No, it's like this game ain't happening. There was a text me man. The 49ers just did not bring it today very poor plain and so
```

Hermes responded in 10 s:

```
Got it — sounds like the 49ers played a poor game today and someone texted you about it; I can check the latest score or news if you'd like.
```

Kokoro synthesized that response to `/a0/usr/workdir/phase2-live-response.wav` (9.125 s, 438,044 bytes) in 11 s; `paplay` exited 0 and played it to the default sink. Evidence: `A-live-input-monitor.wav`, `A-transcript.txt`, `A-hermes-response.txt`, `A-response-tts.wav`, `A-input-tts.wav`.

Physical microphone audit: default source is the USB Wavo POD; its input recorded digital silence (-91.0 dB mean/max). The motherboard input recorded only room noise (-75.8 dB mean / -59.2 dB max), no speech. Attempts to isolate a clean TTS loopback through a null sink/PCI monitor were silent because the playback did not create a sink input; that isolation attempt is inconclusive, not a pass.

**Verdict:** the audio pipeline (capture → Whisper → Hermes → Kokoro → playback) is demonstrated with live monitor audio, but **live user voice via the physical microphone is not verified**. Do not claim live voice works based on this alone.

### B — Hermes plans and delegates to Agent Zero (PASS, 261 s)

Hermes was given the exact `a0 headless` command and ran only that command via its terminal tool (`--yolo --oneshot --quiet --run-budget 240`). Agent Zero created/read `/a0/usr/workdir/phase2-delegation/hello.txt` with `phase2 delegation 456` (21 bytes, no trailing newline) and reported it. Host-side verification matched. Evidence: `B-hermes-delegation.txt`, `B-delegation-hello.txt`.

### C — Agent Zero computer use with explicit controls (PASS, temporary F4 then revoked)

- F3 was read-only; F4 was ON; computer use was ON. F4 was explicitly enabled for the controlled retry after the backend initially could not see the first Kate process. The successful Kate was PID 126893, launched with AT-SPI accessibility (`QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1`).
- Agent Zero focused Kate, typed `phase2 computer use 789` (23 characters), sent Ctrl+S, observed no save dialog, and reported Kate was not launched/closed. On-disk verification was excluded by the task constraints; the host file independently exists with 24 bytes and the exact content.
- After the test: `/computer-use off` → “Computer use disabled for this CLI session (Allow)”; F4 → “Code-exec OFF”; Kate was closed. No A0 gateway or persistent host-access process remains. Evidence: `C-computer-use.txt`, `computer-use-test.txt` (SHA-256 `b14b4ce0578944861933d020f54be8052f0812464fc3ea00180812949a20fd3a`).

### D — Persistent memory in a new session (PASS, 8 s)

The existing persisted fact `NACHO_TEST_ONE=alpha-7f3` was retrieved in a new Hermes session (`local-776afa020218a30206a64dcecf1580344c6e286a5746b3fb8e3ade9d497dc770`). The memory store is at 2,196/2,200 chars, so no new fact was added; retrieval of the existing fact passed. Evidence: `D-memory-retrieve2.txt`.

### E — Multi-step task without a second inference server (PASS, 178 s)

Hermes delegated a file+browser subtask to Agent Zero with the exact `a0 headless` command. Agent Zero created/read `/a0/usr/workdir/phase2-multistep/notes.txt` with `phase2 multi 789` (16 bytes, no trailing newline) and opened `https://example.com`, reporting title `Example Domain` and no h1–h6 heading; the tab was closed. Host-side file verification matched. Listener/process checks showed only `:8082` (Strata) and `:8742` (Hermes gateway) plus the expected Strata processes; no `:8080`, llama/ollama, or second inference server. Evidence: `E-multistep.txt`, `E-multistep-notes.txt`.

### F — Security controls after the task (PASS)

Full audit saved to `evidence/phase2/F-security-after.txt`:

- Only 445/tcp from `192.168.0.0/24` is allowed by firewalld; 8082/8742/5080 have no LAN allow rules.
- Container via `host.docker.internal`: 8082 returns 200; 8742/8743/5080/445 fail. The container reaches Strata only.
- Samba anonymous login/share listing succeeds, but `media` returns `NT_STATUS_ACCESS_DENIED`; SMB1 is disabled.
- No stray Kate/A0 gateway/parecord/paplay processes; agent-zero Up; UI 200; 8082 Qwen4 131072; gateway active; 8080 free.
- GPU: 3060 Ti 2918 MiB, 3060 11138 MiB; no dmesg GPU/oom entries; three outputs enabled/connected.

## Compression investigation — automatic acceptance FAILING / BLOCKED

Actual configuration:

- `model.context_length: 125000` (provider advertises 131072; the pin wins).
- `compression`: enabled, `threshold: 0.75`, `threshold_tokens: 49152`, `target_ratio: 0.2`, `protect_last_n: 20`, `min_tail_user_messages: 3`, `max_attempts: 3`, `protect_first_n: 3`, `in_place: true`, `prepare_ahead: true`.
- `auxiliary.compression`: model `qwen4-35b-a3b-compact`, base URL `http://127.0.0.1:8082/v1`, provider custom. Direct check returns `COMP_MODEL_OK` (44 tokens), so the compression endpoint/model is currently reachable and correctly routed.

Actual gateway log evidence (redacted of secrets):

- 2026-12-25 12:27: preflight ~75,729 → ~73,100, insufficient progress.
- 2026-12-26 06:08: ~76,409 → ~73,266, insufficient.
- 2026-12-26 08:31: ~202,289 → ~195,125, insufficient.
- 2026-12-26 09:07: ~231,417 of 49,152, `prune:nothing_eligible`.
- 2026-12-26 13:03: ~76,448 of 49,152, `prune:reclaim_below_minimum`.
- 2026-12-26 18:47: ~193,404 → ~192,888, insufficient.
- Historical: compression-model connection/model-not-found errors, fallback to main/Solar; at 09:52 a summary fell back to Solar Mini 4.5 Free; at 10:13 a summary was truncated by the output cap.

**Verdict:** automatic compression acceptance is FAILING/BLOCKED. The compressor is not reclaiming context adequately, the 125K pin is below the engine’s 131072, and the historical logs show Solar fallback for compression. The engine itself has previously accepted 128,560 tokens (HTTP 200, `ARCHIVE-MARKER-318`) and rejected 196K/204.8K/225K (HTTP 400), so the 200K–225K objective remains UNMET. A safe fix (not applied, because it would require a gateway restart/config change): back up the config, remove/raise the 125K pin, review threshold/target/prune eligibility, keep compression on 8082/qwen4, disable Solar fallback for compression, then retest with real context and verify marker preservation/recovery.

## Known unmet / not claimed

- 200K–225K long context: UNMET; engine maximum 131,072; not downgraded to 125K.
- Automatic compression acceptance: FAILING/BLOCKED; not passed. See the investigation above.
- Live voice via the physical microphone: PARTIAL/NOT VERIFIED; the live monitor-loopback pipeline works, but the mic inputs are silent/room-noise only.
- NemoChonk Ultra: DEFERRED / not installed; 12 GB GPU is occupied by Qwen4.
- Second inference server: NOT installed, by design.
- New memory fact: not added; memory is near its 2,200-char limit. Existing-fact retrieval passes.

## Reproduction / cleanup

Evidence copies are in `evidence/`: `test-d.txt`, `test-e.txt`, `test-f.jsonl`, `test-g.txt`, `computer-use-test.txt`, and `voice-test.wav`. The originals remain at the paths referenced above where noted.

- Test C artifact: `/var/srv/archive/ai/a0-host/computer-use-test.txt` (29 bytes).
- Test G artifact: `/var/srv/archive/ai/a0/usr/workdir/voice-test.wav` (145,244 bytes).
- Test D artifact was removed after verification; directory absence confirmed.
- Test E/F/G raw outputs: `/tmp/a0-e.txt`, `/tmp/a0-f.jsonl`, `/tmp/a0-voice.txt`.
- To reproduce Test F: run the `a0 headless --output jsonl` command above and inspect the final `DELEGATED_OK`.
- To revoke host access: `/computer-use off`, `F4` off, `F3` off; verify the footer/status.