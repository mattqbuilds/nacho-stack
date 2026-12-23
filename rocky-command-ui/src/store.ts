import { create } from "zustand";
import type {
  AgentState,
  AlertItem,
  AgentSnapshot,
  Approval,
  AuditRow,
  Envelope,
  GpuStat,
  KanbanRollup,
  KanbanSourceState,
  KanbanTask,
  LlmStat,
  Mission,
  ServiceStat,
  SourceState,
  TelemetryState,
  ToolEvent,
  VisionStat,
  VoiceStat,
} from "./types";

export interface CpuStat {
  pct: number;
  ramUsedGb: number;
  ramTotalGb: number;
  ts: number;
}

/** Phase D §4: live Hermes kanban collection — strictly separate from the
 *  mock mission/agent activity. Fields mirror the backend KanbanAdapter
 *  view exactly; nothing is inferred from unrelated app state. */
export interface KanbanState {
  /** Honest source state (Phase D §6): LIVE / STALE / UNAVAILABLE. */
  sourceState: KanbanSourceState;
  /** Real task rows from the backend, keyed by their own `id` field. */
  tasks: KanbanTask[];
  /** Backend rollup counts, used verbatim when valid. */
  rollup: KanbanRollup | null;
  /** Epoch ms of the last successful snapshot (null until first success). */
  lastSuccessTs: number | null;
  /** Epoch ms of the last poll attempt (success or failure). */
  lastAttemptTs: number | null;
  /** Most recent poll error, or null after a success. */
  lastError: string | null;
  /** Backend envelope timestamp (`ts`), for display. */
  serverTs: string | null;
}

export interface AppState {
  agentState: AgentState;
  audioAmp: number;
  /** True only while real Rocky TTS audio is playing (not the mock feed). */
  ttsSpeaking: boolean;
  /** Live voice envelope 0..1 from the playing TTS audio — drives the jaw. */
  ttsAmp: number;
  ampHist: number[];
  llm: LlmStat;
  gpus: GpuStat[];
  cpu: CpuStat;
  mission: Mission;
  services: ServiceStat[];
  voice: VoiceStat;
  vision: VisionStat;
  events: ToolEvent[];
  approvals: Approval[];
  alerts: AlertItem[];
  audit: AuditRow[];
  lastUpdate: number;
  auditOpen: boolean;
  /** Active rendering quality profile — driven by measured frame time (see SphereStage). */
  renderProfile: "cinematic" | "operations";
  setRenderProfile: (p: "cinematic" | "operations") => void;
  /** NN-6: an Ops drawer is open — SphereStage pans the face up out from under it. */
  opsPanelOpen: boolean;
  setOpsPanelOpen: (open: boolean) => void;
  /** Increment C real chat signals: streaming in flight / last chat error. */
  chatBusy: boolean;
  chatError: string | null;
  setChatActivity: (busy: boolean, error?: string | null) => void;
  /** Dev-only deterministic state override (test hook __ROCKY_SET_STATE__). */
  stateOverride: AgentState | null;
  setStateOverride: (s: AgentState | null) => void;
  /** Phase 2: real rocky-ops telemetry sources. */
  telemetry: TelemetryState;
  /** Phase 3: projected Hermes agent lifecycle, or null before first success. */
  agent: AgentSnapshot | null;
  /** Merge a validated /api/snapshot: source states + every measurable
   *  subject. Unmeasured subjects become UNAVAILABLE/zero-dash, never a
   *  mock value presented as live. */
  applyTelemetrySnapshot: (snap: unknown) => void;
  /** A failed poll keeps the last good values but marks the feed stale. */
  markTelemetryFailure: (error: string) => void;
  /** Phase D: live Hermes kanban from rocky-ops — kept strictly separate from
   *  the mock mission and the agent presentation state (selectAgentState). */
  kanban: KanbanState;
  /** Store a validated backend snapshot; source state becomes LIVE.
   *  Unchanged task/rollup content keeps the previous references so React
   *  selectors don't rerender on identical polls. */
  applyKanbanSnapshot: (snap: {
    tasks: KanbanTask[];
    rollup: Record<string, number>;
    serverTs: string;
  }) => void;
  /** Record a poll failure WITHOUT erasing the last successful snapshot:
   *  UNAVAILABLE until the first success, STALE afterwards (Phase D §6). */
  markKanbanFailure: (error: string) => void;
  decide: (id: string, decision: "approved" | "rejected") => void;
  ackAlert: (id: string) => void;
  setAuditOpen: (open: boolean) => void;
}

