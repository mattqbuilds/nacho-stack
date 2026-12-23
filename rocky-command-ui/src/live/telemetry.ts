/**
 * Phase 2: live rocky-ops telemetry poller.
 *
 * One loop fetches /ops/api/snapshot and applies both the honest kanban view
 * (via snapshot.ts) and the real telemetry mapping in the store. A failed poll
 * keeps last good values and marks the feed stale; it never fabricates a
 * reading. StrictMode-safe and idempotent, same guard style as snapshot.ts.
 */
import { useStore } from "../store";
import { parseSnapshot } from "./snapshot";

const POLL_MS = 5_000;
const TIMEOUT_MS = 4_000;
const STALE_AFTER_MS = 15_000;

let timer: number | null = null;
let controller: AbortController | null = null;
let inFlight = false;
let running = false;
let stopping = false;

async function pollOnce(): Promise<void> {
  if (inFlight) return;
  const st = useStore.getState();
  if (
    st.telemetry.pollFailed &&
    st.telemetry.lastSuccessTs !== null &&
    Date.now() - st.telemetry.lastSuccessTs > STALE_AFTER_MS
  ) {
    useStore
      .getState()
      .markTelemetryFailure(
        `no poll success for >${Math.round(STALE_AFTER_MS / 1000)}s (freshness threshold)`,
      );
  }

  inFlight = true;
  controller = new AbortController();
  const timeout = window.setTimeout(() => controller?.abort(), TIMEOUT_MS);
  try {
    const res = await fetch("/ops/api/snapshot", {
      signal: controller.signal,
      cache: "no-store",
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const json = await res.json();

    const kanban = parseSnapshot(json);
    if (kanban.ok) {
      useStore.getState().applyKanbanSnapshot(kanban);
    } else {
      useStore.getState().markKanbanFailure(kanban.error);
    }
    useStore.getState().applyTelemetrySnapshot(json);
  } catch (err) {
    if (stopping) return;
    const msg =
      err instanceof Error
        ? err.name === "AbortError"
          ? `timeout > ${TIMEOUT_MS}ms`
          : err.message
        : String(err);
    useStore.getState().markTelemetryFailure(msg);
  } finally {
    window.clearTimeout(timeout);
    inFlight = false;
    controller = null;
  }
}

export function startTelemetryPolling(): void {
  if (running) return;
  running = true;
  stopping = false;
  void pollOnce();
  timer = window.setInterval(() => void pollOnce(), POLL_MS);
}

export function stopTelemetryPolling(): void {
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