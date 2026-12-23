import { useStore, selectAgentState } from "../store";
import { STATE_COLOR } from "./SphereStage";

/* D-1: status ribbon — the always-visible bridge between the face stage and
   the chat dock. Carries the agent state, SPEAKING indicator, system
   readiness and the pending-approval count that the densification plan moved
   out of the footer so critical state never hides at the very bottom.
   Portrait only (App gates it); landscape keeps the bottom-bar readouts. */
export function StatusRibbon() {
  // IA-D2: derived state — real signals (TTS, chat, live approvals) win over
  // the badged demo cycle, matching the face badge exactly.
  const agentState = useStore(selectAgentState);
  const speaking = useStore((s) => s.ttsSpeaking);
  const services = useStore((s) => s.services);
  const agent = useStore((s) => s.agent);
  const kanban = useStore((s) => s.kanban);

  // Live approvals, not the badged prototype list. A tool call is not a
  // completed task; the agent projection carries its own lifecycle.
  const pending = agent?.approvals.pending ?? 0;
  const okCount = services.filter((s) => s.status === "ok").length;
  const allOk = okCount === services.length;
  const liveDone = kanban.sourceState === "LIVE" ? kanban.rollup?.done : null;
  const liveTotal = kanban.sourceState === "LIVE" ? kanban.rollup?.total : null;
  const progress = liveTotal && liveTotal > 0 ? Math.round(((liveDone ?? 0) / liveTotal) * 100) : null;

  return (
    <div
      className="hidden h-8 shrink-0 items-center gap-3 overflow-hidden rounded border border-line/50 bg-bg1/60 px-3 portrait:flex"
      role="status"
      aria-label="System status ribbon"
    >
      <span className="flex shrink-0 items-center gap-1.5">
        <span
          className="h-1.5 w-1.5 rounded-full"
          style={{
            background: STATE_COLOR[agentState],
            boxShadow: `0 0 6px ${STATE_COLOR[agentState]}`,
          }}
        />
        <span className="t-status" style={{ color: STATE_COLOR[agentState] }}>
          {agentState}
        </span>
      </span>

      {speaking && (
        <span
          className="t-status pulse-soft shrink-0"
          style={{
            color: "var(--color-magenta)",
            textShadow: "0 0 10px rgba(255,45,149,0.7)",
          }}
        >
          ● SPEAKING
        </span>
      )}

      <span className="h-4 w-px shrink-0 bg-line/70" />

      <span className="t-label shrink-0">
        SYS{" "}
        <span style={{ color: allOk ? "var(--color-ok)" : "var(--color-warn)" }}>
          {allOk ? "READY" : "DEGRADED"}
        </span>
      </span>

      {pending > 0 && (
        <span
          className="t-status shrink-0 rounded border px-1.5 py-px"
          style={{
            color: "var(--color-warn)",
            borderColor: "rgba(255,179,0,0.5)",
          }}
        >
          {pending} PENDING APPROVAL{pending > 1 ? "S" : ""}
        </span>
      )}

      <span className="t-label ml-auto hidden min-w-0 shrink truncate portrait:inline">
        {okCount}/{services.length} LINKS ·{" "}
        {progress !== null ? `${progress}% live kanban` : "kanban —"}
      </span>
    </div>
  );
}