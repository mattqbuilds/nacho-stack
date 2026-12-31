# GPU Maintenance Runbook — MTP + Adapted-Model Benchmarks

**Status: GPU WINDOW CLOSED 2026-12-30 — see §6 and REPORT-GPU-WINDOW-20261230.md (both benchmarks recorded; production restored and harness 7/7).**
**Mission gate:** these two benchmarks are mandatory acceptance items. The mission is not COMPLETE until both run (or Nacho explicitly defers them).

Estimated total window: **45–60 minutes** (model cold loads dominate; production inference is down for the duration).

---

## 0. Facts established 2026-12-30 (verified, not assumed)

| Fact | Value | How verified |
|---|---|---|
| Production runtime | podman container `q4xl-8082`, image `ghcr.io/ggml-org/llama.cpp:server-cuda` (4.46 GB, local) | `podman ps`, `podman inspect` |
| Server binary | `/app/llama-server` **inside the container** — no host llama-server exists | `which llama-server` → not found |
| Production flags | `--jinja -ngl 99 -cmoe -ot .ple_.*=CPU --moe-cache-fit --split-mode layer --ctx-size 131072 --parallel 1 --kv-unified -fa on -ctk q8_0 -ctv q8_0 --spec-type draft-mtp --spec-draft-n-max 2 --cache-reuse 256 --threads 12 --no-webui` | `podman inspect q4xl-8082 --format '{{.Config.Cmd}}'` |
| Model mount | `/var/srv/data/ai/models/qwen4-ud-q4-k-xl/UD-Q4_K_XL` → `/models` | `podman inspect` Mounts |
| GPU devices | direct passthrough: nvidia0, nvidia1, nvidia-uvm*, nvidiactl, nvidia-modeset, dri/card0-1, renderD128-129 | `podman inspect` Devices |
| Restart policy | **`no`** — container survives `podman stop/start` but will NOT auto-start after host reboot | `podman inspect` RestartPolicy |
| Adapted model | `/var/srv/data/ai/models/qwen4-hermes-adapted/Qwen4-35B-A3B-hermes-adapted-Q4_K_XL.gguf`, 38,799,421,664 B, GGUF magic verified | `stat`, `od`, hf CLI |
| Disk | `/var/srv/data` 13 GB free (90% used); **podman graphroot is on `/var/home` (635 GB free)** — see §0b | `df -h`, `podman info` |
| GPU at rest | GPU0 ~7.7 GB used / 92 MiB free; GPU1 ~10 GB used / 1.9 GB free (production holds both) | `nvidia-smi` |
| Production health | 200 on `http://127.0.0.1:8082/health` | curl |

## 0b. Disk forensics + preflight verification (2026-12-30, independent pass)

**Actual write locations and projected peak usage — the 13 GB margin is NOT the binding constraint:**

