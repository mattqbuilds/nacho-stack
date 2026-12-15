export type AgentState =
  | "idle"
  | "listening"
  | "thinking"
  | "speaking"
  | "tool"
  | "waiting"
  | "warning"
  | "error";

export type Freshness =
  | "LIVE"
  | "MEASURED"
  | "DERIVED"
  | "ESTIMATED"
  | "HISTORICAL"
  | "STALE"
  | "UNAVAILABLE"
  | "MOCK";

export type Severity = "info" | "ok" | "warn" | "crit" | "none";

export interface Envelope {
  id: string;
  ts: number;
  domain: string;
  kind: "metric" | "state" | "event" | "alert" | "approval";
  source: string;
  freshness: Freshness;
  severity: Severity;
  subject: string;
  payload: Record<string, unknown>;
  reason: string | null;
}

export interface ToolEvent {
  id: string;
  ts: number;
  tool: string;
  operation: string;
  args: string;
  result: string;
  durationMs: number;
  error: string | null;
  resources: string[];
  verification: "pass" | "fail" | "pending" | "na";
}

export interface Approval {
  id: string;
  action: string;
  params: string;
  risk: "low" | "high";
  status: "pending" | "approved" | "rejected";
  detail: string;
  /** Origin of the request. Only "live" approvals drive the face's waiting
   *  state (IA-D2/D3) — seeded demo data must never fake agent attention. */
  source?: "mock" | "live";
}

export interface MissionStep {
  label: string;
  status: "complete" | "active" | "waiting";
  detail: string;
}

export interface Mission {
  title: string;
  objective: string;
  stage: string;
  action: string;
  next: string;
  blocked: string | null;
  steps: MissionStep[];
  verified: number;
  total: number;
}

export interface GpuStat {
  name: string;
  vramUsedGb: number;
  vramTotalGb: number;
  util: number;
  temp: number;
  power: number;
  powerLimit: number;
  throttle: string | null;
  utilHist: number[];
  ts: number;
}

export interface LlmStat {
  model: string;
  runtime: string;
  genTokS: number;
  prefillTokS: number;
  ttft: number;
  promptTokens: number;
  contextUsed: number;
  contextMax: number;
  kvUsedPct: number;
  queue: number;
  errors: number;
  mtpAcceptPct: number;
  tokHist: number[];
  ts: number;
}

export interface ServiceStat {
  id: string;
  name: string;
  status: "ok" | "warn" | "dead" | "unavailable";
  detail: string;
  ts: number;
}

export interface VoiceStat {
  ttsEngine: string;
  sttEngine: string;
  voice: string;
  ttfa: number;
  synthMs: number;
  rtf: number;
  audioS: number;
  chunkQueue: number;
  playback: string;
  mic: "UNAVAILABLE";
  interrupt: string;
  gpuAllocPct: number;
  ts: number;
}

export interface VisionStat {
  service: string;
  model: string;
  lastCaptureTs: number | null;
  captureMs: number | null;
  inferMs: number | null;
  ocr: string | null;
  observation: string | null;
  stale: boolean;
  watching: boolean;
  ts: number;
}

export interface AlertItem {
  id: string;
  ts: number;
  severity: "warn" | "crit";
  title: string;
  detail: string;
  ack: boolean;
}

export interface AuditRow {
  ts: number;
  actor: string;
  action: string;
  outcome: string;
}

/* ── Phase D: live Hermes kanban source (rocky-ops /api/snapshot) ───────── */

/** One task row exactly as the backend KanbanAdapter serves it (view.tasks[]).
 *  No invented fields — anything the backend adds later flows through as-is
 *  via the index signature. */
export interface KanbanTask {
  id: string;
  title: string;
  status: string;
  assignee?: string | null;
  step?: string | null;
  block_kind?: string | null;
  created?: string | null;
  completed?: string | null;
  [key: string]: unknown;
}

/** Backend rollup counts (view.rollup) — used verbatim when valid. */
export interface KanbanRollup {
  done?: number;
  blocked?: number;
  running?: number;
  total?: number;
  [key: string]: number | undefined;
}

/** Honest source state for the live task collection (Phase D §6).
 *  LIVE        — recent successful backend response.
 *  STALE       — last success exists but freshness threshold exceeded / poll failed.
 *  UNAVAILABLE — no usable snapshot has ever been retrieved. */
export type KanbanSourceState = "LIVE" | "STALE" | "UNAVAILABLE";