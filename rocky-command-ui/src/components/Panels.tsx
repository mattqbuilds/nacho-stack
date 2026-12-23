import { useEffect, useRef, useState } from "react";
import uPlot from "uplot";
import "uplot/dist/uPlot.min.css";
import { useStore } from "../store";
import type { AgentTool, Freshness, KanbanTask } from "../types";

/* ---------- shared bits ---------- */

const FRESH_COLOR: Record<Freshness, string> = {
  LIVE: "#00ff9f",
  MEASURED: "#00ff9f",
  DERIVED: "#00e5ff",
  ESTIMATED: "#ffb300",
  HISTORICAL: "#8a7fa8",
  STALE: "#ffb300",
  UNAVAILABLE: "#ff2957",
  PARTIAL: "#ffb300",
  MOCK: "#b44dff",
};

function reasonText(reason: string | null, max = 260): string {
  if (!reason) return "";
  return reason.length > max ? `${reason.slice(0, max)}…` : reason;
}

export function FreshTag({ f, ts }: { f: Freshness; ts?: number }) {
  const age = ts ? Math.round((Date.now() - ts) / 1000) : null;
  return (
    <span className="num inline-flex items-center gap-1 text-[14px] font-semibold" style={{ color: FRESH_COLOR[f] }}>
      {/* CR-1 pass 2: the glow-dot carries the state; the label text stays flat. */}
      <span className="glow-dot inline-block h-1.5 w-1.5 rounded-full" style={{ background: FRESH_COLOR[f] }} />
      {f}
      {age !== null && age > 60 ? ` · ${Math.floor(age / 60)}m ago` : ""}
    </span>
  );
}

export function Panel({
  title,
  fresh,
  ts,
  children,
  className = "",
  id,
}: {
  title: string;
  fresh: Freshness;
  ts?: number;
  children: React.ReactNode;
  className?: string;
  /** Stable storage key for collapsed state; defaults to the title. */
  id?: string;
}) {
  const key = `rocky.panel.collapsed.${id ?? title}`;
  const [collapsed, setCollapsed] = useState(() => {
    try {
      return localStorage.getItem(key) === "1";
    } catch {
      return false;
    }
  });
  const toggle = () =>
    setCollapsed((c) => {
      const next = !c;
      try {
        localStorage.setItem(key, next ? "1" : "0");
      } catch {
        /* storage unavailable — collapse still works for the session */
      }
      return next;
    });
  // When collapsed the panel shrinks to its header: drop stretch classes
  // (flex-1/min-h-0) but keep visual modifiers like hud-panel--magenta.
  const shown = collapsed ? className.replace(/\bflex-1\b|\bmin-h-0\b/g, "").trim() : className;
  return (
    <section className={`hud-panel flex flex-col p-2 ${collapsed ? "" : "gap-1"} ${shown}`}>
      <header
        role="button"
        tabIndex={0}
        aria-expanded={!collapsed}
        aria-label={collapsed ? `Expand ${title}` : `Collapse ${title}`}
        title={collapsed ? "Expand panel" : "Collapse panel"}
        onClick={toggle}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            toggle();
          }
        }}
        className="flex cursor-pointer items-center justify-between gap-2 select-none"
      >
        <h2 className="panel-title flex items-center gap-2">
          <span
            aria-hidden
            className={`text-[12px] text-t2 transition-transform duration-200 ${collapsed ? "-rotate-90" : ""}`}
          >
            ▼
          </span>
          {title}
        </h2>
        <FreshTag f={fresh} ts={ts} />
      </header>
      {/* Vertical collapse: grid-template-rows 1fr → 0fr animates the body
          height smoothly; inert + aria-hidden keep collapsed controls out of
          the tab order and the a11y tree. */}
      <div className="collapse-wrap min-h-0 flex-1" data-collapsed={collapsed}>
        <div
          className="collapse-inner flex min-h-0 flex-col gap-1"
          aria-hidden={collapsed}
          inert={collapsed}
        >
          {children}
        </div>
      </div>
    </section>
  );
}

function Stat({ label, value, unit, warn }: { label: string; value: string | number; unit?: string; warn?: boolean }) {
  // Compact single-row stat: label + value share one baseline. The old
  // two-row stack (label over an 18px value) pushed the right rail past the
  // viewport bottom at 1080p; inlining halves row height, glow colours kept.
  return (
    <div className="flex min-w-0 items-baseline gap-1.5">
      <span className="shrink-0 text-[11px] uppercase tracking-[0.06em] text-t2">{label}</span>
      <span
        className={`num truncate text-[15px] font-bold ${warn ? "text-warn" : "text-t0"}`}
        /* CR-1 pass 2: warn (amber) glow = state, kept. Normal values are
           flat phosphor — the rail has enough emissive elements already. */
        style={warn ? { textShadow: "0 0 10px rgba(255,179,0,0.7)" } : undefined}
      >
        {value}
        {unit && <span className="ml-0.5 text-[12px] font-normal text-t2">{unit}</span>}
      </span>
    </div>
  );
}

