import { useStore } from "../store";
import type { AgentState, ToolEvent } from "../types";

/**
 * MOCK FEED — Phase 1 only.
 * Drives the UI with clearly-labeled synthetic data so the visual prototype
 * can be signed off before real telemetry adapters land (Phase 2+).
 * Every value produced here is tagged source="mock" in the event envelopes.
 */

let seq = 0;
const id = () => `mock-${++seq}`;

const AGENT_SCRIPT: { state: AgentState; holdMs: number }[] = [
  { state: "idle", holdMs: 4000 },
  { state: "listening", holdMs: 3000 },
  { state: "thinking", holdMs: 5000 },
  { state: "tool", holdMs: 4000 },
  { state: "speaking", holdMs: 6000 },
  { state: "idle", holdMs: 3000 },
];

const TOOL_EVENTS: Omit<ToolEvent, "id" | "ts">[] = [
  {
    tool: "read_file",
    operation: "read design brief",
    args: "pasted_content_2026-12-11.txt",
    result: "1527 tokens parsed",
    durationMs: 42,
    error: null,
    resources: ["disk"],
    verification: "pass",
  },
  {
    tool: "terminal",
    operation: "probe Strata /metrics",
    args: "curl http://127.0.0.1:8080/metrics",
    result: "200 OK · 14 keys",
    durationMs: 118,
    error: null,
    resources: ["gpu0", "strata"],
    verification: "pass",
  },
  {
    tool: "write_file",
    operation: "write component inventory",
    args: "docs/rocky-command-center/03-component-inventory.md",
    result: "1121 bytes written",
    durationMs: 23,
    error: null,
    resources: ["disk"],
    verification: "pending",
  },
  {
    tool: "nvidia_smi",
    operation: "sample GPU telemetry",
    args: "--query-gpu=utilization.gpu,memory.used,temperature.gpu",
    result: "gpu0 76% · 9.2GB · 54C",
    durationMs: 310,
    error: null,
    resources: ["gpu0", "gpu1"],
    verification: "pass",
  },
];

function pushEvent() {
  const tpl = TOOL_EVENTS[Math.floor(Math.random() * TOOL_EVENTS.length)];
  const ev: ToolEvent = { ...tpl, id: id(), ts: Date.now() };
  useStore.setState((s) => ({ events: [ev, ...s.events].slice(0, 60) }));
}

function jitter(base: number, amp: number, min = 0, max = Infinity) {
  return Math.min(max, Math.max(min, base + (Math.random() - 0.5) * amp));
}

let timer: ReturnType<typeof setInterval> | null = null;
let stateTimer: ReturnType<typeof setTimeout> | null = null;
let scriptIdx = 0;

function tick() {
  const s = useStore.getState();
  const now = Date.now();
  const st = s.agentState;
  const busy = st === "thinking" || st === "speaking" || st === "tool";

  // LLM telemetry (mock)
  const gen = busy ? jitter(72, 14, 40, 95) : 0;
  const prefill = st === "thinking" ? jitter(840, 120, 600, 1100) : 0;
  const tokHist = [...s.llm.tokHist.slice(1), gen];
  useStore.setState((prev) => ({
    llm: {
      ...prev.llm,
      genTokS: gen,
      prefillTokS: prefill,
      ttft: st === "thinking" ? jitter(0.84, 0.2, 0.5, 1.4) : prev.llm.ttft,
      promptTokens: st === "thinking" ? Math.round(jitter(4218, 400, 2000, 9000)) : prev.llm.promptTokens,
      contextUsed: Math.min(prev.llm.contextMax, prev.llm.contextUsed + (busy ? Math.round(gen / 4) : 0)),
      kvUsedPct: Math.min(95, prev.llm.kvUsedPct + (busy ? 0.2 : 0)),
      queue: busy ? (Math.random() < 0.15 ? 1 : 0) : 0,
      tokHist,
      ts: now,
    },
    lastUpdate: now,
  }));

  // GPU telemetry (mock)
  useStore.setState((prev) => ({
    gpus: prev.gpus.map((g, i) => {
      const util = i === 0 ? (busy ? jitter(76, 18, 20, 99) : jitter(6, 4, 0, 20)) : jitter(12, 8, 0, 40);
      return {
        ...g,
        util,
        temp: Math.round(jitter(i === 0 ? 62 : 48, 4, 35, 85)),
        power: Math.round(jitter(i === 0 ? 118 : 34, 20, 15, i === 0 ? 170 : 160)),
        vramUsedGb: i === 0 ? jitter(9.4, 0.4, 8.5, 11.5) : jitter(2.2, 0.2, 1.8, 3),
        utilHist: [...g.utilHist.slice(1), util],
        ts: now,
      };
    }),
    cpu: {
      pct: Math.round(jitter(18, 10, 4, 60)),
      ramUsedGb: jitter(22, 1.5, 18, 30),
      ramTotalGb: 64,
      ts: now,
    },
  }));

  // Voice (mock) — synthesis activity while speaking
  if (st === "speaking") {
    useStore.setState((prev) => ({
      voice: {
        ...prev.voice,
        ttfa: prev.voice.ttfa || 1.4,
        synthMs: jitter(5600, 800, 3000, 8000),
        rtf: 0.34,
        audioS: jitter(16, 4, 4, 40),
        chunkQueue: Math.floor(jitter(1.5, 1.5, 0, 3)),
        playback: "playing",
        gpuAllocPct: jitter(18, 6, 8, 40),
        ts: now,
      },
    }));
  } else if (prev_playback_reset()) {
    useStore.setState((prev) => ({
      voice: { ...prev.voice, playback: "idle", chunkQueue: 0, ts: now },
    }));
  }
}

let wasSpeaking = false;
function prev_playback_reset() {
  const st = useStore.getState().agentState;
  const cur = st === "speaking";
  const changed = wasSpeaking && !cur;
  wasSpeaking = cur;
  return changed;
}

function audioTick() {
  const st = useStore.getState().agentState;
  const amp =
    st === "speaking"
      ? Math.abs(Math.sin(Date.now() / 180)) * (0.5 + Math.random() * 0.5)
      : st === "listening"
        ? Math.random() * 0.25
        : 0;
  useStore.setState((prev) => ({
    audioAmp: amp,
    ampHist: [...prev.ampHist.slice(1), amp],
  }));
}

function runScript() {
  const step = AGENT_SCRIPT[scriptIdx % AGENT_SCRIPT.length];
  scriptIdx++;
  useStore.setState({ agentState: step.state });
  if (step.state === "tool") pushEvent();
  stateTimer = setTimeout(runScript, step.holdMs);
}

export function startMockFeed() {
  if (timer) return;
  timer = setInterval(tick, 1000);
  setInterval(audioTick, 120);
  runScript();
}

export function stopMockFeed() {
  if (timer) clearInterval(timer);
  if (stateTimer) clearTimeout(stateTimer);
  timer = null;
  stateTimer = null;
}