const t = Date.now();

/** Phase 2 telemetry helpers — read only validated envelope payloads. */
function sourceEnvelopes(
  sources: Record<string, unknown>,
  name: string,
): Envelope[] {
  const src = sources[name] as { envelopes?: unknown } | undefined;
  if (!Array.isArray(src?.envelopes)) return [];
  return src.envelopes.filter((e): e is Envelope => !!e && typeof e === "object");
}

function metric(envs: Envelope[], subject: string): Record<string, number> | null {
  const e = envs.find((x) => x.subject === subject && x.kind === "metric");
  const values = (e?.payload as { values?: unknown } | undefined)?.values;
  if (!values || typeof values !== "object") return null;
  const out: Record<string, number> = {};
  for (const [k, v] of Object.entries(values)) {
    if (typeof v === "number" && Number.isFinite(v)) out[k] = v;
  }
  return out;
}

function stateOf(envs: Envelope[], subject: string): Envelope | null {
  return envs.find((x) => x.subject === subject && x.kind === "state") ?? null;
}

function parseModel(phase: string | null | undefined): string | null {
  const m = /model=([^\s]+)/.exec(phase ?? "");
  return m?.[1] ?? null;
}

/** Cheap structural equality on the fields the UI shows — lets identical
 *  polls keep the same array references (no unnecessary rerenders). */
function sameTasks(a: KanbanTask[], b: KanbanTask[]): boolean {
  if (a.length !== b.length) return false;
  for (let i = 0; i < a.length; i++) {
    const x = a[i];
    const y = b[i];
    if (
      x.id !== y.id ||
      x.title !== y.title ||
      x.status !== y.status ||
      x.block_kind !== y.block_kind ||
      x.assignee !== y.assignee ||
      x.step !== y.step
    ) {
      return false;
    }
  }
  return true;
}

function sameRollup(a: KanbanRollup | null, b: Record<string, number> | null): boolean {
  if (a === null || b === null) return a === b;
  const ka = Object.keys(a);
  const kb = Object.keys(b);
  if (ka.length !== kb.length) return false;
  for (const k of ka) {
    if (a[k] !== b[k]) return false;
  }
  return true;
}