/* ---------- uPlot mini chart ---------- */

function MiniChart({ data, color, height = 30 }: { data: number[]; color: string; height?: number }) {
  const ref = useRef<HTMLDivElement>(null);
  const chart = useRef<uPlot | null>(null);

  useEffect(() => {
    if (!ref.current) return;
    chart.current = new uPlot(
      {
        width: ref.current.clientWidth || 300,
        height,
        // uPlot's default build treats the x axis as TIME (FEAT_TIME=true),
        // which formatted our sample indices as epoch dates ("12/31/69 5:00pm").
        // Force plain numeric distribution AND hide the x axis — sparklines only
        // need the trend line. Y-axis labels stay; their stroke is readable gray
        // (uPlot's #000 default is invisible on the noir background).
        scales: { x: { time: false } },
        axes: [
          { show: false },
          { stroke: "#9db1cf", grid: { stroke: "#24314d" }, font: "14px ui-monospace, SFMono-Regular, Menlo, monospace", size: 34 },
        ],
        series: [{}, { stroke: color, width: 2.5, fill: color + "33" }],
        legend: { show: false },
        cursor: { sync: { key: "rocky" }, show: false },
      },
      [data.map((_, i) => i), data],
      ref.current,
    );
    const ro = new ResizeObserver(() => {
      if (ref.current && chart.current) chart.current.setSize({ width: ref.current.clientWidth, height });
    });
    ro.observe(ref.current);
    return () => { ro.disconnect(); chart.current?.destroy(); chart.current = null; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    chart.current?.setData([data.map((_, i) => i), data]);
  }, [data]);

  return <div ref={ref} style={{ height, filter: `drop-shadow(0 0 6px ${color}66)` }} />;
}

/* ---------- LLM panel ---------- */

export function LLMPanel() {
  const llm = useStore((s) => s.llm);
  const telemetry = useStore((s) => s.telemetry);
  const src = telemetry.sources["strata_metrics"];
  const live = src?.status === "ok";
  const stale = telemetry.pollFailed && src?.status === "ok";
  const fresh = live ? "LIVE" : stale ? "STALE" : "UNAVAILABLE";
  const pct = ((llm.contextUsed / llm.contextMax) * 100).toFixed(1);
  return (
    <Panel title="LLM Telemetry" fresh={fresh} ts={llm.ts} className="hud-panel--violet">
      {src && (
        <div
          className={`mb-1 rounded px-1.5 py-1 text-[12px] ${live ? "bg-ok/10 text-ok" : "hatch text-crit"}`}
          title={live ? undefined : src.reason ?? undefined}
        >
          {live && stale
            ? "STALE — poll failed, last values kept"
            : live
              ? "live /metrics · latest completed request"
              : "UNAVAILABLE — "}
          {live ? "" : reasonText(src.reason)}
        </div>
      )}
      {live ? (
        <>
          <div className="grid grid-cols-3 gap-x-2 gap-y-0.5">
            <Stat label="Gen last" value={llm.genTokS.toFixed(1)} unit="tok/s" />
            <Stat label="Prefill" value={llm.prefillTokS ? llm.prefillTokS.toFixed(0) : "—"} unit="tok/s" />
            <Stat label="TTFT last" value={llm.ttft ? llm.ttft.toFixed(2) : "—"} unit="s" />
            <Stat label="Prompt last" value={llm.promptTokens || "—"} unit="tok" />
            <Stat label="Queue" value={llm.queue} warn={llm.queue > 0} />
            <Stat label="Errors" value={llm.errors} warn={llm.errors > 0} />
          </div>
          {/* Stage C §4: context gauge sits in a recessed instrumentation well. */}
          <div className="well rounded-sm px-2 py-1">
            <div className="mb-0.5 flex justify-between text-[14px] text-t2">
              <span>Context {llm.contextUsed.toLocaleString()} / {llm.contextMax.toLocaleString()} ({pct}%)</span>
              <span>KV {llm.kvUsedPct ? llm.kvUsedPct.toFixed(0) + "%" : "—"}</span>
            </div>
            <div className="h-1.5 overflow-hidden rounded bg-bg3">
              <div className="bar-fill h-full bg-cyan text-cyan transition-all" style={{ width: `${pct}%` }} />
            </div>
          </div>
          <MiniChart data={llm.tokHist} color="#00e5ff" />
          <div className="text-[14px] text-t2">
            {llm.model} · {llm.runtime} · MTP accept {llm.mtpAcceptPct || "—"}%
          </div>
        </>
      ) : (
        <div className="hatch flex h-16 items-center justify-center rounded border border-dashed border-line bg-bg2 px-2 text-center text-[13px] text-t2">
          No Strata telemetry — see source reason
        </div>
      )}
    </Panel>
  );
}

/* ---------- Hardware panel ---------- */

export function HardwarePanel() {
  const gpus = useStore((s) => s.gpus);
  const cpu = useStore((s) => s.cpu);
  const telemetry = useStore((s) => s.telemetry);
  const gpuSrc = telemetry.sources["nvidia-smi"];
  const hostSrc = telemetry.sources["host"];
  const gpuLive = gpuSrc?.status === "ok";
  const hostLive = hostSrc?.status === "ok";
  const stale = telemetry.pollFailed && gpuLive;
  const fresh = gpuLive ? (stale ? "STALE" : "LIVE") : "UNAVAILABLE";
  return (
    <Panel title="Hardware" fresh={fresh} ts={gpus[0]?.ts}>
      {!gpuLive && (
        <div className="hatch mb-1 rounded border border-dashed border-line bg-bg2 px-2 py-1 text-[13px] text-crit">
          GPU telemetry unavailable — {gpuSrc?.reason ?? gpuSrc?.status ?? "not configured"}
        </div>
      )}
      {gpuLive &&
        gpus.map((g) => (
          <div key={g.name} className={`rounded-md border p-1.5 ${
            /* Stage C §4: per-GPU bays — emerald when healthy, crimson when hot
               or throttled. Health color is semantic, never decorative. */
            g.temp > 75 || g.throttle ? "border-crit/50 bg-crit/5" : "border-emerald/30 bg-bg2/60"
          }`}>
            <div className="mb-0.5 flex items-center justify-between gap-2">
              <span className="text-[14px] font-semibold text-t1">{g.name}</span>
              {g.throttle && <span className="text-[14px] text-crit">{g.throttle}</span>}
            </div>
            <div className="grid grid-cols-2 gap-x-3 gap-y-0.5">
              <Stat label="VRAM" value={`${g.vramUsedGb.toFixed(1)}/${g.vramTotalGb}`} unit="GB" />
              <Stat label="Util" value={g.util.toFixed(0)} unit="%" />
              <Stat label="Temp" value={g.temp} unit="°C" warn={g.temp > 75} />
              <Stat label="Power" value={g.power !== null ? g.power : "—"} unit={g.power !== null ? "W" : undefined} />
            </div>
            <MiniChart data={g.utilHist} color="#00ff9f" height={16} />
          </div>
        ))}
      <div className="grid grid-cols-3 gap-2 text-[14px] text-t1">
        <span>CPU {hostLive ? `${cpu.pct}%` : "UNAVAILABLE"}</span>
        <span>RAM {hostLive ? `${cpu.ramUsedGb.toFixed(1)}/${cpu.ramTotalGb.toFixed(1)} GB` : "UNAVAILABLE"}</span>
        {/* Stage C §4: unavailable telemetry is hatched, never fabricated. */}
        <span className="hatch rounded-sm px-1 text-crit">Per-proc VRAM: UNAVAILABLE</span>
      </div>
      {!hostLive && (
        <div className="mt-1 rounded border border-dashed border-line bg-bg2 px-2 py-1 text-[12px] text-crit">
          Host telemetry unavailable — {hostSrc?.reason ?? hostSrc?.status ?? "not configured"}
        </div>
      )}
    </Panel>
  );
}

/* ---------- Telemetry source ledger ---------- */

export function SourcesPanel() {
  const telemetry = useStore((s) => s.telemetry);
  const entries = Object.entries(telemetry.sources);
  const ok = entries.filter(([, s]) => s.status === "ok").length;
  const fresh: "LIVE" | "STALE" | "UNAVAILABLE" | "PARTIAL" =
    entries.length === 0
      ? "UNAVAILABLE"
      : ok === entries.length
        ? "LIVE"
        : telemetry.pollFailed
          ? "STALE"
          : "PARTIAL";
  const ageS =
    telemetry.lastSuccessTs !== null
      ? Math.max(0, Math.round((Date.now() - telemetry.lastSuccessTs) / 1000))
      : null;
  return (
    <Panel
      title="Telemetry Sources"
      fresh={fresh}
      ts={telemetry.lastSuccessTs ?? undefined}
      className="hud-panel--cyan"
    >
      <div className="flex items-center justify-between text-[12px] text-t2">
        <span>rocky-ops /api/snapshot</span>
        <span>
          {ageS === null
            ? "no snapshot yet"
            : `${ageS}s ago · ${ok}/${entries.length} ok`}
        </span>
      </div>
      {entries.length === 0 && (
        <div className="hatch rounded border border-dashed border-line bg-bg2 px-2 py-1 text-[13px] text-t2">
          No snapshot yet — rocky-ops unreachable on 127.0.0.1:8420
        </div>
      )}
      {entries.map(([name, st]) => (
        <div key={name} className="rounded border border-line/70 bg-bg2/60 px-1.5 py-1">
          <div className="flex items-center justify-between gap-2">
            <span className="truncate text-[14px] text-t1">{name}</span>
            <span
              className={`num shrink-0 text-[12px] font-semibold ${
                st.status === "ok" ? "text-ok" : st.status === "partial" ? "text-warn" : "text-crit"
              }`}
            >
              {st.status}
            </span>
          </div>
          {st.reason && (
            <div className="truncate text-[12px] text-t2" title={st.reason}>
              {reasonText(st.reason)}
            </div>
          )}
        </div>
      ))}
      {telemetry.lastError && (
        <div className="truncate text-[12px] text-crit" title={telemetry.lastError}>
          poll error: {telemetry.lastError}
        </div>
      )}
    </Panel>
  );
}

/* ---------- Mission panel ---------- */

/** One live kanban row. Blocked rows are visually distinct (crit border +
 *  badge); `block_kind` is shown only when the backend actually supplies it —
 *  a null value is reported honestly as "not provided", never invented. */
function KanbanTaskRow({ t }: { t: KanbanTask }) {
  const blocked = t.status === "blocked";
  const running = t.status === "running";
  return (
    <li
      className={`rounded-md border p-1.5 text-[14px] ${
        blocked
          ? "border-crit/50 bg-crit/5"
          : running
            ? "border-cyan/40 bg-cyan/5"
            : "border-line/70 bg-bg2/60"
      }`}
      data-kanban-task={t.id}
      data-kanban-status={t.status}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="truncate font-semibold text-t1" title={t.title}>{t.title}</span>
        <span
          className={`num shrink-0 rounded px-1.5 text-[12px] font-semibold ${
            blocked ? "bg-crit/15 text-crit" : running ? "bg-cyan/15 text-cyan" : "bg-ok/10 text-ok"
          }`}
        >
          {t.status}
        </span>
      </div>
      <div className="mt-0.5 flex flex-wrap gap-x-2 text-[12px] text-t2">
        <span className="num">{t.id}</span>
        {t.assignee ? <span>assignee {t.assignee}</span> : null}
        {blocked && (
          <span className={t.block_kind ? "text-crit" : "text-t2"} title={t.block_kind ? undefined : "backend supplied no block_kind for this task"}>
            block_kind: {t.block_kind ?? "not provided"}
          </span>
        )}
        {t.step ? <span>step {t.step}</span> : null}
      </div>
    </li>
  );
}

function KanbanCount({ label, value }: { label: string; value: number | null | undefined }) {
  return (
    <div className="rounded-md border border-line/70 bg-bg2/60 px-1 py-0.5 text-center">
      <div className="num text-[16px] font-semibold text-t1">{value ?? "—"}</div>
      <div className="text-[11px] text-t2">{label}</div>
    </div>
  );
}

export function MissionPanel() {
  const m = useStore((s) => s.mission);
  const kanban = useStore((s) => s.kanban);
  const [showAll, setShowAll] = useState(false);

  const { sourceState, tasks, rollup, lastSuccessTs, lastError } = kanban;
  const blocked = tasks.filter((t) => t.status === "blocked");
  const running = tasks.filter((t) => t.status === "running");
  const done = tasks.filter((t) => t.status === "done");
  // Prioritized order: blocked first, then running, then done (backend order).
  const priorityTasks = [...blocked, ...running];
  const visibleDone = showAll ? done : done.slice(0, 5);
  const ageS = lastSuccessTs !== null ? Math.round((Date.now() - lastSuccessTs) / 1000) : null;
  const progress = Math.round((m.verified / m.total) * 100);

  return (
    <Panel title="Mission Control" fresh={sourceState} ts={lastSuccessTs ?? undefined} className="hud-panel--cyan">
      {/* ---- Live Hermes kanban (rocky-ops /api/snapshot) ---- */}
      <div className="flex items-center justify-between gap-2">
        <span className="text-[12px] font-semibold tracking-wide text-t2">HERMES KANBAN</span>
        <span className="text-[12px] text-t2">
          {lastSuccessTs !== null
            ? `last update ${ageS! < 60 ? `${ageS}s` : `${Math.floor(ageS! / 60)}m`} ago`
            : "no snapshot retrieved yet"}
        </span>
      </div>
      {lastError && (
        <div className="truncate text-[12px] text-crit" title={lastError}>
          last error: {lastError}
        </div>
      )}
      <div className="grid grid-cols-4 gap-1">
        <KanbanCount label="TOTAL" value={rollup?.total ?? null} />
        <KanbanCount label="DONE" value={rollup?.done ?? null} />
        <KanbanCount label="BLOCKED" value={rollup?.blocked ?? null} />
        <KanbanCount label="RUNNING" value={rollup?.running ?? null} />
      </div>
      {sourceState === "UNAVAILABLE" && tasks.length === 0 ? (
        <div className="rounded border border-dashed border-line bg-bg2 p-1.5 text-center text-[13px] text-t2">
          No Hermes kanban snapshot yet — rocky-ops bridge unreachable.
        </div>
      ) : (
        <>
          <ol className="flex flex-col gap-1" data-kanban-list>
            {priorityTasks.map((t) => (
              <KanbanTaskRow key={t.id} t={t} />
            ))}
            {visibleDone.map((t) => (
              <KanbanTaskRow key={t.id} t={t} />
            ))}
          </ol>
          {done.length > 5 && (
            <button
              type="button"
              onClick={() => setShowAll((v) => !v)}
              className="btn-ghost rounded px-2 py-0.5 text-[12px] text-t2"
            >
              {showAll ? "show fewer tasks" : `show all ${tasks.length} tasks`}
            </button>
          )}
        </>
      )}

      {/* ---- Mock prototype mission — explicitly badged, never live ---- */}
      <div className="mt-1 border-t border-line/60 pt-1">
        <div className="mb-1 flex items-center gap-2">
          <span className="badge-mock rounded px-1.5 text-[11px]">MOCK · PROTOTYPE</span>
          <span className="text-[11px] text-t2">demo mission — not live data</span>
        </div>
        <div className="text-[15px] font-semibold text-t0">{m.title}</div>
        <div className="text-[14px] text-t1">{m.objective}</div>
        <div className="flex items-center gap-2">
          <div className="h-1.5 flex-1 overflow-hidden rounded bg-bg3">
            <div className="bar-fill h-full bg-ok text-ok transition-all" style={{ width: `${progress}%` }} />
          </div>
          <span className="num text-[14px] text-ok">{progress}%</span>
        </div>
        <div className="grid grid-cols-2 gap-1 text-[14px]">
          <span className="text-t2">Stage</span><span className="text-t1">{m.stage}</span>
          <span className="text-t2">Action</span><span className="text-t1">{m.action}</span>
          <span className="text-t2">Blocked</span><span className={m.blocked ? "text-crit" : "text-ok"}>{m.blocked ?? "none"}</span>
        </div>
        {/* Stage C §4: the next action reads as the mission's primary
            instrument — a recessed well with a cyan (active/data) value. */}
        <div className="well rounded-sm px-2 py-1 text-[14px]">
          <span className="t-label mr-1.5">Next</span>
          <span className="text-cyan">{m.next}</span>
        </div>
        <ol className="flex flex-col gap-1">
          {m.steps.map((s, i) => (
            <li key={i} className="flex items-start gap-2 text-[14px]">
              <span className={
                /* Stage C §8 motion budget: no ambient loop here — the active
                   step is marked by the ◉ glyph + cyan color only. */
                s.status === "complete" ? "text-ok" : s.status === "active" ? "text-cyan" : "text-t2"
              }>
                {s.status === "complete" ? "●" : s.status === "active" ? "◉" : "○"}
              </span>
              <span className={s.status === "waiting" ? "text-t2" : "text-t1"}>
                {s.label} — {s.detail}
              </span>
            </li>
          ))}
        </ol>
      </div>
    </Panel>
  );
}

/* ---------- Agent activity (Phase 3 real Hermes lifecycle) ---------- */

function agentToolLabel(t: AgentTool | null): string {
  if (!t) return "—";
  return `${t.tool} · ${t.status === "UNSET" ? "running" : t.status} · ${
    t.duration_ms !== null ? `${Math.round(t.duration_ms)}ms` : "—ms"
  }`;
}

export function AgentPanel() {
  const agent = useStore((s) => s.agent);
  const telemetry = useStore((s) => s.telemetry);
  const src = telemetry.sources["hermes.agent"];
  const status = src?.status ?? "unavailable";
  const fresh: Freshness =
    status === "ok"
      ? telemetry.pollFailed
        ? "STALE"
        : "LIVE"
      : status === "partial"
        ? "PARTIAL"
        : "UNAVAILABLE";
  const pending = agent?.approvals.pending ?? 0;
  const lifecycle = agent?.lifecycle ?? "UNAVAILABLE";
  const task = agent?.task;
  const fmtDur = (ms: number | null) => (ms !== null ? `${Math.round(ms)}ms` : "—ms");
  const rc = (t: { returncode: number | null } | null) =>
    (t?.returncode === null || t?.returncode === undefined ? "—" : String(t.returncode));

  let banner: string;
  let bannerClass: string;
  if (status === "unavailable") {
    banner = `UNAVAILABLE — ${reasonText(src?.reason)}`;
    bannerClass = "hatch text-crit";
  } else if (!agent) {
    banner = "NO PROJECTION — hermes.agent.state missing";
    bannerClass = "hatch text-warn";
  } else if (pending > 0) {
    banner = `AWAITING APPROVAL — ${pending} pending · ${lifecycle}`;
    bannerClass = "bg-warn/10 text-warn";
  } else if (lifecycle === "FAILED") {
    banner = `FAILED — ${agent.basis}`;
    bannerClass = "bg-crit/10 text-crit";
  } else if (lifecycle === "VERIFYING") {
    banner = `VERIFYING — ${agent.basis}`;
    bannerClass = "bg-warn/10 text-warn";
  } else if (lifecycle === "EXECUTING") {
    banner = `EXECUTING — ${agent.basis}`;
    bannerClass = "bg-cyan/10 text-cyan";
  } else if (lifecycle === "COMPLETED") {
    banner = `COMPLETED — ${agent.basis}`;
    bannerClass = "bg-ok/10 text-ok";
  } else {
    banner = `${lifecycle}${agent.state ? ` · ${agent.state}` : ""} — ${agent.basis}`;
    bannerClass = "text-t2";
  }
  if (status === "partial") banner = `PARTIAL — ${banner}`;

  return (
    <div data-agent-state={agent?.state ?? "UNAVAILABLE"} data-agent-lifecycle={lifecycle} data-agent-pending={pending}>
      <Panel
        title="Agent Activity"
        fresh={fresh}
        ts={agent?.updated_at ? Date.parse(agent.updated_at) : undefined}
        className="hud-panel--cyan"
      >
        <div className={`mb-1 rounded px-1.5 py-1 text-[12px] ${bannerClass}`}>
          {banner}
        </div>

        <div className="grid grid-cols-2 gap-x-2 gap-y-0.5 text-[14px]">
          <span className="text-t2">Task</span>
          <span className="truncate text-t1" title={task?.title ?? undefined}>
            {task?.title ?? "— no active task"}
          </span>
          <span className="text-t2">Session</span>
          <span className="truncate num text-t2" title={task?.session_id ?? undefined}>
            {task?.session_id ?? "—"}
          </span>
          <span className="text-t2">Model</span>
          <span className="truncate text-t2">{task?.model ?? "—"}</span>
          <span className="text-t2">Turn</span>
          <span className="num text-t2">{task?.turn ?? "—"}</span>
        </div>

        <div className="grid grid-cols-2 gap-x-2 gap-y-0.5 text-[14px]">
          <span className="text-t2">Plan step</span>
          <span
            className="truncate text-t2"
            title={agent?.plan_step.reason ?? undefined}
          >
            — (not exposed)
          </span>
          <span className="text-t2">Tool executing</span>
          <span className="truncate text-t1">{agent ? agentToolLabel(agent.tool_executing) : "—"}</span>
          <span className="text-t2">Last tool</span>
          <span className="truncate text-t1">
            {agent?.tool_result
              ? `${agentToolLabel(agent.tool_result)} · rc ${rc(agent.tool_result)}`
              : "—"}
          </span>
          <span className="text-t2">Verification</span>
          <span className={agent?.verification.latest ? "text-ok" : "text-warn"}>
            {agent?.verification.latest
              ? `PASS · ${agentToolLabel(agent.verification.latest)}`
              : "— not observed (tool result ≠ completion)"}
          </span>
        </div>

        <div className="rounded border border-line/70 bg-bg2/50 p-1.5">
          <div className="flex items-center justify-between gap-2">
            <span className="text-t2">Approvals</span>
            <span className={`num shrink-0 ${pending > 0 ? "text-warn" : "text-ok"}`}>
              {pending} pending · {agent?.approvals.count ?? 0} decisions
            </span>
          </div>
          <div
            className="mt-0.5 truncate text-t1"
            title={agent?.approvals.latest?.choice ?? undefined}
          >
            {agent?.approvals.latest
              ? `${agent.approvals.latest.choice ?? "—"} · ${agent.approvals.latest.decided_by ?? "—"} · ${fmtDur(agent.approvals.latest.duration_ms)} · ${
                  agent.approvals.latest.granted === true
                    ? "granted"
                    : agent.approvals.latest.granted === false
                      ? "not granted"
                      : "pending"
                }`
              : (agent?.approvals.reason ?? "—")}
          </div>
          {agent && agent.approvals.recent.length > 0 && (
            <details className="mt-1 text-[14px] text-t2">
              <summary className="cursor-pointer">Recent approvals</summary>
              <ul className="mt-1 flex flex-col gap-0.5">
                {agent.approvals.recent.slice(0, 5).map((a, i) => (
                  <li
                    key={`${a.tool_call_id ?? a.start ?? i}`}
                    className="truncate"
                    title={a.pattern_key ?? undefined}
                  >
                    {a.pattern_key ?? "approval"} · {a.choice ?? "—"} ·{" "}
                    {a.granted === true ? "granted" : a.granted === false ? "denied" : "pending"} ·{" "}
                    {fmtDur(a.duration_ms)}
                  </li>
                ))}
              </ul>
            </details>
          )}
        </div>

        <div className="grid grid-cols-2 gap-x-2 gap-y-0.5 text-[14px]">
          <span className="text-t2">Errors</span>
          <span className={agent && agent.errors.count > 0 ? "text-crit" : "text-ok"}>
            {agent ? `${agent.errors.count} · latest ${agent.errors.latest?.name ?? "—"} · rc ${rc(agent.errors.latest)}` : "—"}
          </span>
          <span className="text-t2">Retries</span>
          <span className="truncate text-t2" title={agent?.errors.retry_reason ?? undefined}>
            {agent?.errors.retry_count ?? "—"} · not exposed
          </span>
        </div>
      </Panel>
    </div>
  );
}

/* ---------- Voice panel ---------- */

export function VoicePanel() {
  const v = useStore((s) => s.voice);
  const ampHist = useStore((s) => s.ampHist);
  const telemetry = useStore((s) => s.telemetry);
  const src = telemetry.sources["voice"];
  const live = src?.status === "ok";
  const partial = src?.status === "partial";
  const fresh = live ? "LIVE" : partial ? "PARTIAL" : "UNAVAILABLE";
  return (
    <Panel title="Voice Ops" fresh={fresh} ts={v.ts} className="hud-panel--magenta">
      {src && (
        <div
          className={`mb-1 rounded px-1.5 py-1 text-[12px] ${live ? "bg-ok/10 text-ok" : "hatch text-crit"}`}
          title={live ? undefined : src.reason ?? undefined}
        >
          {live ? "XTTS/RVC reachable — request telemetry pending" : "UNAVAILABLE — "}
          {live ? "" : reasonText(src.reason)}
          {partial ? " · one voice service degraded" : ""}
        </div>
      )}
      <div className="grid grid-cols-3 gap-x-2 gap-y-0.5">
        <Stat label="TTFA" value={live && v.ttfa ? v.ttfa.toFixed(2) : "—"} unit="s" />
        <Stat label="Synth" value={live && v.synthMs ? (v.synthMs / 1000).toFixed(1) : "—"} unit="s" />
        <Stat label="RTF" value={live && v.rtf ? v.rtf.toFixed(3) : "—"} />
        <Stat label="Audio" value={live && v.audioS ? v.audioS.toFixed(0) : "—"} unit="s" />
        <Stat label="Queue" value={live ? v.chunkQueue : "—"} />
        <Stat label="GPU" value={live && v.gpuAllocPct ? v.gpuAllocPct.toFixed(0) : "—"} unit="%" />
      </div>
      <div className="text-[14px] text-t1">
        {v.ttsEngine} · playback: <span className={v.playback === "playing" ? "text-ok" : "text-t2"}>{v.playback}</span>
        <span className="hatch rounded-sm px-1 text-crit"> · mic: UNAVAILABLE</span>
      </div>
      <div className="flex h-4 items-end gap-px">
        {ampHist.map((a, i) => (
          <div key={i} className="flex-1 rounded-sm bg-cyan/70 shadow-[0_0_5px_rgba(0,229,255,0.35)]" style={{ height: `${Math.max(2, a * 100)}%` }} />
        ))}
      </div>
    </Panel>
  );
}

/* ---------- Vision panel ---------- */

export function VisionPanel() {
  const v = useStore((s) => s.vision);
  const staleMin = v.lastCaptureTs ? Math.round((Date.now() - v.lastCaptureTs) / 60000) : null;
  return (
    <Panel title="Vision Ops" fresh={v.stale ? "STALE" : "MOCK"} ts={v.ts}>
      {/* Stage C §4: no capture source connected — hatched absence, not a
          fabricated frame. Mock telemetry below stays badged MOCK in header. */}
      <div className="hatch flex h-8 items-center justify-center rounded border border-dashed border-line bg-bg2 text-[13px] tracking-widest text-t2">
        NO SOURCE CONNECTED
      </div>
      <div className="grid grid-cols-2 gap-x-3 gap-y-0.5 text-[14px]">
        <span className="truncate text-t2">Service <span className="text-t1">{v.service}</span></span>
        <span className="truncate text-t2">Capture <span className="text-t1">{v.captureMs} ms</span></span>
        <span className="truncate text-t2">Inference <span className="text-t1">{(v.inferMs! / 1000).toFixed(1)} s</span></span>
        <span className="truncate text-t2">Watching <span className={v.watching ? "text-ok" : "text-t2"}>{v.watching ? "yes" : "no"}</span></span>
      </div>
      {v.stale && staleMin !== null && (
        <div className="rounded border border-warn/40 bg-warn/10 px-2 py-0.5 text-[14px] text-warn">
          ⚠ Observation stale — {staleMin} min old
        </div>
      )}
      {v.observation && <div className="text-[14px] text-t1">“{v.observation}”</div>}
    </Panel>
  );
}

/* ---------- Activity stream ---------- */

export function ActivityStream() {
  const events = useStore((s) => s.events);
  return (
    <Panel title="Activity · Tool Ops" fresh="MOCK" className="min-h-0 flex-1">
      <div className="flex min-h-0 flex-1 flex-col gap-1 overflow-y-auto">
        {events.length === 0 && <div className="text-[14px] text-t2">NO DATA — waiting for first tool event</div>}
        {events.map((e) => (
          <div key={e.id} className="rounded border border-line bg-bg2 px-2 py-1.5 text-[14px] transition-colors hover:border-cyan/30">
            <div className="flex items-center justify-between">
              <span className="flex min-w-0 items-center gap-1.5">
                {/* Stage C §4: verification state dot — emerald pass, crimson
                    fail, amber pending. Static (motion budget §8). */}
                <span
                  className={`glow-dot inline-block h-1.5 w-1.5 shrink-0 rounded-full ${
                    e.verification === "pass" ? "bg-emerald" : e.verification === "fail" ? "bg-crit" : "bg-warn"
                  }`}
                  style={e.verification === "pass" ? { background: "#00ff9f" } : e.verification === "fail" ? { background: "#ff2957" } : { background: "#ffb300" }}
                />
                <span className="num truncate font-semibold text-cyan">{e.tool}</span>
              </span>
              <span className="num shrink-0 text-t2">
                {new Date(e.ts).toLocaleTimeString()} · {e.durationMs} ms
              </span>
            </div>
            <div className="text-t1">{e.operation}</div>
            <div className="flex items-center justify-between text-[14px]">
              <span className="text-t2">{e.result}</span>
              <span className={e.verification === "pass" ? "text-ok" : e.verification === "fail" ? "text-crit" : "text-warn"}>
                {e.verification}
              </span>
            </div>
          </div>
        ))}
      </div>
    </Panel>
  );
}

/* ---------- Approvals ---------- */

export function ApprovalsPanel() {
  const approvals = useStore((s) => s.approvals);
  const decide = useStore((s) => s.decide);
  const pending = approvals.filter((a) => a.status === "pending");
  return (
    /* Approvals = high-risk surface: crimson critical variant (HUD design
       system hierarchy — primary emerald, secondary magenta, critical
       crimson). Pending decisions must read as the hottest thing on the
       left rail. */
    <Panel title={`Approvals (${pending.length} pending)`} fresh="MOCK" className="hud-panel--crit" id="approvals">
      {/* Stage C §4: pending decisions get a recessed count well in caution
          amber — the panel frame stays crimson, the count reads as caution. */}
      {pending.length > 0 && (
        <div className="well flex items-baseline justify-center gap-2 rounded-sm px-2 py-1">
          <span className="num text-[20px] font-semibold text-warn">{pending.length}</span>
          <span className="t-label">Awaiting decision</span>
        </div>
      )}
      {pending.length === 0 && <div className="text-[14px] text-t2">No pending approvals</div>}
      {pending.map((a) => (
        <div key={a.id} className={`rounded-r-sm border border-l-4 p-2 ${a.risk === "high" ? "border-crit/40 border-l-crit bg-crit/[0.07] crit-shimmer" : "border-line border-l-cyan/60 bg-bg2"}`}>
          <div className="flex items-center justify-between">
            <span className="num text-[14px] font-semibold text-t0">{a.action}</span>
            <span className={`text-[14px] ${a.risk === "high" ? "text-crit" : "text-t2"}`}>{a.risk} risk</span>
          </div>
          <div className="text-[14px] text-t1">{a.params}</div>
          <div className="text-[14px] text-t2">{a.detail}</div>
          <div className="mt-1.5 flex gap-2">
            <button onClick={() => decide(a.id, "approved")}
              className="btn-ghost rounded px-2 py-0.5 text-[14px]">
              Approve
            </button>
            <button onClick={() => decide(a.id, "rejected")}
              className="btn-danger rounded px-2 py-0.5 text-[14px]">
              Reject
            </button>
          </div>
        </div>
      ))}
    </Panel>
  );
}