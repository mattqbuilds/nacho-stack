import { useCallback, useEffect, useRef, useState } from "react";
import { useStore } from "./store";
import { startTelemetryPolling, stopTelemetryPolling } from "./live/telemetry";
import SphereStage from "./components/SphereStage";
import {
  ActivityStream,
  AgentPanel,
  ApprovalsPanel,
  HardwarePanel,
  LLMPanel,
  MissionPanel,
  SourcesPanel,
  VisionPanel,
  VoicePanel,
} from "./components/Panels";
import { ChatPanel } from "./components/ChatPanel";
import { OpsNav } from "./components/OpsNav";
import { StatusRibbon } from "./components/StatusRibbon";
import type { ServiceStat } from "./types";

const STATUS_COLOR: Record<ServiceStat["status"], string> = {
  ok: "#00e5ff",
  warn: "#ffb300",
  dead: "#ff2957",
  unavailable: "#6b7a94",
};

function TopBar() {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(t);
  }, []);
  const alerts = useStore((s) => s.alerts).filter((a) => !a.ack);
  const setAuditOpen = useStore((s) => s.setAuditOpen);
  const telemetry = useStore((s) => s.telemetry);
  const sourceCount = Object.keys(telemetry.sources).length;
  const okCount = Object.values(telemetry.sources).filter((s) => s.status === "ok").length;
  const badge =
    sourceCount === 0
      ? "NO TELEMETRY"
      : okCount === sourceCount
        ? "LIVE TELEMETRY"
        : "DEGRADED TELEMETRY";
  const badgeColor = sourceCount === 0 ? "var(--color-t2)" : okCount === sourceCount ? "var(--color-cyan)" : "var(--color-warn)";
  return (
    /* Phase 1 (portrait): flex children get shrink-0 + whitespace-nowrap so
       nothing reflows into wrapped text; secondary badges shorten via the
       dual-span trick instead of disappearing (identity + privacy labels kept). */
    <header className="glass-bar flex h-12 items-center gap-3 overflow-hidden px-4 portrait:gap-2">
      {/* Phase 5: wordmark on the shared type token (was an ad-hoc 19px). */}
      <span className="t-app shrink-0 whitespace-nowrap">ROCKY // COMMAND CENTER</span>
      <span className="t-status shrink-0 whitespace-nowrap rounded border px-2 py-0.5" style={{ color: badgeColor, borderColor: badgeColor }}>
        <span className="portrait:hidden">{badge}</span>
        <span className="hidden portrait:inline">{sourceCount === 0 ? "NO TELEMETRY" : okCount === sourceCount ? "LIVE" : "DEGRADED"}</span>
      </span>
      <span className="t-status shrink-0 whitespace-nowrap rounded border border-ok/40 bg-ok/10 px-2 py-0.5 text-ok">
        <span className="portrait:hidden">LOCAL · 100% PRIVATE</span>
        <span className="hidden portrait:inline">LOCAL</span>
      </span>
      <span className="t-status shrink-0 whitespace-nowrap rounded border border-magenta/60 bg-magenta/10 px-2 py-0.5 text-magenta portrait:hidden">
        NOIR·v2
      </span>
      <div className="min-w-0 flex-1" />
      {alerts.length > 0 && (
        <span className="t-status shrink-0 whitespace-nowrap rounded border border-warn/50 bg-warn/10 px-2 py-0.5 text-warn">
          ⚠ {alerts.length} alert{alerts.length > 1 ? "s" : ""}
        </span>
      )}
      <button onClick={() => setAuditOpen(true)}
        className="btn-ghost shrink-0 whitespace-nowrap rounded px-2 py-0.5 text-[12px]">
        Audit trail
      </button>
      <span className="num t-bar shrink-0 whitespace-nowrap text-t1">{now.toLocaleTimeString()}</span>
    </header>
  );
}

