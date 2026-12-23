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
  | "PARTIAL"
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
  power: number | null;
  powerLimit: number | null;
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

/* ── Phase 2: real rocky-ops telemetry sources ─────────────────────────── */

export interface SourceState {
  status: "ok" | "partial" | "unavailable";
  reason: string | null;
  ts: number;
}

export interface TelemetryState {
  /** rocky-ops source name -> its last-known status and reason. */
  sources: Record<string, SourceState>;
  lastSuccessTs: number | null;
  lastAttemptTs: number | null;
  lastError: string | null;
  /** True after a poll failure; last good values are kept, never erased. */
  pollFailed: boolean;
}

/* ── Phase 3: Hermes agent lifecycle (real OTel spans + session metadata) ── */

export interface AgentTask {
  session_id: string | null;
  title: string | null;
  model: string | null;
  provider: string | null;
  turn: number | null;
  started_at: string | null;
  last_activity_at: string | null;
  message_count: number | null;
  tool_call_count: number | null;
  last_activity_description: string | null;
  reason: string | null;
}

export interface AgentTool {
  tool: string;
  status: string;
  duration_ms: number | null;
  returncode: number | null;
  outcome: string | null;
  result_chars: number | null;
  output_chars: number | null;
  truncated: boolean;
  tool_call_id: string | null;
  session_id: string | null;
  start: string | null;
  end: string | null;
  command_preview: string | null;
  error_message?: string | null;
}

export interface AgentApproval {
  pattern_key: string | null;
  choice: string | null;
  granted: boolean | null;
  timed_out: boolean | null;
  decided_by: string | null;
  duration_ms: number | null;
  surface: string | null;
  tool_call_id: string | null;
  conversation_id: string | null;
  start: string | null;
  end: string | null;
}

export interface AgentError {
  name: string | null;
  status: string;
  duration_ms: number | null;
  tool: string | null;
  returncode: number | null;
  session_id: string | null;
  start: string | null;
  end: string | null;
  error_message: string | null;
}

export interface AgentSnapshot {
  source: string;
  freshness: string;
  state: "ACTIVE" | "STALE" | "IDLE";
  lifecycle: string;
  basis: string;
  updated_at: string | null;
  age_s: number;
  task: AgentTask | null;
  plan_step: { value: string | null; status: string; reason: string | null };
  tool_executing: AgentTool | null;
  tool_result: AgentTool | null;
  approvals: {
    latest: AgentApproval | null;
    recent: AgentApproval[];
    pending: number;
    count: number;
    reason: string | null;
  };
  verification: { latest: AgentTool | null; reason: string | null };
  errors: {
    latest: AgentError | null;
    count: number;
    retry_count: number | null;
    retry_reason: string | null;
    reason: string | null;
  };
}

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