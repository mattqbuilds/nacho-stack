import { useCallback, useEffect, useRef, useState } from "react";
import { useStore } from "./store";
import { startMockFeed, stopMockFeed } from "./mock/feed";
import SphereStage from "./components/SphereStage";
import {
  ActivityStream,
  ApprovalsPanel,
  HardwarePanel,
  LLMPanel,
  MissionPanel,
  VisionPanel,
  VoicePanel,
} from "./components/Panels";
import { ChatPanel } from "./components/ChatPanel";
import { OpsNav } from "./components/OpsNav";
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
  return (
    /* Phase 1 (portrait): flex children get shrink-0 + whitespace-nowrap so
       nothing reflows into wrapped text; secondary badges shorten via the
       dual-span trick instead of disappearing (identity + privacy labels kept). */
    <header className="glass-bar flex h-12 items-center gap-3 overflow-hidden px-4 portrait:gap-2">
      {/* Phase 5: wordmark on the shared type token (was an ad-hoc 19px). */}
      <span className="t-app shrink-0 whitespace-nowrap">ROCKY // COMMAND CENTER</span>
      <span className="t-status shrink-0 whitespace-nowrap rounded border border-violet-400/50 bg-violet-400/10 px-2 py-0.5 text-violet-300">
        <span className="portrait:hidden">MOCK DATA — Phase 1 prototype</span>
        <span className="hidden portrait:inline">MOCK · PROTO</span>
      </span>
      <span className="t-status shrink-0 whitespace-nowrap rounded border border-ok/40 bg-ok/10 px-2 py-0.5 text-ok">
        <span className="portrait:hidden">LOCAL · 100% PRIVATE</span>
        <span className="hidden portrait:inline">LOCAL</span>
      </span>
      <span className="t-status shrink-0 whitespace-nowrap rounded border border-magenta/60 bg-magenta/10 px-2 py-0.5 text-magenta shadow-[0_0_10px_rgba(255,45,149,0.4)] portrait:hidden">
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
  const mission = useStore((s) => s.mission);
  const llm = useStore((s) => s.llm);
  const approvals = useStore((s) => s.approvals).filter((a) => a.status === "pending").length;
  const lastUpdate = useStore((s) => s.lastUpdate);
  const progress = Math.round((mission.verified / mission.total) * 100);
  const ready = services.every((s) => s.status === "ok");
  return (
    /* Portrait: footer wraps to two compact rows instead of overflowing —
       every status item stays visible (nothing is removed), secondary
       service pips group onto their own line. */
    <footer className="glass-bar glass-bar--top flex h-14 items-center gap-5 px-4 portrait:h-auto portrait:min-h-14 portrait:flex-wrap portrait:gap-x-6 portrait:gap-y-1.5 portrait:py-2">
      {/* Phase 5: bottom-bar labels/values on shared tokens. */}
      <div className="flex flex-col">
        <span className="t-label">System readiness</span>
        <span className={`num t-bar ${ready ? "text-ok" : "text-warn"}`}>
          {ready ? "OPERATIONAL" : "DEGRADED"}
        </span>
      </div>
      <div className="divider-v h-8 portrait:hidden" />
      <div className="flex flex-col">
        <span className="t-label">Mission progress</span>
        <span className="num t-bar text-cyan">{progress}% · {mission.stage}</span>
      </div>
      <div className="divider-v h-8 portrait:hidden" />
      <div className="flex flex-col">
        <span className="t-label">Throughput</span>
        <span className="num t-bar text-t0">{llm.genTokS.toFixed(1)} tok/s</span>
      </div>
      <div className="divider-v h-8 portrait:hidden" />
      {/* Portrait: service pips drop to their own full-width row instead of
          being squeezed between metrics and the telemetry stamp. */}
      <div className="flex flex-1 flex-wrap items-center gap-x-4 gap-y-1 portrait:w-full portrait:flex-none portrait:order-last portrait:border-t portrait:border-line/60 portrait:pt-1.5">
        {services.map((s) => <ServicePip key={s.id} s={s} />)}
      </div>
      {approvals > 0 && (
        <span className="t-status rounded border border-crit/50 bg-crit/10 px-2 py-0.5 text-crit">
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
    startMockFeed();
    return () => stopMockFeed();
  }, []);

  // ---- Rocky voice: XTTS server @ 127.0.0.1:59720 via the /tts dev proxy ----
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const ampTimerRef = useRef<number | null>(null);
  const speakToken = useRef(0);
  const [speaking, setSpeaking] = useState(false);
  // Phase 1: full-chat mode — chat takes the whole center column and the
  // face stage yields; toggled from the Chat header, back to the face dock.
  const [chatFull, setChatFull] = useState(false);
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
          a.onended = () => { URL.revokeObjectURL(url); resolve(); };
          a.onerror = () => { URL.revokeObjectURL(url); reject(new Error("audio playback failed")); };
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
          className={`shrink-0 overflow-hidden transition-[width] duration-300 ease-out portrait:hidden ${leftOpen ? "w-[360px]" : "w-0"}`}
        >
          <div className="flex h-full w-[360px] flex-col gap-3 overflow-y-auto border-r border-line p-3">
            <MissionPanel />
            <ApprovalsPanel />
            <ActivityStream />
          </div>
        </aside>
        {/* Center stage — face-first (Phase 1): the particle face is the
            primary visual element; chat is a compact bounded dock beneath it,
            expandable to full-chat mode on demand (face stage yields then). */}
        <main className="flex min-w-0 flex-1 flex-col gap-3 p-3">
          {!chatFull && (
            /* Portrait: the face stage is height-capped (~half the viewport)
               so it never dominates the screen; camera framing/proportions
               are untouched — R3F resizes the canvas, fov/z stay fixed. */
            <div className="relative min-h-0 flex-1 portrait:max-h-[50vh]">
              <SphereStage />
            </div>
          )}
          <ChatPanel
            className={chatFull
              ? "min-h-0 flex-1"
              /* Portrait: stage is capped at 50vh; chat must claim ALL the
                 remaining height (flex-1, no max-h) or a dead band opens
                 between chat and the footer. Chat's message log is itself a
                 min-h-0 overflow-y-auto flex child, so it stays bounded and
                 self-scrolling at any viewport height. */
              : "h-[210px] shrink-0 2xl:h-[250px] portrait:h-auto portrait:min-h-[200px] portrait:flex-1"}
            speaking={speaking}
            onSpeak={speak}
            expanded={chatFull}
            onToggleExpanded={() => setChatFull((v) => !v)}
          />
        </main>
        {/* Right rail — same edge-collapse behavior as the left. */}
        <aside
          inert={!rightOpen}
          className={`shrink-0 overflow-hidden transition-[width] duration-300 ease-out portrait:hidden ${rightOpen ? "w-[380px]" : "w-0"}`}
        >
          <div className="flex h-full w-[380px] flex-col gap-3 overflow-y-auto border-l border-line p-3">
            <LLMPanel />
            <HardwarePanel />
            <VoicePanel />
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
          style={{ left: leftOpen ? 360 : 0 }}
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
          style={{ right: rightOpen ? 380 : 0 }}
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