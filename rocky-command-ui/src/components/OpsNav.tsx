import { useEffect, useRef, useState } from "react";
import { useStore } from "../store";
import { MissionPanel, ApprovalsPanel, ActivityStream, HardwarePanel, VoicePanel, VisionPanel } from "./Panels";

/* ---- Portrait-mode operational navigation (Phase 1) -----------------------
   On portrait desktop monitors the landscape three-column arrangement is
   replaced by a vertical workspace: compact header, height-capped face
   stage, bounded chat, this nav strip, compact footer. The rails are not
   deleted — they are hidden via CSS (`portrait:hidden`) and their panels
   remain mounted, so all state (uPlot charts, store data, collapse prefs)
   survives. This strip opens the same panel components in a drawer; the
   drawer reads from the shared zustand store, so state is identical.

   Badges surface the numbers an operator must not have to hunt for:
   pending approvals (crit when any is high risk) and unacked alerts. */

type TabId = "mission" | "approvals" | "activity" | "hardware" | "voice" | "vision";

const TABS: { id: TabId; label: string }[] = [
  { id: "mission", label: "Mission" },
  { id: "approvals", label: "Approvals" },
  { id: "activity", label: "Activity" },
  { id: "hardware", label: "Hardware" },
  { id: "voice", label: "Voice" },
  { id: "vision", label: "Vision" },
];

function PanelFor({ id }: { id: TabId }) {
  switch (id) {
    case "mission": return <MissionPanel />;
    case "approvals": return <ApprovalsPanel />;
    case "activity": return <ActivityStream />;
    case "hardware": return <HardwarePanel />;
    case "voice": return <VoicePanel />;
    case "vision": return <VisionPanel />;
  }
}

export function OpsNav() {
  const [open, setOpen] = useState<TabId | null>(null);
  const approvals = useStore((s) => s.approvals);
  const alerts = useStore((s) => s.alerts);
  const closeRef = useRef<HTMLButtonElement>(null);
  const lastFocused = useRef<Element | null>(null);
  /* The drawer is a fixed bottom-anchored overlay; the tab strip below it is
     z-50 (above the drawer's z-40) so tabs stay clickable while open. Without
     an offset the strip paints ON TOP of the drawer's lower content (GPU rows
     etc. got covered). Measure the strip and pad the overlay so the drawer
     lands exactly above it. */
  const navRef = useRef<HTMLElement>(null);
  const [navH, setNavH] = useState(0);
  useEffect(() => {
    const el = navRef.current;
    if (!el) return;
    /* Lift the drawer above ALL bottom chrome: the tab strip AND the footer
       that sits below it. The offset is the distance from the viewport bottom
       to the strip's top edge (footer + strip). 0 when the strip is hidden
       (landscape) so the drawer isn't pushed off-screen. */
    const measure = () => {
      const r = el.getBoundingClientRect();
      setNavH(r.height === 0 ? 0 : Math.max(0, window.innerHeight - r.top));
    };
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    window.addEventListener("resize", measure);
    return () => {
      ro.disconnect();
      window.removeEventListener("resize", measure);
    };
  }, []);

  const pending = approvals.filter((a) => a.status === "pending");
  const highRisk = pending.filter((a) => a.risk === "high").length;
  const unacked = alerts.filter((a) => !a.ack).length;

  // NN-6: mirror drawer state into the store so the face stage can pan the
  // camera up out from under the drawer (framing proportions preserved).
  useEffect(() => {
    useStore.getState().setOpsPanelOpen(open !== null);
    return () => useStore.getState().setOpsPanelOpen(false);
  }, [open]);

  // Focus management + Escape-to-close for the drawer dialog.
  useEffect(() => {
    if (open) {
      lastFocused.current = document.activeElement;
      closeRef.current?.focus();
      const onKey = (e: KeyboardEvent) => {
        if (e.key === "Escape") setOpen(null);
      };
      window.addEventListener("keydown", onKey);
      return () => window.removeEventListener("keydown", onKey);
    }
    if (lastFocused.current instanceof HTMLElement) lastFocused.current.focus();
  }, [open]);

  const badge = (id: TabId) => {
    if (id === "approvals" && pending.length > 0) {
      return (
        <span
          data-testid="opsnav-badge-approvals"
          className={`ml-1 rounded px-1 text-[11px] font-bold ${
            highRisk > 0 ? "bg-crit/25 text-crit" : "bg-warn/20 text-warn"
          }`}
        >
          {pending.length}
          {highRisk > 0 ? " ⚠" : ""}
        </span>
      );
    }
    if (id === "activity" && unacked > 0) {
      return (
        <span data-testid="opsnav-badge-alerts" className="ml-1 rounded bg-warn/20 px-1 text-[11px] font-bold text-warn">
          {unacked}
        </span>
      );
    }
    return null;
  };

  return (
    <>
      {/* Tab strip — portrait only (App.tsx hides it in landscape) */}
      <nav
        ref={navRef}
        aria-label="Operational panels"
        data-testid="opsnav"
        className="glass-bar relative z-50 hidden shrink-0 items-center gap-1 overflow-x-auto border-t border-line/40 px-2 py-1.5 portrait:flex"
      >
        <span className="t-label mr-1 hidden shrink-0 sm:inline">Ops</span>
        {TABS.map((t) => (
          <button
            key={t.id}
            data-testid={`opsnav-tab-${t.id}`}
            aria-haspopup="dialog"
            aria-expanded={open === t.id}
            onClick={() => setOpen((prev) => (prev === t.id ? null : t.id))}
            /* D-1: heavier chrome — bigger tap target, cyan under-glow on the
               selected tab so the strip reads as the deck's primary nav. */
            className={`t-status shrink-0 rounded border px-3 py-2 transition-colors ${
              open === t.id
                ? "border-cyan/70 bg-cyan/15 text-cyan shadow-[0_4px_14px_-4px_rgba(0,229,255,0.55)]"
                : "border-line/50 text-t2 hover:border-cyan/50 hover:text-t1"
            }`}
          >
            {t.label.toUpperCase()}
            {badge(t.id)}
          </button>
        ))}
      </nav>

      {/* Drawer — overlay so the face stage + chat stay mounted underneath
          (no canvas remount, no state loss when returning to workspace) */}
      {open && (
        <div className="fixed inset-0 z-40 flex items-end justify-center portrait:flex" role="presentation" style={{ paddingBottom: navH }}>
          <div
            className="opsnav-scrim absolute inset-0"
            onClick={() => setOpen(null)}
            aria-hidden="true"
          />
          <div
            role="dialog"
            aria-modal="true"
            aria-label={`${open} panel`}
            data-testid="opsnav-drawer"
            /* NN-5/NN-7: holographic slab — hard-edged industrial chrome with a
               cyan emission border; capped at 45vh so the tab strip, badges and
               most of the face stage stay visible above it. */
            className="holo-slab relative flex max-h-[45vh] w-full flex-col overflow-hidden"
          >
            <div className="flex items-center justify-between border-b border-line/40 px-4 py-2">
              <span className="panel-title">{open} Ops</span>
              <button
                ref={closeRef}
                data-testid="opsnav-close"
                onClick={() => setOpen(null)}
                aria-label="Close panel drawer"
                className="btn-ghost rounded px-3 py-1 text-[14px]"
              >
                ✕ CLOSE
              </button>
            </div>
            <div className="min-h-0 flex-1 space-y-3 overflow-y-auto p-3">
              <PanelFor id={open} />
            </div>
          </div>
        </div>
      )}
    </>
  );
}