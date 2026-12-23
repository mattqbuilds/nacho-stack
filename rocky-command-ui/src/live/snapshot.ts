/**
 * Phase D §3: live snapshot poller for the rocky-ops bridge.
 *
 * Fetches GET /ops/api/snapshot (vite proxy → http://127.0.0.1:8420/api/snapshot)
 * every 5 seconds — the same cadence as the backend KanbanAdapter. Strictly a
 * single loop: a module-level `running` guard makes duplicate start() calls
 * no-ops (StrictMode double-mount safe), and an `inFlight` guard prevents
 * overlapping requests. A failed poll NEVER erases the last successful
 * snapshot — it only degrades the source state (LIVE → STALE → UNAVAILABLE)
 * and records the error, per the honest-source rule (Phase D §6).
 */
import { useStore } from "../store";
import type { KanbanTask } from "../types";

const POLL_MS = 5_000;
const TIMEOUT_MS = 4_000;
/** A last-success older than this (e.g. after tab sleep/throttling) reads STALE. */
const STALE_AFTER_MS = 15_000;

let timer: number | null = null;
let controller: AbortController | null = null;
let inFlight = false;
let running = false;
let stopping = false;

type ParseResult =
  | { ok: true; tasks: KanbanTask[]; rollup: Record<string, number>; serverTs: string }
  | { ok: false; error: string };

function isTask(x: unknown): x is KanbanTask {
  if (typeof x !== "object" || x === null) return false;
  const t = x as Record<string, unknown>;
  return (
    typeof t.id === "string" &&
    typeof t.title === "string" &&
    typeof t.status === "string"
  );
}

/** Validate the actual backend shape (sources["hermes.kanban"].view) before
 *  anything reaches the store — malformed data is rejected, never patched up. */
export function parseSnapshot(json: unknown): ParseResult {
  if (typeof json !== "object" || json === null) {
    return { ok: false, error: "malformed response (not an object)" };
  }
  const root = json as { ts?: unknown; sources?: Record<string, unknown> };
  if (typeof root.ts !== "string") return { ok: false, error: "malformed response (missing ts)" };
  const src = root.sources?.["hermes.kanban"];
  if (typeof src !== "object" || src === null) {
    return { ok: false, error: "malformed response (missing hermes.kanban source)" };
  }
  const s = src as { status?: unknown; reason?: unknown; view?: unknown };
  if (s.status !== "ok") {
    // Backend-degraded source: an honest failure carrying the backend's own reason.
    const reason = typeof s.reason === "string" && s.reason ? s.reason : `source status: ${String(s.status)}`;
    return { ok: false, error: reason };
  }
  const view = s.view as { tasks?: unknown; rollup?: unknown } | undefined;
  if (
    typeof view !== "object" || view === null ||
    !Array.isArray(view.tasks) ||
    typeof view.rollup !== "object" || view.rollup === null
  ) {
    return { ok: false, error: "malformed response (bad kanban view)" };
  }
  const v = view as { tasks: unknown[]; rollup: Record<string, unknown> };
  const tasks: KanbanTask[] = [];
  for (const row of v.tasks) {
    if (!isTask(row)) return { ok: false, error: "malformed response (bad task row)" };
    tasks.push(row);
  }
  const safeRollup: Record<string, number> = {};
  for (const [k, val] of Object.entries(v.rollup)) {
    if (typeof val !== "number" || !Number.isFinite(val)) {
      return { ok: false, error: `malformed rollup (non-numeric value for "${k}")` };
    }
    safeRollup[k] = val;
  }
  return { ok: true, tasks, rollup: safeRollup, serverTs: root.ts };
}

async function pollOnce(): Promise<void> {
  if (inFlight) return; // never overlap requests
  const st = useStore.getState();

  // Time-based staleness even without an explicit failure (sleep/throttled tab).
  if (
    st.kanban && st.kanban.sourceState === "LIVE" && st.kanban.lastSuccessTs !== null &&
    Date.now() - st.kanban.lastSuccessTs > STALE_AFTER_MS
  ) {
    st.markKanbanFailure(`no poll success for >${Math.round(STALE_AFTER_MS / 1000)}s (freshness threshold)`);
  }

  inFlight = true;
  controller = new AbortController();
  const timeout = window.setTimeout(() => controller?.abort(), TIMEOUT_MS);
  try {
    const res = await fetch("/ops/api/snapshot", { signal: controller.signal, cache: "no-store" });
    if (!res.ok) {
      throw new Error(`HTTP ${res.status}`);
    }
    const parsed = parseSnapshot(await res.json());
    if (parsed.ok) {
      useStore.getState().applyKanbanSnapshot(parsed);
    } else {
      useStore.getState().markKanbanFailure(parsed.error);
    }
  } catch (err) {
    // Abort during shutdown is not a source failure.
    if (stopping) return;
    const msg =
      err instanceof Error
        ? err.name === "AbortError"
          ? `timeout > ${TIMEOUT_MS}ms`
          : err.message
        : String(err);
    useStore.getState().markKanbanFailure(msg);
  } finally {
    window.clearTimeout(timeout);
    inFlight = false;
    controller = null;
  }
}

/** Start the single polling loop. Idempotent — safe under StrictMode
 *  double-mount and never creates a second independent loop. */
export function startSnapshotPolling(): void {
  if (running) return;
  running = true;
  stopping = false;
  void pollOnce();
  timer = window.setInterval(() => void pollOnce(), POLL_MS);
}

/** Stop the loop, clear the timer, and abort any outstanding request. */
export function stopSnapshotPolling(): void {
  if (!running) return;
  running = false;
  stopping = true;
  if (timer !== null) {
    window.clearInterval(timer);
    timer = null;
  }
  controller?.abort();
  controller = null;
}