export const useStore = create<AppState>((set) => ({
  agentState: "idle",
  audioAmp: 0,
  ttsSpeaking: false,
  ttsAmp: 0,
  ampHist: new Array(96).fill(0),
  llm: {
    model: "qwen4-35b-a3b-ud-iq4_xs",
    runtime: "Strata @ 127.0.0.1:8080",
    genTokS: 0,
    prefillTokS: 0,
    ttft: 0,
    promptTokens: 0,
    contextUsed: 18_400,
    contextMax: 131_072,
    kvUsedPct: 14,
    queue: 0,
    errors: 0,
    mtpAcceptPct: 0,
    tokHist: new Array(120).fill(0),
    ts: t,
  },
  gpus: [
    {
      name: "GPU 0 · RTX 3060 12GB",
      vramUsedGb: 9.2,
      vramTotalGb: 12,
      util: 0,
      temp: 54,
      power: 38,
      powerLimit: 170,
      throttle: null,
      utilHist: new Array(120).fill(0),
      ts: t,
    },
    {
      name: "GPU 1 · RTX 3060 Ti 8GB",
      vramUsedGb: 2.1,
      vramTotalGb: 8,
      util: 0,
      temp: 46,
      power: 21,
      powerLimit: 160,
      throttle: null,
      utilHist: new Array(120).fill(0),
      ts: t,
    },
  ],
  cpu: { pct: 12, ramUsedGb: 21.4, ramTotalGb: 64, ts: t },
  mission: {
    title: "TASK 07 · rocky-command-ui",
    objective: "Deliver Phase 1 mock prototype of the Rocky command center",
    stage: "PLANNING",
    action: "Parsing design brief into component inventory",
    next: "Scaffold Vite + React project",
    blocked: null,
    steps: [
      { label: "Objective understood", status: "complete", detail: "Design brief parsed; 13 sections mapped" },
      { label: "Planning", status: "active", detail: "Component inventory + data mapping drafted" },
      { label: "Tool execution", status: "waiting", detail: "Scaffold, sphere, panels" },
      { label: "Verification", status: "waiting", detail: "Build + visual check" },
      { label: "Mission completion", status: "waiting", detail: "Handoff report" },
    ],
    verified: 1,
    total: 5,
  },
  services: [
    { id: "strata", name: "Strata LLM", status: "ok", detail: "127.0.0.1:8080 · /metrics live", ts: t },
    { id: "rocky-tts", name: "Rocky TTS", status: "ok", detail: "XTTS 59720 · RVC 59721", ts: t },
    { id: "vision", name: "Vision (mmproj)", status: "warn", detail: "Last observation stale > 10 min", ts: t },
    { id: "hermes", name: "Hermes Agent", status: "ok", detail: "Adapter read-only", ts: t },
    { id: "frigate", name: "Frigate (LAN)", status: "unavailable", detail: "Not probed in Phase 1", ts: t },
  ],
  voice: {
    ttsEngine: "XTTS v2 + RVC (rocky-tts)",
    sttEngine: "Hermes voice pipeline",
    voice: "Rocky (MK-3) / Merida fallback",
    ttfa: 0,
    synthMs: 0,
    rtf: 0,
    audioS: 0,
    chunkQueue: 0,
    playback: "idle",
    mic: "UNAVAILABLE",
    interrupt: "none",
    gpuAllocPct: 0,
    ts: t,
  },
  vision: {
    service: "Strata vision (mmproj)",
    model: "qwen4-vl-mmproj",
    lastCaptureTs: t - 14 * 60_000,
    captureMs: 240,
    inferMs: 3_100,
    ocr: null,
    observation: "Desktop shows IDE with command-center repo open",
    stale: true,
    watching: false,
    ts: t - 14 * 60_000,
  },
  events: [],
  approvals: [
    {
      id: "apr-1",
      action: "service.restart",
      params: "rocky-tts (XTTS server, port 59720)",
      risk: "high",
      status: "pending",
      source: "mock",
      detail: "Requested by mission TASK 07 · recovery path after synth timeout",
    },
    {
      id: "apr-2",
      action: "file.write",
      params: "C:\\AI\\nacho-stack\\docs\\rocky-command-center\\08-build-log.md",
      risk: "low",
      status: "pending",
      source: "mock",
      detail: "Requested by mission TASK 07 · append build log",
    },
  ],
  alerts: [
    {
      id: "alt-1",
      ts: t - 14 * 60_000,
      severity: "warn",
      title: "Vision observation stale",
      detail: "Last screenshot inference is older than 10 minutes",
      ack: false,
    },
  ],
  audit: [
    { ts: t - 3_600_000, actor: "system", action: "boot rocky-ops adapter (mock)", outcome: "ok" },
  ],
  lastUpdate: t,
  auditOpen: false,
  chatBusy: false,
  chatError: null,
  stateOverride: null,
  telemetry: {
    sources: {},
    lastSuccessTs: null,
    lastAttemptTs: null,
    lastError: null,
    pollFailed: false,
  },
  agent: null,
  kanban: {
    sourceState: "UNAVAILABLE",
    tasks: [],
    rollup: null,
    lastSuccessTs: null,
    lastAttemptTs: null,
    lastError: null,
    serverTs: null,
  },
  applyKanbanSnapshot: (snap) =>
    set((s) => {
      const now = Date.now();
      // Keep previous references when content is unchanged → no rerenders.
      const tasks = sameTasks(s.kanban.tasks, snap.tasks) ? s.kanban.tasks : snap.tasks;
      const rollup = sameRollup(s.kanban.rollup, snap.rollup)
        ? s.kanban.rollup
        : (snap.rollup as KanbanRollup);
      return {
        kanban: {
          sourceState: "LIVE",
          tasks,
          rollup,
          lastSuccessTs: now,
          lastAttemptTs: now,
          lastError: null,
          serverTs: snap.serverTs,
        },
      };
    }),
  markKanbanFailure: (error) =>
    set((s) => ({
      kanban: {
        ...s.kanban,
        // A failed poll never erases the last successful snapshot; it only
        // degrades the honest source state (Phase D §6).
        sourceState: s.kanban.lastSuccessTs === null ? "UNAVAILABLE" : "STALE",
        lastAttemptTs: Date.now(),
        lastError: error,
      },
    })),
  /** Merge a validated /api/snapshot. All source subjects are mapped from
   *  envelope data; a source that is not ok makes its panel UNAVAILABLE with
   *  the backend's reason, never a mock or zero standing in for a reading. */
  applyTelemetrySnapshot: (snap) =>
    set((s) => {
      const root = snap as { ts?: unknown; sources?: Record<string, unknown> } | null;
      if (!root || typeof root !== "object") return {};
      const ts = typeof root.ts === "string" ? Date.parse(root.ts) : Date.now();
      const sources = root.sources ?? {};
      const sourceStates: Record<string, SourceState> = {};
      for (const [name, raw] of Object.entries(sources)) {
        const src = raw as { status?: unknown; reason?: unknown } | undefined;
        const status =
          src?.status === "ok" || src?.status === "partial" || src?.status === "unavailable"
            ? src.status
            : "unavailable";
        sourceStates[name] = {
          status,
          reason: typeof src?.reason === "string" ? src.reason : null,
          ts,
        };
      }

      // LLM — Strata engine metrics + latest completed request.
      const strataEnv = sourceEnvelopes(sources, "strata_metrics");
      const request = metric(strataEnv, "strata.llm.request");
      const live = metric(strataEnv, "strata.llm.live");
      const engine = metric(strataEnv, "strata.engine.metrics");
      const engineState = stateOf(strataEnv, "strata.engine");
      const enginePhase = (engineState?.payload as { phase?: string } | undefined)?.phase;
      const strataState = sourceStates["strata_metrics"];
      const strataOk = strataState?.status === "ok";
      const llm: LlmStat = strataOk
        ? {
            ...s.llm,
            model: parseModel(enginePhase) ?? s.llm.model,
            runtime: "Strata @ 127.0.0.1:8080 · live /metrics",
            genTokS: live?.tok_s ?? request?.decode_tok_s ?? 0,
            prefillTokS: live?.prefill_tok_s_mean ?? 0,
            ttft: request?.ttft_s ?? request?.first_engine_token_s ?? 0,
            promptTokens: live?.prompt_tokens ?? request?.prompt_tokens ?? 0,
            contextUsed: live?.prompt_tokens ?? request?.prompt_tokens ?? s.llm.contextUsed,
            contextMax: engine?.max_context ?? s.llm.contextMax,
            kvUsedPct: 0,
            queue: live?.queued ?? 0,
            errors: 0,
            mtpAcceptPct: 0,
            ts,
          }
        : {
            ...s.llm,
            model: "UNAVAILABLE",
            runtime: strataState?.reason ?? "Strata telemetry unavailable",
            ts,
          };

      // GPUs — per-GPU nvidia-smi rows plus power rows.
      const nvidiaEnv = sourceEnvelopes(sources, "nvidia-smi");
      const nvidiaOk = sourceStates["nvidia-smi"]?.status === "ok";
      const gpus: GpuStat[] = nvidiaOk
        ? nvidiaEnv
            .filter(
              (e) =>
                e.kind === "metric" &&
                /^gpu\[\d+\] /.test(e.subject) &&
                !e.subject.endsWith(" power"),
            )
            .map((e) => {
              const m = /^gpu\[(\d+)\] (.+)$/.exec(e.subject);
              const values = (e.payload as { values?: Record<string, number> }).values ?? {};
              const power = metric(nvidiaEnv, `${e.subject} power`);
              const name = m ? `GPU ${m[1]} · ${m[2]}` : e.subject;
              const prev = s.gpus.find((g) => g.name === name);
              return {
                name,
                vramUsedGb: (values.memory_used_mib ?? 0) / 1024,
                vramTotalGb: (values.memory_total_mib ?? 0) / 1024,
                util: values.utilization_percent ?? 0,
                temp: values.temperature_c ?? 0,
                power: power?.power_draw_w ?? null,
                powerLimit: power?.power_limit_w ?? null,
                throttle: null,
                utilHist: [
                  ...(prev?.utilHist ?? new Array(120).fill(0)),
                  values.utilization_percent ?? 0,
                ].slice(-120),
                ts,
              };
            })
        : [];

      // CPU/RAM — host adapter metric pair.
      const hostEnv = sourceEnvelopes(sources, "host");
      const hostOk = sourceStates["host"]?.status === "ok";
      const cpuMetric = metric(hostEnv, "host.cpu");
      const ramMetric = metric(hostEnv, "host.ram");
      const cpu =
        hostOk && cpuMetric && ramMetric
          ? {
              pct: cpuMetric.cpu_percent ?? 0,
              ramUsedGb: ramMetric.ram_used_gb ?? 0,
              ramTotalGb: ramMetric.ram_total_gb ?? 0,
              ts,
            }
          : { pct: 0, ramUsedGb: 0, ramTotalGb: 0, ts };

      // Voice — no request metrics are synthesized from a health probe.
      const voiceState = sourceStates["voice"];
      const voiceStatus = voiceState?.status ?? "unavailable";
      const voice: VoiceStat =
        voiceStatus === "ok"
          ? {
              ...s.voice,
              ttsEngine: "XTTS/RVC — reachable; request telemetry pending",
              playback: "idle",
              ts,
            }
          : {
              ...s.voice,
              ttsEngine:
                voiceStatus === "partial"
                  ? "XTTS/RVC — PARTIAL (see source reason)"
                  : "UNAVAILABLE",
              playback: "unavailable",
              ttfa: 0,
              synthMs: 0,
              rtf: 0,
              audioS: 0,
              chunkQueue: 0,
              ts,
            };

      // Service pips — derived from rocky-ops source states, not the old
      // hardcoded service list.
      const serviceDefs: Array<[string, string, string]> = [
        ["strata_metrics", "Strata LLM", "/metrics · /health"],
        ["voice", "Rocky TTS", "XTTS 59720 · RVC 59721"],
        ["hermes.gateway", "Hermes Agent", "gateway state"],
        ["hermes.kanban", "Hermes Kanban", "read-only tasks"],
        ["nvidia-smi", "GPUs", "per-GPU nvidia-smi"],
        ["host", "Host", "CPU/RAM/sensors"],
        ["frigate", "Frigate", "LAN NVR"],
      ];
      const services: ServiceStat[] = serviceDefs.map(([id, name, detail]) => {
        const st = sourceStates[id];
        const status = st?.status === "ok" ? "ok" : st?.status === "partial" ? "warn" : "unavailable";
        return {
          id,
          name,
          status,
          detail:
            st?.status === "ok"
              ? detail
              : `${detail} — ${st?.reason ?? st?.status ?? "not configured"}`,
          ts,
        };
      });

      // Phase 3: Hermes agent lifecycle projection from OTel spans. The
      // backend view carries only real evidence; a missing source leaves the
      // last good projection (or null before the first success) and the panel
      // is driven by the source status, never by a placeholder.
      const agentEnv = sourceEnvelopes(sources, "hermes.agent");
      const agentState = stateOf(agentEnv, "state");
      const agentView = agentState?.payload as AgentSnapshot | undefined;
      const agentSource = sourceStates["hermes.agent"];
      const agentUsable =
        agentSource?.status !== "unavailable" &&
        !!agentView &&
        agentView.source === "hermes.agent";
      const agent = agentUsable ? agentView : s.agent;

      return {
        telemetry: {
          sources: sourceStates,
          lastSuccessTs: ts,
          lastAttemptTs: ts,
          lastError: null,
          pollFailed: false,
        },
        llm,
        gpus,
        cpu,
        voice,
        services,
        agent,
      };
    }),
  markTelemetryFailure: (error) =>
    set((s) => {
      const first = s.telemetry.lastSuccessTs === null;
      return {
        telemetry: {
          ...s.telemetry,
          lastAttemptTs: Date.now(),
          lastError: error,
          pollFailed: true,
        },
        // Before the first successful snapshot there is no real data at all:
        // clear the mock defaults so no zero/mock value can masquerade as live.
        ...(first
          ? {
              llm: { ...s.llm, model: "UNAVAILABLE", runtime: error, ts: Date.now() },
              gpus: [] as GpuStat[],
              cpu: { pct: 0, ramUsedGb: 0, ramTotalGb: 0, ts: Date.now() },
              voice: {
                ...s.voice,
                ttsEngine: "UNAVAILABLE",
                playback: "unavailable",
                ttfa: 0,
                synthMs: 0,
                rtf: 0,
                audioS: 0,
                chunkQueue: 0,
                ts: Date.now(),
              },
              services: [] as ServiceStat[],
              agent: null,
            }
          : {}),
      };
    }),
  setChatActivity: (busy, error = null) => set({ chatBusy: busy, chatError: error }),
  setStateOverride: (s) => set({ stateOverride: s }),
  renderProfile: "cinematic",
  setRenderProfile: (p) => set({ renderProfile: p }),
  opsPanelOpen: false,
  setOpsPanelOpen: (open) => set({ opsPanelOpen: open }),
  decide: (id, decision) =>
    set((s) => ({
      approvals: s.approvals.map((a) => (a.id === id ? { ...a, status: decision } : a)),
      audit: [
        { ts: Date.now(), actor: "user", action: `${decision} ${id}`, outcome: "recorded" },
        ...s.audit,
      ],
    })),
  ackAlert: (id) =>
    set((s) => ({
      alerts: s.alerts.map((a) => (a.id === id ? { ...a, ack: true } : a)),
    })),
  setAuditOpen: (open) => set({ auditOpen: open }),
}));

