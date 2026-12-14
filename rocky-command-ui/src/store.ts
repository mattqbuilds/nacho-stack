import { create } from "zustand";
import type {
  AgentState,
  AlertItem,
  Approval,
  AuditRow,
  GpuStat,
  LlmStat,
  Mission,
  ServiceStat,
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
  decide: (id: string, decision: "approved" | "rejected") => void;
  ackAlert: (id: string) => void;
  setAuditOpen: (open: boolean) => void;
}

const t = Date.now();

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
  if (s.approvals.some((a) => a.status === "pending" && a.source !== "mock")) return "waiting";
  return s.agentState;
}