function ServicePip({ s }: { s: ServiceStat }) {
  return (
    <div className="flex items-center gap-1.5" title={`${s.name}: ${s.detail}`}>
      <span className="glow-dot h-2 w-2 rounded-full"
        style={{ background: STATUS_COLOR[s.status], color: STATUS_COLOR[s.status] }} />
      <span className="t-label">{s.name}</span>
    </div>
  );
}

function BottomBar() {
  const services = useStore((s) => s.services);
  const llm = useStore((s) => s.llm);
  const agent = useStore((s) => s.agent);
  const kanban = useStore((s) => s.kanban);
  const approvals = agent?.approvals.pending ?? 0;
  const lastUpdate = useStore((s) => s.lastUpdate);
  const liveDone = kanban.sourceState === "LIVE" ? kanban.rollup?.done : null;
  const liveTotal = kanban.sourceState === "LIVE" ? kanban.rollup?.total : null;
  const progress = liveTotal && liveTotal > 0 ? Math.round(((liveDone ?? 0) / liveTotal) * 100) : null;
  const ready = services.every((s) => s.status === "ok");
  return (
    /* D-3: portrait condenses the footer to one row — readiness/mission/
       approvals moved up to the status ribbon, pips stay inline. */
    <footer className="glass-bar glass-bar--top flex h-14 items-center gap-5 px-4 portrait:h-auto portrait:min-h-10 portrait:gap-x-4 portrait:py-1.5">
      {/* Phase 5: bottom-bar labels/values on shared tokens. */}
      {/* D-3: readiness moved to the status ribbon (portrait). */}
      <div className="flex flex-col portrait:hidden">
        <span className="t-label">System readiness</span>
        <span className={`num t-bar ${ready ? "text-ok" : "text-warn"}`}>
          {ready ? "OPERATIONAL" : "DEGRADED"}
        </span>
      </div>
      <div className="divider-v h-8 portrait:hidden" />
      {/* D-3: mission progress moved to the status ribbon (portrait). */}
      <div className="flex flex-col portrait:hidden">
        <span className="t-label">Mission progress</span>
        <span className="num t-bar text-cyan">
        {progress !== null ? `${progress}% · live kanban` : "— · awaiting kanban"}
      </span>
      </div>
      <div className="divider-v h-8 portrait:hidden" />
      <div className="flex flex-col">
        <span className="t-label">Throughput</span>
        <span className="num t-bar text-t0">{llm.genTokS.toFixed(1)} tok/s</span>
      </div>
      <div className="divider-v h-8 portrait:hidden" />
      {/* D-3: portrait keeps the pips inline — readiness/mission/approvals
          moved to the status ribbon, so the footer is one condensed row. */}
      <div className="flex min-w-0 flex-1 flex-wrap items-center gap-x-4 gap-y-1">
        {services.map((s) => <ServicePip key={s.id} s={s} />)}
      </div>
      {approvals > 0 && (
        <span className="t-status rounded border border-crit/50 bg-crit/10 px-2 py-0.5 text-crit portrait:hidden">
          {approvals} pending approval{approvals > 1 ? "s" : ""}
        </span>
      )}
      <span className="num t-meta">
        telemetry {new Date(lastUpdate).toLocaleTimeString()}
      </span>
    </footer>
  );
}

