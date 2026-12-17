// Mechanical HUD SFX — sharp transient clicks, never soft tones (AC spec).
// Lazily creates one shared AudioContext; all sounds are synthesized so the
// bundle stays asset-free. Calls are gesture-driven (send submit, tab press),
// so autoplay policies are satisfied by the originating click.

let ctx: AudioContext | null = null;

function ac(): AudioContext | null {
  try {
    if (!ctx) ctx = new AudioContext();
    if (ctx.state === "suspended") void ctx.resume();
    return ctx;
  } catch {
    return null;
  }
}

/** Short filtered-noise burst — the mechanical texture of a key switch. */
function noiseImpulse(c: AudioContext, t: number, dur: number, freq: number, gain: number) {
  const len = Math.max(1, Math.floor(c.sampleRate * dur));
  const buf = c.createBuffer(1, len, c.sampleRate);
  const d = buf.getChannelData(0);
  for (let i = 0; i < len; i++) d[i] = (Math.random() * 2 - 1) * (1 - i / len);
  const src = c.createBufferSource();
  src.buffer = buf;
  const bp = c.createBiquadFilter();
  bp.type = "bandpass";
  bp.frequency.value = freq;
  bp.Q.value = 1.1;
  const g = c.createGain();
  g.gain.value = gain;
  src.connect(bp);
  bp.connect(g);
  g.connect(c.destination);
  src.start(t);
}

/**
 * Transmit click: a single sharp square-wave burst with a subtle pitch-down
 * (2.4k → 900 Hz over 45 ms) layered over a band-passed noise impulse.
 * Reads as a physical key switch, not a UI "ding".
 */
export function clickSend(): void {
  const c = ac();
  if (!c) return;
  const t = c.currentTime;
  const osc = c.createOscillator();
  osc.type = "square";
  osc.frequency.setValueAtTime(2400, t);
  osc.frequency.exponentialRampToValueAtTime(900, t + 0.045);
  const g = c.createGain();
  g.gain.setValueAtTime(0.0001, t);
  g.gain.exponentialRampToValueAtTime(0.16, t + 0.004);
  g.gain.exponentialRampToValueAtTime(0.0001, t + 0.06);
  osc.connect(g);
  g.connect(c.destination);
  osc.start(t);
  osc.stop(t + 0.07);
  noiseImpulse(c, t, 0.03, 3200, 0.2);
}

/** Lighter tick for tab / replay presses — quieter, shorter, higher. */
export function clickTick(): void {
  const c = ac();
  if (!c) return;
  const t = c.currentTime;
  const osc = c.createOscillator();
  osc.type = "square";
  osc.frequency.setValueAtTime(3400, t);
  osc.frequency.exponentialRampToValueAtTime(1800, t + 0.025);
  const g = c.createGain();
  g.gain.setValueAtTime(0.0001, t);
  g.gain.exponentialRampToValueAtTime(0.07, t + 0.003);
  g.gain.exponentialRampToValueAtTime(0.0001, t + 0.035);
  osc.connect(g);
  g.connect(c.destination);
  osc.start(t);
  osc.stop(t + 0.04);
  noiseImpulse(c, t, 0.015, 4200, 0.1);
}