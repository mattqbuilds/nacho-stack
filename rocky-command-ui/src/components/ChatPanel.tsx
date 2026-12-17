import { useEffect, useRef, useState } from "react";
import { useStore } from "../store";
import { clickSend, clickTick } from "../sfx";

export interface ChatMsg {
  role: "user" | "assistant";
  content: string;
  ts: number;
}

const SYSTEM_PROMPT =
  "You are Rocky, the resident AI of this command deck, running 100% locally on the user's private hardware. " +
  "Answer concisely and directly. Plain text only — no markdown, no headers, no bullet symbols.";

/** HH:MM:SS local clock for comms-terminal message timestamps. */
function fmtClock(ts: number): string {
  const d = new Date(ts);
  const p = (n: number) => String(n).padStart(2, "0");
  return `${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
}

/** Deterministic pseudo-waveform: same reply always draws the same segmented
 *  bar pattern (FNV-1a seed → LCG). Hard bars, never a smooth curve (AC spec). */
function waveBars(seed: string, n = 14): number[] {
  let h = 2166136261;
  for (let i = 0; i < seed.length; i++) {
    h ^= seed.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  const bars: number[] = [];
  let x = h >>> 0;
  for (let i = 0; i < n; i++) {
    x = (Math.imul(x, 1664525) + 1013904223) >>> 0;
    bars.push(0.25 + (((x >>> 16) % 1000) / 1000) * 0.75);
  }
  return bars;
}

/** Consume an SSE chat-completion stream, reporting each content snapshot via
 *  onDelta. Returns the accumulated text plus finish_reason/usage of the last
 *  chunk — used for empty-reply triage (queue contention / reasoning budget). */
async function readChatStream(
  res: Response,
  onDelta: (snap: string) => void
): Promise<{
  full: string;
  lastFinish: string | null;
  lastUsage: { completion_tokens_details?: { reasoning_tokens?: number } } | null;
}> {
  const reader = res.body!.getReader();
  const dec = new TextDecoder();
  let buf = "";
  let full = "";
  let lastFinish: string | null = null;
  let lastUsage: { completion_tokens_details?: { reasoning_tokens?: number } } | null = null;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    const lines = buf.split("\n");
    buf = lines.pop() ?? "";
    for (const raw of lines) {
      const line = raw.trim();
      if (!line.startsWith("data:")) continue;
      const payload = line.slice(5).trim();
      if (payload === "[DONE]") continue;
      try {
        const j = JSON.parse(payload);
        const choice = j?.choices?.[0];
        if (choice?.finish_reason) lastFinish = choice.finish_reason;
        if (j.usage) lastUsage = j.usage;
        const delta = choice?.delta?.content;
        if (typeof delta === "string" && delta) {
          full += delta;
          onDelta(full);
        }
      } catch {
        /* ignore partial frames */
      }
    }
  }
  return { full, lastFinish, lastUsage };
}

export function ChatPanel({
  className = "",
  speaking,
  onSpeak,
  onStopSpeak,
  expanded = false,
  onToggleExpanded,
  minimized = false,
  onToggleMin,
  onActiveChange,
}: {
  className?: string;
  speaking: boolean;
  onSpeak: (text: string) => Promise<void>;
  /** Hard-stops current voice playback (token bump + audio kill in App). */
  onStopSpeak?: () => void;
  /** Full-chat mode: App hides the face stage and gives this panel flex-1. */
  expanded?: boolean;
  onToggleExpanded?: () => void;
  /** Minimized mode: App shrinks the dock to the header status strip and
      hands the freed vertical space back to the face stage. The body stays
      mounted — history, streaming, and TTS are unaffected. */
  minimized?: boolean;
  onToggleMin?: () => void;
  /** Phase 3a: reports whether the channel carries traffic so App can keep
      the idle dock compact and hand the freed portrait space to the face. */
  onActiveChange?: (active: boolean) => void;
}) {
  const collapsed = !!minimized && !expanded;
  const [msgs, setMsgs] = useState<ChatMsg[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [autoVoice, setAutoVoice] = useState(true);
  const [sentFlash, setSentFlash] = useState(false); // transmit glow flash (AC tactility)
  const [replayIdx, setReplayIdx] = useState<number | null>(null); // message being voiced
  const listRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  // Phase 3a: mission/approvals live in the rails, status ribbon and ops
  // drawer — chat is purely the comms channel now.
  useEffect(() => {
    onActiveChange?.(msgs.length > 0 || busy);
  }, [msgs.length, busy, onActiveChange]);

  useEffect(() => {
    const el = listRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [msgs]);

  async function send() {
    const text = input.trim();
    if (!text || busy) return;
    // AC tactility: mechanical key-switch click + bright-edge flash on transmit.
    clickSend();
    setSentFlash(true);
    window.setTimeout(() => setSentFlash(false), 140);
    setErr(null);
    setInput("");
    const history: ChatMsg[] = [...msgs, { role: "user", content: text, ts: Date.now() }];
    setMsgs(history);
    setBusy(true);
    // IA-D2: real signal — the face derives "thinking" while the stream is open.
    useStore.getState().setChatActivity(true, null);
    try {
      // Discover the served model id; fall back to the known Strata model.
      let model = "qwen4-35b-a3b-ud-iq4_xs";
      try {
        const mres = await fetch("/llm/v1/models");
        if (mres.ok) {
          const mj = await mres.json();
          const id = mj?.data?.[0]?.id;
          if (typeof id === "string" && id) model = id;
        }
      } catch {
        /* strata unreachable — the chat call below surfaces the error */
      }

      // Transient guard (2026-12-17): the local engine can end a stream with
      // zero content under queue contention or reasoning-budget exhaustion
      // (finish_reason=length while reasoning_tokens eat the budget). Retry
      // once with a fresh stream before declaring failure, and surface the
      // engine's finish_reason/usage when it truly returns nothing.
      let full = "";
      let lastFinish: string | null = null;
      let lastUsage: { completion_tokens_details?: { reasoning_tokens?: number } } | null = null;
      for (let attempt = 1; ; attempt++) {
        full = "";
        lastFinish = null;
        lastUsage = null;
        const res = await fetch("/llm/v1/chat/completions", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            model,
            stream: true,
            messages: [
              { role: "system", content: SYSTEM_PROMPT },
              ...history.slice(-13).map(({ role, content }) => ({ role, content })),
            ],
          }),
        });
        if (!res.ok || !res.body) throw new Error(`LLM link down (HTTP ${res.status})`);

        if (attempt === 1) {
          setMsgs((m) => [...m, { role: "assistant", content: "", ts: Date.now() }]);
        }
        const out = await readChatStream(res, (snap) => {
          setMsgs((m) => {
            const copy = [...m];
            copy[copy.length - 1] = { ...copy[copy.length - 1], content: snap };
            return copy;
          });
        });
        full = out.full;
        lastFinish = out.lastFinish;
        lastUsage = out.lastUsage;
        if (full.trim() || attempt >= 2) break;
      }

      if (!full.trim()) {
        const rt = lastUsage?.completion_tokens_details?.reasoning_tokens;
        const why = [
          lastFinish ? `finish_reason=${lastFinish}` : null,
          rt ? `reasoning_tokens=${rt}` : null,
        ]
          .filter(Boolean)
          .join(", ");
        throw new Error(
          `empty reply from model${why ? ` (${why})` : ""} — engine returned no content; one retry also came back empty`
        );
      }
      if (autoVoice) {
        // Fire-and-forget: TTS playback must NOT hold the composer busy —
        // the user can type (and interrupt with a new transmit) while Rocky
        // is still talking. A fresh speak() supersedes the old one anyway.
        void onSpeak(full).catch(() =>
          setErr("TTS link down — start the Rocky voice server (rocky_say.py --server start)")
        );
      }
      useStore.getState().setChatActivity(false, null);
    } catch (e) {
      const msg = e instanceof Error ? e.message : "chat failed";
      setErr(msg);
      // IA-D2: real signal — a failed chat link puts the face into "error".
      useStore.getState().setChatActivity(false, msg);
    } finally {
      setBusy(false);
      inputRef.current?.focus();
    }
  }

  return (
    <section className={`hud-panel hud-panel--comms flex min-h-0 flex-col gap-2 p-3 ${className}`}>
      {/* Stage C §5: the comms dock carries the voice-role magenta edge light
          (hud-panel--comms) — the only panel with a hue accent on its top
          seam. Voice is magenta, never cyan. */}
      <header className="flex items-center justify-between gap-2">
        <h2 className="panel-title truncate">Chat · Local Link</h2>
        <div className="flex items-center gap-2">
          {speaking && (
            <button
              onClick={() => {
                clickTick();
                setReplayIdx(null);
                onStopSpeak?.();
              }}
              title="Stop voice playback"
              data-testid="chat-stop"
              className="ac-stop t-status"
            >
              ■ STOP VOICE
            </button>
          )}
          {busy && (
            /* Minimize-safe work indicator: the list's RECEIVING badge is
               hidden while the dock is collapsed, so the header carries it. */
            <span
              className="t-status pulse-soft"
              style={{ color: "var(--color-cyan)", textShadow: "0 0 10px rgba(0,229,255,0.6)" }}
            >
              ▒▒▒ RX
            </span>
          )}
          {onToggleMin && !expanded && (
            <button
              onClick={onToggleMin}
              title={minimized ? "Restore chat panel" : "Minimize chat panel"}
              aria-expanded={!minimized}
              aria-controls="chat-collapse-body"
              data-testid="chat-min-toggle"
              className="t-status border border-line px-2 py-0.5 text-t2 transition-colors hover:border-emerald/50 hover:text-emerald"
            >
              {minimized ? "▴ RESTORE" : "▾ MIN"}
            </button>
          )}
          <button
            onClick={() => setAutoVoice((v) => !v)}
            title="Auto-speak every reply through Rocky XTTS"
            aria-pressed={autoVoice}
            className="t-status border px-2 py-0.5 transition-colors"
            style={{
              color: autoVoice ? "var(--color-cyan)" : "var(--color-t2)",
              borderColor: autoVoice ? "rgba(0,229,255,0.5)" : "var(--color-line)",
              background: autoVoice ? "rgba(0,229,255,0.08)" : "transparent",
            }}
          >
            AUTO-VOICE {autoVoice ? "ON" : "OFF"}
          </button>
          {onToggleExpanded && (
            <button
              onClick={onToggleExpanded}
              title={expanded ? "Collapse to compact dock" : "Expand to full chat"}
              aria-pressed={expanded}
              data-testid="chat-expand-toggle"
              className="t-status border border-line px-2 py-0.5 text-t2 transition-colors hover:border-emerald/50 hover:text-emerald"
            >
              {expanded ? "⤡ COMPACT" : "⤢ FULL CHAT"}
            </button>
          )}
        </div>
      </header>

      {/* Collapse wrapper: grid-rows 1fr↔0fr animates the dock down to the
          header status strip while the body stays mounted — history, the
          streaming reader, and TTS playback keep running. `inert` keeps the
          hidden body out of the tab order and off pointer events. */}
      <div
        id="chat-collapse-body"
        className={`chat-collapse flex-1 ${collapsed ? "chat-collapse--min" : ""}`}
        inert={collapsed}
      >
      <div className="flex min-h-0 flex-col gap-2">
      <div ref={listRef} className="min-h-0 flex-1 space-y-2 overflow-y-auto pr-1">
        {msgs.length === 0 && (
          /* Phase 3a: minimal, intentional idle state — one quiet line and a
             whisper of the channel state. No mission/approval content here;
             those live in the rails, ribbon and ops drawer. */
          <div className="flex h-full min-h-0 flex-col items-center justify-center gap-2 px-4 text-center" data-testid="chat-empty">
            <span className="num text-[13px] tracking-[0.35em] text-t2">◈ CHANNEL IDLE ◈</span>
            <p className="t-label max-w-[46ch] text-t2/80">
              Transmit below — replies stream from the local model and can be voiced through Rocky.
            </p>
          </div>
        )}
        {msgs.map((m, i) => {
          const isUser = m.role === "user";
          const isLast = i === msgs.length - 1;
          const streaming = busy && isLast && !isUser;
          return (
          <div
            key={i}
            className={`ac-msg border-l-2 py-1 pl-2.5 ${
              isUser
                ? "border-cyan/70 bg-cyan/[0.045]"
                : "border-magenta/70 bg-magenta/[0.045]"
            }`}
          >
            <div className="mb-0.5 flex items-center gap-2">
              <span
                className="t-status"
                style={{
                  color: isUser ? "var(--color-cyan)" : "var(--color-magenta)",
                  /* CR-1 pass 2: speaker identity via color alone — per-message
                     text glow on every bubble is decoration, not state. */
                }}
              >
                {isUser ? "▸ YOU" : "▸ ROCKY"}
              </span>
              <span className="t-meta">{fmtClock(m.ts)}</span>
              {!isUser && m.content.trim() && (
                /* AC spec: voice replay docked to the message it belongs to —
                   angular bracket tab with hard segmented bars, never a circle
                   or a smooth curve. Bars animate while this message is voiced. */
                <button
                  onClick={() => {
                    clickTick();
                    // Toggle semantics: clicking the playing message's tab stops it.
                    if (replayIdx === i && speaking) {
                      setReplayIdx(null);
                      onStopSpeak?.();
                      return;
                    }
                    setReplayIdx(i);
                    onSpeak(m.content)
                      .catch(() => setErr("TTS link down — start the Rocky voice server"))
                      .finally(() => setReplayIdx(null));
                  }}
                  className="ac-replay"
                  title={replayIdx === i && speaking ? "Stop voice playback" : "Replay this reply through Rocky"}
                  aria-label={replayIdx === i && speaking ? "Stop voice" : `Replay voice for message ${fmtClock(m.ts)}`}
                  data-testid="chat-replay"
                >
                  <span className="ac-wave" aria-hidden="true">
                    {waveBars(m.content).map((h, bi) => (
                      <span
                        key={bi}
                        className={`ac-wave-bar${replayIdx === i ? " ac-wave-bar--on" : ""}`}
                        style={{ height: `${Math.round(h * 100)}%`, animationDelay: `${bi * 45}ms` }}
                      />
                    ))}
                  </span>
                  REPLAY
                </button>
              )}
              {/* Live voice state: the STOP control lives in the header while
                  speaking; keep a dot readout here too for the docked context. */}
            </div>
            <div className="t-msg whitespace-pre-wrap">
              {m.content || (
                <span className="num pulse-soft text-[13px] tracking-[0.25em] text-cyan">▒▒▒ RECEIVING ▒▒▒</span>
              )}
              {streaming && m.content.trim() && <span className="stream-cursor" aria-hidden="true">▌</span>}
            </div>
          </div>
          );
        })}
      </div>

      {err && (
        <div className="t-status border border-crit/50 bg-crit/10 px-2 py-1 text-crit">
          ⚠ {err}
        </div>
      )}

      <form
        onSubmit={(e) => {
          e.preventDefault();
          void send();
        }}
        className={`ac-composer flex items-center gap-2 border border-line bg-bg2 px-2 py-1 focus-within:border-cyan/60${
          sentFlash ? " ac-composer--fire" : ""
        }`}
      >
        {/* AC spec: corner brackets frame the active element instead of a full
            rounded box; asymmetric chevron readout on the left edge. */}
        <span className="ac-bracket ac-bracket--tl" aria-hidden="true" />
        <span className="ac-bracket ac-bracket--br" aria-hidden="true" />
        <span className="num text-[14px] font-bold text-cyan">▮</span>
        <input
          ref={inputRef}
          value={input}
          onChange={(e) => setInput(e.target.value)}
          disabled={busy}
          placeholder={busy ? "RECEIVING…" : "TRANSMIT TO ROCKY…"}
          className="min-w-0 flex-1 bg-transparent font-mono text-[14px] text-t0 outline-none placeholder:text-t2"
        />
        <button
          type="submit"
          disabled={busy || !input.trim()}
          data-testid="chat-send"
          className={`ac-send t-status${sentFlash ? " ac-send--fire" : ""}`}
        >
          {busy ? "···" : "SEND"}
        </button>
      </form>
      </div>
      </div>
    </section>
  );
}