/** Increment C / IA-D2: the face state is DERIVED from real signals with a
 *  fixed precedence — speaking > thinking > error > waiting > base state.
 *  The mock demo cycle (base agentState, badged MOCK DATA in the TopBar) keeps
 *  running, but real activity always wins. `waiting` counts only live-source
 *  approvals so seeded demo data can never fake agent attention (IA-D3). */
export function selectAgentState(s: AppState): AgentState {
  if (s.stateOverride) return s.stateOverride;
  if (s.ttsSpeaking) return "speaking";
  if (s.chatBusy) return "thinking";
  if (s.chatError) return "error";
  if (s.agent?.state === "ACTIVE") {
    // The face consumes the projected lifecycle; it never decides what
    // Rocky does. A tool call is not completion: VERIFYING stays thinking.
    if (s.agent.approvals.pending > 0) return "waiting";
    switch (s.agent.lifecycle) {
      case "AWAITING_APPROVAL":
        return "waiting";
      case "EXECUTING":
        return "tool";
      case "VERIFYING":
      case "PLANNING":
        return "thinking";
      case "COMPLETED":
        return "idle";
      case "FAILED":
        return "error";
      case "CANCELLED":
        return "warning";
      default:
        return s.agentState;
    }
  }
  if (s.approvals.some((a) => a.status === "pending" && a.source !== "mock")) return "waiting";
  return s.agentState;
}