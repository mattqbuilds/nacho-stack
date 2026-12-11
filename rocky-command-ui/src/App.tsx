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
    <header className="glass-bar flex h-12 items-center gap-4 px-4">
      <span className="neon-text text-[15px] font-bold tracking-widest text-cyan">ROCKY // COMMAND CENTER</span>
      <span className="rounded border border-violet-400/50 bg-violet-400/10 px-2 py-0.5 text-[11px] font-semibold text-violet-300">
        MOCK DATA — Phase 1 prototype
      </span>
      <span className="rounded border border-ok/40 bg-ok/10 px-2 py-0.5 text-[11px] text-ok">LOCAL · 100% PRIVATE</span>
      <span className="num rounded border border-magenta/60 bg-magenta/10 px-2 py-0.5 text-[11px] font-bold text-magenta shadow-[0_0_10px_rgba(255,45,149,0.4)]">
        NOIR·v2
      </span>
      <div className="flex-1" />
      {alerts.length > 0 && (
        <span className="num rounded border border-warn/50 bg-warn/10 px-2 py-0.5 text-[11px] text-warn">
          ⚠ {alerts.length} alert{alerts.length > 1 ? "s" : ""}
        </span>
      )}
      <button onClick={() => setAuditOpen(true)}
        className="btn-ghost rounded px-2 py-0.5 text-[11px]">
        Audit trail
      </button>
      <span className="num text-[12px] text-t1">{now.toLocaleTimeString()}</span>
    </header>
  );
}

function ServicePip({ s }: { s: ServiceStat }) {
  return (
    <div className="flex items-center gap-1.5" title={`${s.name}: ${s.detail}`}>
      <span className="glow-dot h-2 w-2 rounded-full"
        style={{ background: STATUS_COLOR[s.status], color: STATUS_COLOR[s.status] }} />
      <span className="text-[11px] text-t1">{s.name}</span>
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
    <footer className="glass-bar glass-bar--top flex h-14 items-center gap-5 px-4">
      <div className="flex flex-col">
        <span className="text-[9px] uppercase tracking-[0.14em] text-t2">System readiness</span>
        <span className={`num text-[12px] font-bold ${ready ? "text-ok" : "text-warn"}`}>
          {ready ? "OPERATIONAL" : "DEGRADED"}
        </span>
      </div>
      <div className="divider-v h-8" />
      <div className="flex flex-col">
        <span className="text-[9px] uppercase tracking-[0.14em] text-t2">Mission progress</span>
        <span className="num text-[12px] font-bold text-cyan">{progress}% · {mission.stage}</span>
      </div>
      <div className="divider-v h-8" />
      <div className="flex flex-col">
        <span className="text-[9px] uppercase tracking-[0.14em] text-t2">Throughput</span>
        <span className="num text-[12px] text-t0">{llm.genTokS.toFixed(1)} tok/s</span>
      </div>
      <div className="divider-v h-8" />
      <div className="flex flex-1 flex-wrap items-center gap-3">
        {services.map((s) => <ServicePip key={s.id} s={s} />)}
      </div>
      {approvals > 0 && (
        <span className="num rounded border border-crit/50 bg-crit/10 px-2 py-0.5 text-[11px] text-crit">
          {approvals} pending approval{approvals > 1 ? "s" : ""}
        </span>
      )}
      <span className="num text-[11px] text-t2">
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
          <h2 className="text-[13px] font-semibold tracking-wide text-t0">AUDIT TRAIL</h2>
          <button onClick={() => setOpen(false)} className="btn-ghost rounded px-1.5 text-[12px]">✕</button>
        </div>
        <div className="flex flex-col gap-1">
          {audit.map((r, i) => (
            <div key={i} className="rounded border border-line bg-bg2 px-2 py-1 text-[11px]">
              <span className="num text-t2">{new Date(r.ts).toLocaleString()}</span>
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
      <div className="flex min-h-0 flex-1">
        {/* Left rail */}
        <aside className="flex w-[360px] shrink-0 flex-col gap-3 overflow-y-auto border-r border-line p-3">
          <MissionPanel />
          <ApprovalsPanel />
        </aside>
        {/* Center stage */}
        <main className="flex min-w-0 flex-1 flex-col">
          <div className="min-h-0 flex-1">
            <SphereStage />
          </div>
          <div className="flex h-[320px] shrink-0 gap-3 border-t border-line p-3">
            <ChatPanel className="min-h-0 flex-[2]" speaking={speaking} onSpeak={speak} />
            <div className="flex min-w-0 flex-1 flex-col">
              <ActivityStream />
            </div>
            <div className="flex w-[300px] shrink-0 flex-col">
              <VoicePanel />
            </div>
          </div>
        </main>
        {/* Right rail */}
        <aside className="flex w-[380px] shrink-0 flex-col gap-3 overflow-y-auto border-l border-line p-3">
          <LLMPanel />
          <HardwarePanel />
          <VisionPanel />
        </aside>
      </div>
      <BottomBar />
      <AuditDrawer />
    </div>
  );
}