| Item | Location | Filesystem | Free | Projected write |
|---|---|---|---|---|
| Models (both) | `/var/srv/data/ai/models/...` | `/var/srv/data` (117G, 90% used) | 13G | **0 — mounted `:ro`** |
| Podman graphroot (container rw layers, logs) | `/var/home/nacho/.local/share/containers` (18G used) | `/var/home` (929G) | **635G** | < 100 MB (2 ephemeral containers, q4xl's own rw layer is 91.6 kB) |
| Evidence outputs | `nacho-stack/docs/jarvis/evolution-20261230/evidence/` (16 kB now) | `/var/home` | 635G | < 10 MB |
| Bench image | already local (`server-cuda`, sha256:61cbaa7b…, 4.46 GB) | graphroot | — | 0 (no pull) |

**Projected peak total: < 110 MB, all of it on the 635 GB-free volume.** The ≥5 GB guard in the scripts is retained as a conservative belt-and-braces check only.

**Verified conditions (all tested 2026-12-30, not assumed):**
- [x] **Production state captured:** full `podman inspect` (23 KB, incl. exact Cmd flags, mounts, devices, restart policy) + production model file stats → `evidence/production-snapshot-20261230.json`. Model shards: 24,719,106,144 B + 11,520,258,240 B, dated 2026-12-27.
- [x] **Rollback restores exact known-good config:** rollback is `podman start q4xl-8082` on the *same, unmodified container* — no recreate, no flag changes. The snapshot file is the reference spec; verify with a post-restart `podman inspect` diff if desired. Restart policy is `no` (host reboot → manual start, documented in §4).
- [x] **Abort safety tested for real:** both scripts executed while production was running → each printed `ABORT: production q4xl-8082 is still running` and exited 2; no bench containers created or leaked (`podman ps` verified).
- [x] **Harness distinguishes infra failure from model failure:** patched 2026-12-30 — connection/timeout/HTTP/JSON errors now classify as `ERROR` (exit 2) vs model-behavior `FAIL` (exit 1); endpoint unreachable → clean `INFRA-ERROR` exit 2 with no cases miscounted. Tested against a dead port (exit 2 ✓) and re-run against production: **7/7 PASS, exit 0** (patch did not regress the PASS path).
- [x] **Post-restart tests include the known-good acceptance suite:** runbook §3 covers the harness (7/7 gate) plus the production checks equivalent to `docs/jarvis/phase2/ACCEPTANCE.md` test H (8082 responsive, model listed, GPU state, neighbors listening). Full suite doc: `docs/jarvis/phase2/ACCEPTANCE.md`.

**Preview-capture change is explicitly OUT of scope for this window** (separate track per user disposition: backup + before/after verification, standalone).

## 1. Preflight (run before asking for the window; all read-only)

```bash
# 1a. Disk headroom (need >= 5 GB free)
df -h /var/srv/data | tail -1

# 1b. Both models present
ls -la /var/srv/data/ai/models/qwen4-ud-q4-k-xl/UD-Q4_K_XL/Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf
ls -la /var/srv/data/ai/models/qwen4-hermes-adapted/Qwen4-35B-A3B-hermes-adapted-Q4_K_XL.gguf

# 1c. Bench image present locally (no pull needed)
podman images --format '{{.Repository}}:{{.Tag}}' | grep llama.cpp

# 1d. Production healthy baseline (capture for comparison)
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8082/health
curl -s http://127.0.0.1:8082/v1/models | head -c 200
nvidia-smi --query-gpu=index,memory.used,memory.free --format=csv,noheader

# 1e. Scripts executable + harness lint
bash -n docs/jarvis/evolution-20261230/isolated_mtp_bench.sh
bash -n docs/jarvis/evolution-20261230/isolated_adapted_bench.sh
```

**Abort the window if:** disk < 5 GB, either model missing, image missing, or production unhealthy (fix baseline first — don't benchmark over a broken prod).

## 2. Window execution (each step only after the previous verified)

> Run scripts via the agent's `background=true` terminal (no nohup/setsid). Each prints progress; logs land in `docs/jarvis/evolution-20261230/evidence/`.

### Step 1 — Stop production (the only production-touching action)
```bash
podman stop q4xl-8082
```
**Expected:** command returns after ≤10 s. Verify:
```bash
podman ps --format '{{.Names}}' | grep q4xl    # -> empty
ss -tlnp | grep 8082                            # -> empty (pasta forwarding gone)
nvidia-smi --query-gpu=index,memory.used --format=csv,noheader   # -> both GPUs mostly free
```

### Step 2 — MTP benchmark (~15–25 min)
```bash
bash /var/home/nacho/nacho-stack/docs/jarvis/evolution-20261230/isolated_mtp_bench.sh
```
**Expected:** preflight line `Preflight OK`, two cases (`mtp2`, `baseline`), each `healthy after Ns` then metric lines; container `mtp-bench-isolated` removed at end.
**Evidence:** `evidence/mtp-{mtp2,baseline}-{response.json,metrics.txt}`.

### Step 3 — Adapted-model benchmark (~15–20 min)
```bash
bash /var/home/nacho/nacho-stack/docs/jarvis/evolution-20261230/isolated_adapted_bench.sh
```
**Expected:** `ADAPTED-SMOKE-OK` in smoke response, then the 7-case tool-reliability battery against port 8092.
**Evidence:** `evidence/adapted-{smoke-response.json,harness.log}`.

### Step 4 — Restart production (rollback point; do this even if steps 2–3 failed)
```bash
podman start q4xl-8082
```
Wait for health (cold load 2–5 min):
```bash
for i in $(seq 1 60); do curl -sf http://127.0.0.1:8082/health >/dev/null && echo UP && break; sleep 5; done
```
**Expected:** `UP` — cold load observed at ~9.5 min on 2026-12-30 with MTP + 131k ctx (the runbook's 2–5 min was optimistic); the bench scripts' 900 s per-case health timeout still covers it.

## 3. Post-restart acceptance tests (all must pass to close the window)

```bash
# A. API healthy + model listed
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8082/health        # 200
curl -s http://127.0.0.1:8082/v1/models | grep -o '"id":"[^"]*"' | head -2

# B. Real completion works
# NOTE: the model reasons by default, so short max_tokens budgets are consumed by reasoning and
# content comes back empty (observed 2026-12-30). Use 1024+ and inspect the response for ACCEPTANCE-OK.
curl -s http://127.0.0.1:8082/v1/chat/completions -H 'Content-Type: application/json' \
  -d '{"messages":[{"role":"user","content":"Say ACCEPTANCE-OK"}],"max_tokens":1024,"temperature":0}' | head -c 400

# C. Tool-reliability harness back to 7/7 against production
python3 /var/home/nacho/nacho-stack/docs/jarvis/evolution-20261230/tool_reliability_harness.py

# D. LAN proxy path intact
curl -s -o /dev/null -w '%{http_code}\n' http://192.168.0.32:8083/health     # 200 (socat forwards)

# E. Neighbors untouched
podman ps --format '{{.Names}} {{.Status}}' | grep -E 'agent-zero|q4xl'      # q4xl-8082 Up; q4xl-8081 Exited is the documented OpenJarvis rollout
ss -tlnp | grep -E ':8742|:5080'                                              # Housemate hub + Agent Zero still listening
```

## 4. Rollback / failure handling

| Failure | Action |
|---|---|
| Bench script aborts (preflight/health timeout) | Scripts self-clean (`podman rm -f` of bench container). Go straight to Step 4. |
| Production won't return after `podman start` | `podman logs --tail 50 q4xl-8082`; if image/GPU issue, `podman start` again after 30 s; **do not** recreate the container without Nacho — flags above are the authoritative spec if recreation is ever authorized. |
| Host reboot during window | Container has restart policy `no`: `podman start q4xl-8082` manually after reboot (same as strata unit situation). |
| Harness FAILs on adapted model | Expected outcome is a *measurement*, not a gate — record PASS/FAIL per case honestly; suitability verdict goes in the final report. |

## 5. What the window does NOT touch

- Hermes config, gateway (8742/8743), Housemate, Agent Zero, mission services, 8083 socat.
- Production model files, container definition, or launch flags (read-only inspect only).
- Anything on disk except evidence files under `docs/jarvis/evolution-20261230/evidence/`.

## 6. Execution record — 2026-12-30

Full report: `REPORT-GPU-WINDOW-20261230.md`.

| Item | Result |
|---|---|
| MTP (run d, fixed script) | 7.434 t/s, 34.30 s, 256 tok; draft 137/234 accepted (58.5%) |
| Baseline (run d, manual capture) | 5.753 t/s, 44.32 s, 256 tok |
| MTP delta | +29.2% (run c earlier pair: +12.6%; variance ±0.5 t/s — report the range) |
| Adapted model, first attempt | CPU-only (no device mappings, 0.51 t/s) — invalid, discarded |
| Adapted model, `--gpus all` | GPU0 6.7 GB / GPU1 7.8 GB; harness 7/7 PASS |
| Production restart | `podman start q4xl-8082`; healthy after ~9.5 min cold load |
| Production config | `CONFIG_MATCH` vs snapshot (Cmd/Entrypoint/mounts/RW/restart) |
| Production completion | `ACCEPTANCE-OK`, `finish_reason: stop` (1024-token budget) |
| Production harness | 7/7 PASS, 0 FAIL, 0 ERROR (`production-harness-20261230.log`) |
| LAN/neighbors | 8083 200; agent-zero Up; 8742/5080 listening |

Script defects fixed (isolated scripts only): entrypoint arg, missing `label=disable`, `/health` pre-load false positive (warmup added), `/metrics` 501 (parse response `timings`), adapted GPU passthrough (`--gpus all`). Deviations: background runner terminated both bench scripts early (~4 min); remaining cases run manually against the live containers (equivalent harness results); run d baseline captured manually from the orphaned container with identical flags.

Remaining: 24 h soak PENDING (not started), broader acceptance domains not all re-run post-window, telemetry preview not applied, bench containers cleaned up (none remain).

## 7. Post-window verification and 24 h soak — started 2026-12-30T23:25:41 MST

- Compression retest: **PASS** (threshold 93750, key fact retained, no lost turns, tool pairing ok) — `evidence/compression-test-20261231.json` (06:13:53Z).
- E2E retest: **PASS** — Agent Zero task execution, delegation (391), Hermes task execution, computer use (`evidence/e2e-report-20261231.json`). Agent Zero preset is `http://169.254.1.2:8083/v1` (the `jarvis-8083-proxy` path to the loopback-only q4xl); endpoint verified 200 from inside the container. The earlier E2E PASS on disk was stale; this is a fresh run after the restart.
- Full acceptance suite: **PASS** overall, no failures/limitations, 2026-12-31T06:25:02Z — `acceptance/jarvis-acceptance-20261231T062502Z.{json,md}`.
- 24 h soak: **RUNNING** via `evidence/soak_monitor.py` (systemd user unit `jarvis-soak-20261231`, linger enabled), start 2026-12-31T06:25:41Z, end 2027-01-01T06:25:41Z; partial report `completed:false` at `/var/srv/data/ai/jarvis/afk-mission/soak-report.json`; the final report is written only after the full 24 h. Controller gate remains PENDING until the soak completes.
