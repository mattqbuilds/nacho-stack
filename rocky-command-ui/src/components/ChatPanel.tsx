import { useEffect, useRef, useState } from "react";
import { useStore } from "../store";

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

export function ChatPanel({
  className = "",
  speaking,
  onSpeak,
  expanded = false,
  onToggleExpanded,
}: {
  className?: string;
  speaking: boolean;
  onSpeak: (text: string) => Promise<void>;
  /** Full-chat mode: App hides the face stage and gives this panel flex-1. */
  expanded?: boolean;
  onToggleExpanded?: () => void;
}) {
  const [msgs, setMsgs] = useState<ChatMsg[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [autoVoice, setAutoVoice] = useState(true);
  // D-2: the idle channel doubles as a dense standby readout (mission strip +
  // step checklist + pending approvals) so the empty state is an ops surface,
  // not a black rectangle.
  const mission = useStore((s) => s.mission);
  const approvals = useStore((s) => s.approvals);
  const listRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const el = listRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [msgs]);

  async function send() {
    const text = input.trim();
    if (!text || busy) return;
    setErr(null);
    setInput("");
    const history: ChatMsg[] = [...msgs, { role: "user", content: text, ts: Date.now() }];
    setMsgs(history);
    setBusy(true);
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

      setMsgs((m) => [...m, { role: "assistant", content: "", ts: Date.now() }]);

      const reader = res.body.getReader();
      const dec = new TextDecoder();
      let buf = "";
      let full = "";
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
            const delta = JSON.parse(payload)?.choices?.[0]?.delta?.content;
            if (typeof delta === "string" && delta) {
              full += delta;
              const snap = full;
              setMsgs((m) => {
                const copy = [...m];
                copy[copy.length - 1] = { ...copy[copy.length - 1], content: snap };
                return copy;
              });
            }
          } catch {
            /* ignore partial frames */
          }
        }
      }

      if (!full.trim()) throw new Error("empty reply from model");
      if (autoVoice) {
        try {
          await onSpeak(full);
        } catch {
          setErr("TTS link down — start the Rocky voice server (rocky_say.py --server start)");
        }
      }
    } catch (e) {
      setErr(e instanceof Error ? e.message : "chat failed");
    } finally {
      setBusy(false);
      inputRef.current?.focus();
    }
  }

  return (
    <section className={`hud-panel flex min-h-0 flex-col gap-2 p-3 ${className}`}>
      <header className="flex items-center justify-between gap-2">
        <h2 className="panel-title truncate">Chat · Local Link</h2>
        <div className="flex items-center gap-2">
          {speaking && (
            <span
              className="t-status pulse-soft"
              style={{ color: "var(--color-magenta)", textShadow: "0 0 10px rgba(255,45,149,0.7)" }}
            >
              ● VOICE LIVE
            </span>
          )}
          <button
            onClick={() => setAutoVoice((v) => !v)}
            title="Auto-speak every reply through Rocky XTTS"
            aria-pressed={autoVoice}
            className="t-status rounded border px-2 py-0.5 transition-colors"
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
              className="t-status rounded border border-line px-2 py-0.5 text-t2 transition-colors hover:border-emerald/50 hover:text-emerald"
            >
              {expanded ? "⤡ COMPACT" : "⤢ FULL CHAT"}
            </button>
          )}
        </div>
      </header>

      <div ref={listRef} className="min-h-0 flex-1 space-y-2 overflow-y-auto pr-1">
        {msgs.length === 0 && (
          /* D-2: dense standby panel — mission strip, step checklist and
             pending-approval cards replace the old centered paragraph so the
             idle channel reads as an ops surface, not a black void. */
          <div className="flex h-full min-h-0 flex-col gap-2 overflow-hidden py-0.5">
            <div className="flex shrink-0 items-center justify-between gap-2 rounded border border-line/60 bg-bg1/50 px-2.5 py-1.5">
              <span className="t-label truncate">MISSION · {mission.title}</span>
              <span className="t-status shrink-0" style={{ color: "var(--color-cyan)" }}>
                {mission.verified}/{mission.total} VERIFIED · {mission.stage}
              </span>
            </div>
            <div className="min-h-0 flex-1 space-y-1 overflow-y-auto pr-1">
              {mission.steps.map((st) => (
                <div key={st.label} className="t-label flex items-baseline gap-2">
                  <span
                    className={`h-1.5 w-1.5 shrink-0 self-center rounded-full ${st.status === "active" ? "pulse-soft" : ""}`}
                    style={{
                      background:
                        st.status === "complete"
                          ? "var(--color-emerald)"
                          : st.status === "active"
                            ? "var(--color-cyan)"
                            : "var(--color-mute)",
                      boxShadow:
                        st.status === "active" ? "0 0 6px var(--color-cyan)" : undefined,
                    }}
                  />
                  <span className={st.status === "waiting" ? "text-t2" : ""}>{st.label}</span>
                  <span className="num ml-auto max-w-[55%] shrink-0 truncate text-t2">
                    {st.detail}
                  </span>
                </div>
              ))}
            </div>
            {approvals.some((a) => a.status === "pending") && (
              <div className="shrink-0 space-y-1">
                <span className="t-label text-warn">PENDING APPROVALS</span>
                {approvals
                  .filter((a) => a.status === "pending")
                  .slice(0, 2)
                  .map((a) => (
                    <div
                      key={a.id}
                      className="flex items-baseline gap-2 rounded border border-warn/40 bg-warn/[0.06] px-2 py-1"
                    >
                      <span
                        className="t-status shrink-0"
                        style={{
                          color: a.risk === "high" ? "var(--color-crit)" : "var(--color-warn)",
                        }}
                      >
                        {a.risk === "high" ? "⚠ HIGH" : "△ LOW"}
                      </span>
                      <span className="t-label truncate">
                        {a.action} · {a.params}
                      </span>
                    </div>
                  ))}
              </div>
            )}
            <p className="t-label shrink-0 text-t2">
              NO CHANNEL OPEN — transmit below; replies stream from the local model and can be voiced through Rocky XTTS. Enter sends · ♪ SPEAK replays a reply.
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
            className={`rounded-r-sm border-l-2 py-1 pl-2.5 ${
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
                  textShadow: `0 0 8px ${isUser ? "rgba(0,229,255,0.5)" : "rgba(255,45,149,0.5)"}`,
                }}
              >
                {isUser ? "▸ YOU" : "▸ ROCKY"}
              </span>
              <span className="t-meta">{fmtClock(m.ts)}</span>
              {!isUser && m.content.trim() && (
                <button
                  onClick={() => onSpeak(m.content).catch(() => setErr("TTS link down — start the Rocky voice server"))}
                  className="t-status text-t2 transition-colors hover:text-magenta"
                  title="Speak this reply"
                >
                  ♪ SPEAK
                </button>
              )}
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
        <div className="t-status rounded border border-crit/50 bg-crit/10 px-2 py-1 text-crit">
          ⚠ {err}
        </div>
      )}

      <form
        onSubmit={(e) => {
          e.preventDefault();
          void send();
        }}
        className="flex items-center gap-2 rounded border border-line bg-bg2 px-2 py-1 focus-within:border-cyan/60"
      >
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
          className="t-status rounded border border-cyan/50 bg-cyan/10 px-3 py-1 text-cyan shadow-[0_0_10px_rgba(0,229,255,0.25)] transition-opacity disabled:opacity-40"
        >
          {busy ? "···" : "SEND"}
        </button>
      </form>
    </section>
  );
}