function AuditDrawer() {
  const open = useStore((s) => s.auditOpen);
  const setOpen = useStore((s) => s.setAuditOpen);
  const audit = useStore((s) => s.audit);
  if (!open) return null;
  return (
    <div className="modal-scrim fixed inset-0 z-50 flex justify-end" onClick={() => setOpen(false)}>
      <div className="modal-glass h-full w-[420px] rounded-l-2xl p-4" onClick={(e) => e.stopPropagation()}>
        <div className="mb-3 flex items-center justify-between">
          <h2 className="panel-title">AUDIT TRAIL</h2>
          <button onClick={() => setOpen(false)} className="btn-ghost rounded px-1.5 text-[13px]">✕</button>
        </div>
        <div className="flex flex-col gap-1">
          {audit.map((r, i) => (
            <div key={i} className="rounded border border-line bg-bg2 px-2 py-1 text-[12px]">
              <span className="num t-meta">{new Date(r.ts).toLocaleString()}</span>
              <span className="ml-2 text-t1">{r.actor}</span>
              <span className="ml-2 text-t0">{r.action}</span>
              <span className="ml-2 text-ok">{r.outcome}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

export default function App() {
  useEffect(() => {
    // Phase 2: one live snapshot loop feeds kanban + hardware/LLM/voice
    // telemetry from rocky-ops. The mock feed is intentionally not started:
    // no mock values may appear as live while a real source exists.
    startTelemetryPolling();
    return () => stopTelemetryPolling();
  }, []);

  // ---- Rocky voice: XTTS server @ 127.0.0.1:59720 via the /tts dev proxy ----
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const ampTimerRef = useRef<number | null>(null);
  const speakToken = useRef(0);
  // Resolver for the currently-playing chunk's playback promise — stopSpeak()
  // invokes it so a paused audio element can't leave the speak() loop pending
  // forever (onended never fires on pause).
  const audioResolveRef = useRef<(() => void) | null>(null);
  const [speaking, setSpeaking] = useState(false);
  // Phase 1: full-chat mode — chat takes the whole center column and the
  // face stage yields; toggled from the Chat header, back to the face dock.
  const [chatFull, setChatFull] = useState(false);
  // Phase 3a: is the comms channel carrying traffic? Idle → compact chat dock
  // and the face stage absorbs the freed portrait space; active → chat grows.
  const [chatActive, setChatActive] = useState(false);
  // Phase 3b: chat minimizes to its header status strip — the message list,
  // streaming reader, and TTS keep running while hidden; the freed vertical
  // space goes back to the face stage. Persisted across reloads (rail-key
  // convention).
  const [chatMin, setChatMin] = useState(() => {
    try { return localStorage.getItem("rocky.chat.min") === "1"; } catch { return false; }
  });
  const toggleChatMin = useCallback(() => {
    setChatMin((v) => {
      try { localStorage.setItem("rocky.chat.min", v ? "0" : "1"); } catch { /* ignore */ }
      return !v;
    });
  }, []);
  // Rail collapse — panels slide all the way to the screen edge so the face
  // stage owns the full viewport (portrait displays, e.g. Dell S2725QS
  // 2160×3840 @ 120Hz). Persisted across reloads.
  const [leftOpen, setLeftOpen] = useState(() => {
    try { return localStorage.getItem("rocky.rail.left") !== "0"; } catch { return true; }
  });
  const [rightOpen, setRightOpen] = useState(() => {
    try { return localStorage.getItem("rocky.rail.right") !== "0"; } catch { return true; }
  });
  const toggleRail = useCallback((side: "left" | "right") => {
    const key = side === "left" ? "rocky.rail.left" : "rocky.rail.right";
    if (side === "left") {
      setLeftOpen((v) => { try { localStorage.setItem(key, v ? "0" : "1"); } catch { /* ignore */ } return !v; });
    } else {
      setRightOpen((v) => { try { localStorage.setItem(key, v ? "0" : "1"); } catch { /* ignore */ } return !v; });
    }
  }, []);

  const stopAmpTimer = () => {
    if (ampTimerRef.current != null) {
      clearInterval(ampTimerRef.current);
      ampTimerRef.current = null;
    }
  };

  // Comms STOP: supersedes the running speak() loop (token bump), kills
  // playback, and resets the voice state — the in-flight speak() promise
  // resolves promptly so callers awaiting it unblock.
  const stopSpeak = useCallback(() => {
    speakToken.current++;
    const a = audioRef.current;
    audioRef.current = null;
    if (a) {
      a.onended = null;
      a.onerror = null;
      a.pause();
    }
    // Unblock the pending chunk promise so the superseded speak() loop exits.
    const resolve = audioResolveRef.current;
    audioResolveRef.current = null;
    resolve?.();
    stopAmpTimer();
    setSpeaking(false);
    useStore.setState({ ttsSpeaking: false, ttsAmp: 0 });
  }, []);

  const speak = useCallback(async (text: string) => {
    // Strip markdown-ish noise so XTTS doesn't read out asterisks/brackets.
    const clean = text.replace(/[#*`>_~[\]()]/g, " ").replace(/\s+/g, " ").trim();
    if (!clean) return;
    const capped = clean.length > 900 ? `${clean.slice(0, 900)}…` : clean;
    // Sentence-level chunks so the first words play while the rest synthesizes.
    const chunks = (capped.match(/[^.!?…]+[.!?…]*/g) ?? [capped]).map((s) => s.trim()).filter(Boolean);
    const my = ++speakToken.current; // a newer speak() supersedes this one
    stopAmpTimer();
    setSpeaking(true);
    useStore.setState({ ttsSpeaking: true });

    // Lip sync: route playback through an AnalyserNode and push the real RMS
    // envelope into the store — the sphere's jaw opens/closes with the voice.
    const ampBuf = new Uint8Array(256);
    const startLipSync = (el: HTMLAudioElement) => {
      try {
        if (!audioCtxRef.current) audioCtxRef.current = new AudioContext();
        const ctx = audioCtxRef.current;
        void ctx.resume();
        const analyser = ctx.createAnalyser();
        analyser.fftSize = 256;
        ctx.createMediaElementSource(el).connect(analyser);
        analyser.connect(ctx.destination);
        ampTimerRef.current = window.setInterval(() => {
          analyser.getByteTimeDomainData(ampBuf);
          let sum = 0;
          for (let i = 0; i < ampBuf.length; i++) {
            const v = (ampBuf[i] - 128) / 128;
            sum += v * v;
          }
          const rms = Math.sqrt(sum / ampBuf.length);
          useStore.setState({ ttsAmp: Math.min(1, rms * 4) });
        }, 50);
      } catch {
        // Web Audio unavailable — synthetic talk envelope fallback.
        const t0 = performance.now();
        ampTimerRef.current = window.setInterval(() => {
          const t = (performance.now() - t0) / 1000;
          useStore.setState({
            ttsAmp: 0.3 + 0.45 * Math.abs(Math.sin(t * 7.3) * Math.sin(t * 2.9 + 1.1)),
          });
        }, 50);
      }
    };

    try {
      for (const chunk of chunks) {
        if (speakToken.current !== my) return;
        const res = await fetch("/tts/", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text: chunk }),
        });
        if (!res.ok) throw new Error(`TTS HTTP ${res.status}`);
        const url = URL.createObjectURL(await res.blob());
        await new Promise<void>((resolve, reject) => {
          const a = new Audio(url);
          audioRef.current?.pause();
          audioRef.current = a;
          a.onended = () => { audioResolveRef.current = null; URL.revokeObjectURL(url); resolve(); };
          a.onerror = () => { audioResolveRef.current = null; URL.revokeObjectURL(url); reject(new Error("audio playback failed")); };
          audioResolveRef.current = resolve;
          startLipSync(a);
          void a.play().catch(reject);
        });
      }
    } finally {
      if (speakToken.current === my) {
        stopAmpTimer();
        setSpeaking(false);
        useStore.setState({ ttsSpeaking: false, ttsAmp: 0 });
      }
    }
  }, []);

  return (
    <div className="flex h-full flex-col">
      <TopBar />
      <div className="relative flex min-h-0 flex-1">
        {/* Left rail — collapses fully to the screen edge (width animates to
            0); the fixed-width inner column keeps panels from squashing
            during the slide. */}
        <aside
          inert={!leftOpen}
          className={`shrink-0 overflow-hidden transition-[width] duration-300 ease-out portrait:hidden ${leftOpen ? "w-[300px]" : "w-0"}`}
        >
          <div className="flex h-full w-[300px] flex-col gap-3 overflow-y-auto border-r border-line p-3">
            <MissionPanel />
            <AgentPanel />
            <ApprovalsPanel />
            <ActivityStream />
          </div>
        </aside>
        {/* Center stage — face-first (Phase 1): the particle face is the
            primary visual element; chat is a compact bounded dock beneath it,
            expandable to full-chat mode on demand (face stage yields then). */}
        <main className="flex min-w-0 flex-1 flex-col gap-3 p-3">
          {!chatFull && (
            /* Phase 3a: idle chat is a compact dock, so the face stage takes
               the freed portrait space uncapped (Phase 4 refines framing).
               Once the channel is active the 44vh cap returns and chat
               flex-grows for the conversation log. Landscape unchanged.
               Phase 3b: a minimized chat also yields uncapped stage space. */
            <div
              className={`stage-bezel relative min-h-0 flex-1 ${chatActive && !chatMin ? "portrait:max-h-[44vh]" : ""}`}
            >
              <SphereStage />
            </div>
          )}
          {/* D-1: status ribbon — always-visible bridge between stage and chat;
              carries state, SPEAKING, readiness + approvals in portrait. */}
          <StatusRibbon />
          <ChatPanel
            className={chatFull
              ? "min-h-0 flex-1"
              /* Phase 3b: minimized → auto height, header status strip only;
                 everything below it belongs to the face stage. */
              : chatMin
                ? "shrink-0"
                /* Phase 3a: portrait idle → fixed compact dock (no mission
                   content, no void); active → flex-grows with min-h guard.
                   Landscape keeps the fixed dock in both states. */
                : chatActive
                  ? "h-[210px] 2xl:h-[250px] landscape:shrink-0 portrait:h-auto portrait:min-h-[18vh] portrait:flex-1"
                  : "h-[210px] 2xl:h-[250px] shrink-0 portrait:h-[170px]"}
            speaking={speaking}
            onSpeak={speak}
            onStopSpeak={stopSpeak}
            expanded={chatFull}
            onToggleExpanded={() => setChatFull((v) => !v)}
            minimized={chatMin}
            onToggleMin={toggleChatMin}
            onActiveChange={setChatActive}
          />
        </main>
        {/* Right rail — same edge-collapse behavior as the left. */}
        <aside
          inert={!rightOpen}
          className={`shrink-0 overflow-hidden transition-[width] duration-300 ease-out portrait:hidden ${rightOpen ? "w-[320px]" : "w-0"}`}
        >
          <div className="flex h-full w-[320px] flex-col gap-3 overflow-y-auto border-l border-line p-3">
            <LLMPanel />
            <HardwarePanel />
            <VoicePanel />
            <SourcesPanel />
            <VisionPanel />
          </div>
        </aside>
        {/* Edge tabs — slim handles that ride the rail/stage boundary. Open:
            tap to push the rail off-screen. Collapsed: they sit flush against
            the screen edge to bring the rail back. */}
        <button
          type="button"
          onClick={() => toggleRail("left")}
          aria-expanded={leftOpen}
          aria-label={leftOpen ? "Collapse left rail to screen edge" : "Expand left rail"}
          title={leftOpen ? "Collapse left rail" : "Expand left rail"}
          className="rail-tab absolute top-1/2 z-20 -translate-y-1/2 rounded-r-md transition-[left] duration-300 ease-out portrait:hidden"
          style={{ left: leftOpen ? 300 : 0 }}
        >
          {leftOpen ? "◂" : "▸"}
        </button>
        <button
          type="button"
          onClick={() => toggleRail("right")}
          aria-expanded={rightOpen}
          aria-label={rightOpen ? "Collapse right rail to screen edge" : "Expand right rail"}
          title={rightOpen ? "Collapse right rail" : "Expand right rail"}
          className="rail-tab absolute top-1/2 z-20 -translate-y-1/2 rounded-l-md transition-[right] duration-300 ease-out portrait:hidden"
          style={{ right: rightOpen ? 320 : 0 }}
        >
          {rightOpen ? "▸" : "◂"}
        </button>
      </div>
      {/* Portrait operational navigation (tab strip + drawer). Renders nothing
          in landscape — the rails own those panels there. */}
      <OpsNav />
      <BottomBar />
      <AuditDrawer />
    </div>
  );
}