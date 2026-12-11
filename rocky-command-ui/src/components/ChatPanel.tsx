import { useEffect, useRef, useState } from "react";

export interface ChatMsg {
  role: "user" | "assistant";
  content: string;
  ts: number;
}

const SYSTEM_PROMPT =
  "You are Rocky, the resident AI of this command deck, running 100% locally on the user's private hardware. " +
  "Answer concisely and directly. Plain text only — no markdown, no headers, no bullet symbols.";

export function ChatPanel({
  className = "",
  speaking,
  onSpeak,
}: {
  className?: string;
  speaking: boolean;
  onSpeak: (text: string) => Promise<void>;
}) {
  const [msgs, setMsgs] = useState<ChatMsg[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [autoVoice, setAutoVoice] = useState(true);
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
        <h2 className="panel-title">Chat · Local Link</h2>
        <div className="flex items-center gap-2">
          {speaking && (
            <span
              className="num pulse-soft text-[11px] font-bold"
              style={{ color: "var(--color-magenta)", textShadow: "0 0 10px rgba(255,45,149,0.7)" }}
            >
              ● VOICE LIVE
            </span>
          )}
          <button
            onClick={() => setAutoVoice((v) => !v)}
            title="Auto-speak every reply through Rocky XTTS"
            className="num rounded border px-2 py-0.5 text-[11px] font-semibold transition-colors"
            style={{
              color: autoVoice ? "var(--color-cyan)" : "var(--color-t2)",
              borderColor: autoVoice ? "rgba(0,229,255,0.5)" : "var(--color-line)",
              background: autoVoice ? "rgba(0,229,255,0.08)" : "transparent",
            }}
          >
            AUTO-VOICE {autoVoice ? "ON" : "OFF"}
          </button>
        </div>
      </header>

      <div ref={listRef} className="min-h-0 flex-1 space-y-3 overflow-y-auto pr-1">
        {msgs.length === 0 && (
          <p className="text-[12px] leading-relaxed text-t2">
            NO CHANNEL OPEN. Type below — replies stream live from the local model
            (qwen4 · Strata :8080) and can be voiced through Rocky XTTS (:59720).
            Enter sends · ♪ SPEAK replays a reply.
          </p>
        )}
        {msgs.map((m, i) => (
          <div key={i}>
            <div className="mb-0.5 flex items-center gap-2">
              <span
                className="num text-[11px] font-bold tracking-[0.2em]"
                style={{
                  color: m.role === "user" ? "var(--color-cyan)" : "var(--color-magenta)",
                  textShadow: `0 0 8px ${m.role === "user" ? "rgba(0,229,255,0.5)" : "rgba(255,45,149,0.5)"}`,
                }}
              >
                {m.role === "user" ? "▸ YOU" : "▸ ROCKY"}
              </span>
              {m.role === "assistant" && m.content.trim() && (
                <button
                  onClick={() => onSpeak(m.content).catch(() => setErr("TTS link down — start the Rocky voice server"))}
                  className="num text-[11px] text-t2 transition-colors hover:text-magenta"
                  title="Speak this reply"
                >
                  ♪ SPEAK
                </button>
              )}
            </div>
            <div className="whitespace-pre-wrap text-[13px] leading-relaxed text-t0">
              {m.content || (
                <span className="num pulse-soft text-[12px] tracking-[0.25em] text-cyan">▒▒▒ RECEIVING ▒▒▒</span>
              )}
            </div>
          </div>
        ))}
      </div>

      {err && (
        <div className="num rounded border border-crit/50 bg-crit/10 px-2 py-1 text-[11px] font-semibold text-crit">
          ⚠ {err}
        </div>
      )}

      <form
        onSubmit={(e) => {
          e.preventDefault();
          void send();
        }}
        className="flex items-center gap-2 rounded border border-line bg-bg2 px-2 py-1.5 focus-within:border-cyan/60"
      >
        <span className="num text-[13px] font-bold text-cyan">▮</span>
        <input
          ref={inputRef}
          value={input}
          onChange={(e) => setInput(e.target.value)}
          disabled={busy}
          placeholder={busy ? "RECEIVING…" : "TRANSMIT TO ROCKY…"}
          className="min-w-0 flex-1 bg-transparent text-[13px] text-t0 outline-none placeholder:text-t2"
        />
        <button
          type="submit"
          disabled={busy || !input.trim()}
          className="num rounded border border-cyan/50 bg-cyan/10 px-3 py-1 text-[11px] font-bold tracking-[0.15em] text-cyan shadow-[0_0_10px_rgba(0,229,255,0.25)] transition-opacity disabled:opacity-40"
        >
          {busy ? "···" : "SEND"}
        </button>
      </form>
    </section>
  );
}