import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { EffectComposer, ToneMapping } from "@react-three/postprocessing";
import { ToneMappingMode } from "postprocessing";
import { HoloEffects } from "./holo/HoloEffects";
import { useEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";
import { useStore, selectAgentState } from "../store";
import {
  FACE_COUNT,
  FACE_POS,
  FACE_SIZE,
  FACE_BRIGHT,
  FACE_COLOR,
  FACE_JAW,
  FACE_DELAY,
} from "../faceData";
import type { AgentState } from "../types";

export const STATE_COLOR: Record<AgentState, string> = {
  idle: "#00e5ff",
  listening: "#4dc8ff",
  thinking: "#b44dff",
  speaking: "#00ff9f",
  tool: "#ff9e00",
  waiting: "#ffd23f",
  warning: "#ff6b1a",
  error: "#ff2957",
};

/* Deterministic PRNG — reproducible cloud, no random per-frame activity. */
function mulberry32(seed: number) {
  let a = seed >>> 0;
  return () => {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function gauss(rnd: () => number) {
  const u = Math.max(rnd(), 1e-9);
  const v = rnd();
  return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
}

const N_RIM = 17700;
const N_INTERIOR = 8900;
const N_PATCH = 3400;
const COUNT = N_RIM + N_INTERIOR + N_PATCH;

if (FACE_COUNT !== COUNT) {
  console.error(
    `faceData.ts has ${FACE_COUNT} points but the cloud has ${COUNT} — ` +
      "re-run scripts/gen_face_data.py",
  );
}

/* Face target cloud (generated from scripts/rocky-head.png): position, size,
   brightness, sampled color, jaw weight, and per-particle morph delay. */
const FACE_ATTRS = {
  pos: new Float32Array(FACE_POS),
  size: new Float32Array(FACE_SIZE),
  bright: new Float32Array(FACE_BRIGHT),
  color: new Float32Array(FACE_COLOR),
  jaw: new Float32Array(FACE_JAW),
  delay: new Float32Array(FACE_DELAY),
};

interface Cloud {
  positions: Float32Array;
  sizes: Float32Array;
  brights: Float32Array;
}

/* Reference-image distribution: dense luminous rim shell, sparse interior
   clusters, and a few bright concentrated patches on the shell. */
function buildCloud(): Cloud {
  const rnd = mulberry32(0x5eed);
  const positions = new Float32Array(COUNT * 3);
  const sizes = new Float32Array(COUNT);
  const brights = new Float32Array(COUNT);

  const dir = () => {
    const z = rnd() * 2 - 1;
    const a = rnd() * Math.PI * 2;
    const s = Math.sqrt(1 - z * z);
    return [s * Math.cos(a), z, s * Math.sin(a)] as const;
  };

  let i = 0;
  // Dense rim shell (r ≈ 1.0, tight gaussian jitter)
  for (let n = 0; n < N_RIM; n++, i++) {
    const [dx, dy, dz] = dir();
    const r = 1.0 + gauss(rnd) * 0.035;
    positions[i * 3] = dx * r;
    positions[i * 3 + 1] = dy * r;
    positions[i * 3 + 2] = dz * r;
    sizes[i] = 0.9 + rnd() * 0.7;
    brights[i] = 0.75 + rnd() * 0.25;
  }

  // Sparse interior clusters — 7 gaussian blobs inside the shell
  const clusters = Array.from({ length: 7 }, () => {
    const [dx, dy, dz] = dir();
    const rad = 0.5 + rnd() * 0.4;
    return { x: dx * rad, y: dy * rad, z: dz * rad, s: 0.1 + rnd() * 0.08 };
  });
  for (let n = 0; n < N_INTERIOR; n++, i++) {
    const c = clusters[n % clusters.length];
    positions[i * 3] = c.x + gauss(rnd) * c.s;
    positions[i * 3 + 1] = c.y + gauss(rnd) * c.s;
    positions[i * 3 + 2] = c.z + gauss(rnd) * c.s;
    sizes[i] = 0.6 + rnd() * 0.6;
    brights[i] = 0.3 + rnd() * 0.3;
  }

  // Bright concentrated patches — 3 dense clusters riding the shell
  const patches = Array.from({ length: 3 }, () => dir());
  for (let n = 0; n < N_PATCH; n++, i++) {
    const p = patches[n % patches.length];
    const jitter = 0.06;
    positions[i * 3] = p[0] + gauss(rnd) * jitter;
    positions[i * 3 + 1] = p[1] + gauss(rnd) * jitter;
    positions[i * 3 + 2] = p[2] + gauss(rnd) * jitter;
    sizes[i] = 1.8 + rnd() * 1.4;
    brights[i] = 1.3 + rnd() * 0.7; // over-bright → bloom picks these up
  }

  return { positions, sizes, brights };
}

const VERT = /* glsl */ `
  attribute float aSize;
  attribute float aBright;
  attribute vec3 aFacePos;
  attribute float aFaceSize;
  attribute float aFaceBright;
  attribute vec3 aFaceColor;
  attribute float aJaw;
  attribute float aDelay;
  uniform float uPixelRatio;
  uniform float uMorph;
  uniform float uAmp;
  uniform float uTime;
  uniform vec3 uColor;
  varying float vBright;
  varying vec3 vTint;
  void main() {
    // Staggered swarm morph: particles with small delay leave first.
    float start = aDelay * 0.55;
    float m = smoothstep(start, start + 0.45, uMorph);

    // Idle shimmer on the face, scaled by the voice envelope.
    float ph = aDelay * 47.0;
    vec3 shimmer = vec3(
      sin(uTime * 7.3 + ph),
      cos(uTime * 6.1 + ph * 1.7),
      sin(uTime * 5.7 + ph * 2.3)
    ) * (0.006 + uAmp * 0.022) * m;

    // Jaw: face particles below the mouth line drop with the voice envelope,
    // giving the mouth a visible open/close while Rocky talks.
    // Phase 4: gain 0.17 → 0.22 so the open is unambiguous at dashboard size;
    // aJaw weights ramp from the mouth line, so only jaw/chin particles move.
    float jaw = uAmp * aJaw * m;
    vec3 faceP = aFacePos + shimmer;
    faceP.y -= jaw * 0.22;
    faceP.z += jaw * 0.04;

    vec3 pos = mix(position, faceP, m);
    float bRaw = mix(aBright, aFaceBright, m);
    // ── Neon-noir palette ─────────────────────────────────────────────
    // The sampled faceData colors are desaturated blue-white: they encode
    // particle density / feature luminance, not usable hue. The old grade
    // multiplied them toward cyan, which additive blending collapsed into an
    // almost-uniform white/cyan face. Instead the tint is rebuilt from source
    // luminance + face-space position + a deterministic per-particle hash —
    // controlled zones and selective accents, not random noise. Zoning uses the
    // stable aFacePos attribute (not the shimmer/jaw-displaced faceP) so colors
    // never flicker with animation.
    float srcLum = dot(aFaceColor, vec3(0.299, 0.587, 0.114));
    // Stable per-particle hash in [0,1): mixes the morph delay with face
    // position so accents don't band along the morph sweep order.
    float hsh = fract(sin(aDelay * 91.37 + aFacePos.x * 37.19 + aFacePos.y * 53.71) * 43758.5453);
    // Second INDEPENDENT hash: emerald accents key off this so they're a separate
    // subset from the magenta rim particles (both used hsh, nesting green inside
    // magenta where it never read as its own color).
    float hsh2 = fract(sin(aDelay * 17.13 + aFacePos.x * 91.71 + aFacePos.y * 29.37) * 28001.8384);

    vec3 P_CYAN    = vec3(0.10, 0.86, 1.00); // electric cyan — primary identity
    vec3 P_BLUE    = vec3(0.13, 0.40, 1.00); // deep neon blue — shadow definition
    vec3 P_VIOLET  = vec3(0.52, 0.16, 1.00); // violet/purple — low-green so it
    // reads as true violet (~272 deg) after additive gain, not blue
    vec3 P_MAGENTA = vec3(1.00, 0.30, 0.66); // magenta/pink — selective rim accents
    vec3 P_GREEN   = vec3(0.15, 1.00, 0.18); // emerald — very low blue so the hue
    // stays ~125 deg green even after additive gain (0.38 blue pushed it to ~148,
    // right at the cyan boundary where the surrounding field swallowed it)
    vec3 P_WHITE   = vec3(0.62, 0.88, 1.00); // ice blue-white — tinted so stacked
    // particles can never clip to pure white; highlights read cool, not harsh

    vec3 pal = P_CYAN;
    // Shadows (eye sockets, under nose/chin, temple shading) -> deep blue.
    // Luminance-driven so it follows the face's real shading, keeping features
    // readable (dark sockets stay dark, just hue-shifted off neutral).
    float shadow = 1.0 - smoothstep(0.30, 0.60, srcLum);
    pal = mix(pal, P_BLUE, shadow * 0.80);
    // Lower face (mouth -> chin -> jaw) gets a violet under-glow. Zone widened
    // (ramp y=0.20 -> -1.10) and mix raised to 0.90 so the jaw carries real
    // violet MASS — the old narrow band collapsed back to cyan under additive
    // stacking, which is why the face read cyan despite a violet zone existing.
    float jawZone = 1.0 - smoothstep(-1.10, 0.20, aFacePos.y);
    pal = mix(pal, P_VIOLET, jawZone * 0.90);
    // Silhouette rim -> magenta energy on a ~30% subset, rim mask widened (0.45)
    // so more edge particles qualify. Coverage/contrast pushed until pink reads
    // as distinct accent particles instead of dissolving into the cyan field.
    float rim = smoothstep(0.25, 0.70, abs(aFacePos.x));
    float mag = step(0.62, hsh);
    pal = mix(pal, P_MAGENTA, rim * mag * 0.95);
    // Emerald "system" accents on a ~14% subset via the INDEPENDENT hsh2 hash
    // (previously keyed off hsh, nesting green inside the magenta set so it never
    // read). Base mix 0.60 so green survives away from the jaw too.
    float grn = step(0.80, hsh2);
    pal = mix(pal, P_GREEN, grn * (0.72 + 0.28 * jawZone));
    // White dialed way back (user: "pleasant on the eyes"): brightest-band-only
    // AND a ~12% subset AND a soft 0.40 mix into an ice-blue tint — a glint,
    // never a wash. Previous 20%/0.65/neutral-white still inflated the
    // cyan/white dominance under additive stacking.
    float hiBand = smoothstep(0.82, 0.97, srcLum);
    float hiPick = step(0.88, fract(hsh * 7.31));
    pal = mix(pal, P_WHITE, hiBand * hiPick * 0.40);
    // Saturation lift: neon-cyberpunk hues stay rich where particles stack.
    // Pushes each tint ~25% further from its own luminance, clamped to [0,1].
    float palLum = dot(pal, vec3(0.299, 0.587, 0.114));
    pal = clamp(mix(vec3(palLum), pal, 1.25), 0.0, 1.0);

    vTint = mix(uColor, pal, m);
    vec4 mv = modelViewMatrix * vec4(pos, 1.0);
    // CR-2a: volumetric depth cue — back-of-head particles fade toward the
    // stage floor so the cloud reads as a lit volume with atmosphere between
    // camera and far side, not a flat decal. mv.z is negative in front of the
    // camera; the face spans ~±1.4 in z against a 2.9–4.1 camera distance.
    float depthFade = smoothstep(-5.8, -2.6, mv.z);
    vBright = bRaw * mix(0.5, 1.0, depthFade);
    // CR-2b: size/brightness hierarchy — hot particles render slightly SMALLER
    // so dense cores stay crisp cyan points instead of merging into white bokeh
    // mush (the "sensor noise" read). Dim particles keep the soft blob weight.
    float bNorm = clamp((vBright - 0.7) / 0.8, 0.0, 1.0);
    gl_PointSize = mix(aSize, aFaceSize, m) * uPixelRatio * (13.5 / -mv.z) * mix(1.08, 0.84, bNorm);
    gl_Position = projectionMatrix * mv;
  }
`;

const FRAG = /* glsl */ `
  uniform float uLum;
  varying float vBright;
  varying vec3 vTint;
  void main() {
    vec2 uv = gl_PointCoord - 0.5;
    float d = length(uv);
    float alpha = smoothstep(0.5, 0.0, d);
    alpha *= alpha;
    // Emissive gain trimmed again (0.58+0.62b -> 0.46+0.48b): with additive
    // blending, dense face cores used to sum past 1.0 in all channels and clip
    // to white. This holds the neon hues saturated at the core — the "pleasant
    // cyberpunk" read — while NEUTRAL tone mapping rolls off the remainder.
    vec3 col = vTint * (0.46 + vBright * 0.48) * uLum;
    gl_FragColor = vec4(col, alpha * vBright * 0.9);
  }
`;

function RockySphere() {
  const points = useRef<THREE.Points>(null);
  const matRef = useRef<THREE.ShaderMaterial>(null);
  const cloud = useMemo(() => buildCloud(), []);
  const base = useMemo(() => cloud.positions.slice(), [cloud]);
  const color = useRef(new THREE.Color(STATE_COLOR.idle));
  const reduced = useMemo(
    () => window.matchMedia("(prefers-reduced-motion: reduce)").matches,
    [],
  );
  // ---- Phase D/E: visibility-aware scheduling + frame-time-driven quality profile ----
  // pausedRef suspends ALL per-frame work while the tab is hidden (no runaway
  // background rendering); resumedRef skips the first frame after restore, whose
  // delta spans the hidden gap. frameBuf/profRef drive the measured-quality state
  // machine in useFrame — degradation is responsive, recovery is sticky.
  const pausedRef = useRef(false);
  const resumedRef = useRef(false);
  const frameBuf = useRef<number[]>([]);
  const profRef = useRef({
    profile: "cinematic" as "cinematic" | "operations",
    lastSwitch: 0,
    recovery: 0,
  });
  const frameNo = useRef(0);
  useEffect(() => {
    const onVis = () => {
      const hidden = document.visibilityState === "hidden";
      pausedRef.current = hidden;
      if (!hidden) resumedRef.current = true;
    };
    document.addEventListener("visibilitychange", onVis);
    return () => document.removeEventListener("visibilitychange", onVis);
  }, []);
  // Debug hooks: ?face=1 snaps to the face (screenshot/testing),
  // ?amp=0.9 forces the voice envelope (jaw verification),
  // ?morph=0.5 pins the transition for frame-accurate captures,
  // ?idle=0 freezes NN-12 idle look-around/blink (deterministic captures).
  const debug = useMemo(() => {
    // Debug query params are test-only; production builds ignore them.
    if (!import.meta.env.DEV) return { face: false, amp: null, morph: null, idle: true };
    const q = new URLSearchParams(window.location.search);
    const raw = q.get("amp");
    const n = raw != null ? Number(raw) : NaN;
    const rawM = q.get("morph");
    const nM = rawM != null ? Number(rawM) : NaN;
    return {
      face: q.has("face"),
      amp: Number.isFinite(n) ? Math.min(1, Math.max(0, n)) : null,
      morph: Number.isFinite(nM) ? Math.min(1, Math.max(0, nM)) : null,
      idle: q.get("idle") !== "0",
    };
  }, []);
  const morph = useRef(debug.face ? 1 : debug.morph ?? 0);
  // Phase 4: smoothed voice envelope feeding uAmp — keeps jaw motion
  // continuous between AnalyserNode updates instead of stepping.
  const ampSmooth = useRef(0);
  // NN-12: wrapper group for whole-face idle micro-motion (look-around +
  // blink). Kept separate from pts.rotation so the spin/yaw-ease logic above
  // is untouched; the blink is a short Y squash on this group only.
  const groupRef = useRef<THREE.Group>(null);
  const lookTarget = useRef({ x: 0, y: 0 });
  const lookCurrent = useRef({ x: 0, y: 0 });
  const nextLook = useRef(0);
  const blinkEnd = useRef(-1);
  const nextBlink = useRef(0);
  // Instrumentation surface for scripts/verify-rocky-render.mjs (dev only).
  useMemo(() => {
    if (!import.meta.env.DEV) return null;
    window.__ROCKY_RENDER__ = {
      frames: 0,
      morph: 0,
      amplitude: 0,
      particleCount: COUNT,
      faceDataLoaded: true,
      calls: 0,
      points: 0,
    };
    window.__ROCKY_RENDER_READY__ = false;
    return null;
  }, []);
  const uniforms = useMemo(
    () => ({
      uColor: { value: new THREE.Color(STATE_COLOR.idle) },
      uPixelRatio: { value: Math.min(window.devicePixelRatio, 2) },
      uMorph: { value: 0 },
      uAmp: { value: 0 },
      uTime: { value: 0 },
      // NN-10: luminosity multiplier on the final particle color — CINEMATIC
      // runs 1.45 for the hotter hologram; OPERATIONS returns it to 1.0 in the
      // same branch that drops the Bloom pass. Lerped in useFrame so profile
      // switches don't pop.
      uLum: { value: 1 },
    }),
    [],
  );

  useFrame((state, delta) => {
    // Increment C / IA-D2: the face state is DERIVED (real signals override the
    // badged demo cycle) — speaking > thinking > error > waiting > base state.
    const snap = useStore.getState();
    const { audioAmp, ttsSpeaking, ttsAmp, renderProfile } = snap;
    const agentState = selectAgentState(snap);
    const pts = points.current;
    if (!pts) return;
    // Phase D: suspend all per-frame work while the tab is hidden — no runaway
    // background rendering. Skip the first frame after restore: its delta spans
    // the hidden gap and would jump the morph/spin.
    if (pausedRef.current) return;
    if (resumedRef.current) {
      resumedRef.current = false;
      return;
    }
    // Clamp delta so a single hitch can't teleport the morph or spin the cloud.
    const d = Math.min(delta, 0.1);
    const t = performance.now() / 1000;

    // Face morph — Phase 3: FACE-UP is the resting state, so the dashboard is
    // built around the recognizable face; the sphere is only the intro state
    // the cloud assembles FROM on load (~2 s ease). Real TTS drives uAmp (the
    // jaw) on top of the formed face — it no longer gates the morph. ?morph=N
    // still pins the transition for frame-accurate captures; ?face=1 remains
    // a harmless alias of the default.
    const morphTarget = debug.morph ?? 1;
    morph.current += (morphTarget - morph.current) * Math.min(1, d * 2.2);
    const m = morph.current;
    // Phase 4: jaw source = the real voice envelope only (mock audioAmp must
    // never twitch the face), temporally smoothed so the AnalyserNode's 50 ms
    // RMS steps don't flicker the jaw. Debug ?amp=N overrides both.
    const ampRaw = debug.amp ?? (ttsSpeaking ? ttsAmp : 0);
    ampSmooth.current += (ampRaw - ampSmooth.current) * Math.min(1, d * 10);
    const amp = ampSmooth.current;
    // R3F clones the `uniforms` prop into the live material, so the memoized
    // object is only the initial seed — the renderer reads
    // matRef.current.uniforms. Write through the material ref (falling back to
    // the memoized object on the first frame, before the material mounts).
    const u = matRef.current?.uniforms ?? uniforms;
    u.uMorph.value = m;
    u.uTime.value = t;
    u.uAmp.value = amp;
    // NN-10: luminosity — CINEMATIC runs the hologram hot (1.45, dialed down
    // from 1.6 so dense cores don't clip toward white); OPERATIONS
    // returns it to 1.0 in the same profile branch that drops the Bloom pass.
    // Lerped so a degrade/recover switch doesn't pop the face brightness.
    const lumTarget = renderProfile === "cinematic" ? 1.45 : 1.0;
    u.uLum.value += (lumTarget - u.uLum.value) * Math.min(1, d * 3);

    // Render instrumentation (see src/rocky-globals.d.ts). Explicitly dev-only:
    // the write side is gated at init and this read block is gated too, so the
    // production bundle contains no diagnostic surface at all.
    if (import.meta.env.DEV) {
      const dbg = window.__ROCKY_RENDER__;
      if (dbg) {
        dbg.frames++;
        dbg.morph = m;
        // Read back through the LIVE material uniforms (matRef), not the memoized
        // seed — R3F clones the uniforms prop, so the seed never receives updates.
        dbg.amplitude = (matRef.current?.uniforms ?? uniforms).uAmp.value;
        dbg.faceDataLoaded = Boolean(pts.geometry.attributes.aFacePos);
        dbg.calls = state.gl.info.render.calls;
        dbg.points = state.gl.info.render.points;
        // Material/uniform binding introspection (dev diagnosis).
        const mat: any = matRef.current;
        (dbg as any).matUMorph = mat?.uniforms?.uMorph?.value ?? null;
        (dbg as any).matUniformsIsMemo = mat ? mat.uniforms === uniforms : null;
        (dbg as any).matUMorphIsMemo = mat ? mat.uniforms?.uMorph === uniforms.uMorph : null;
        (dbg as any).matUniformsKeys = mat ? Object.keys(mat.uniforms ?? {}).join(",") : null;
        (dbg as any).matHasProgram = mat ? Boolean(mat.program) : null;
        if (dbg.frames >= 30) window.__ROCKY_RENDER_READY__ = true;
      }
    }

    // State-driven motion — the spin freezes out as the face forms.
    const speed =
      agentState === "thinking" ? 0.9 :
      agentState === "tool" ? 0.6 :
      agentState === "error" ? 1.6 :
      agentState === "warning" ? 0.3 :
      agentState === "waiting" ? 0.22 : 0.15;
    if (!reduced) pts.rotation.y += d * speed * (1 - m);
    // While the face is up, ease yaw back to front-facing so Rocky looks
    // at the camera instead of showing his profile.
    if (m > 0.02) {
      const twoPi = Math.PI * 2;
      let yaw = pts.rotation.y % twoPi;
      if (yaw > Math.PI) yaw -= twoPi;
      else if (yaw < -Math.PI) yaw += twoPi;
      pts.rotation.y -= yaw * Math.min(1, d * 3) * m;
    }

    // Radial breathing per state + audio amplitude displacement (sphere).
    // Phase 3: the face is the resting state (m→1), and at m≈1 the shader
    // ignores these sphere positions entirely — skip the 30k-point CPU rewrite
    // + GPU upload once the face is fully formed.
    if (m < 0.995) {
      const arr = pts.geometry.attributes.position.array as Float32Array;
      for (let i = 0; i < COUNT; i++) {
        const ix = i * 3;
        const bx = base[ix], by = base[ix + 1], bz = base[ix + 2];
        const len = Math.sqrt(bx * bx + by * by + bz * bz) || 1;
        let r = len;
        if (agentState === "speaking") {
          r += audioAmp * 0.22 * Math.sin(t * 6 + by * 3);
        } else if (agentState === "listening") {
          r += 0.04 * Math.sin(t * 2 + bx * 2);
        } else if (agentState === "thinking") {
          r += 0.06 * Math.sin(t * 4 + bz * 5);
        } else if (agentState === "error") {
          r += 0.1 * Math.sin(t * 14 + i);
        } else if (agentState === "waiting") {
          // Slow, patient pulse — Rocky is holding for a decision, not working.
          r += 0.03 * Math.sin(t * 1.5);
        }
        const s = r / len;
        arr[ix] = bx * s;
        arr[ix + 1] = by * s;
        arr[ix + 2] = bz * s;
      }
      pts.geometry.attributes.position.needsUpdate = true;
    }

    // Color lerp toward state color
    const target = new THREE.Color(STATE_COLOR[agentState]);
    color.current.lerp(target, Math.min(1, d * 3));
    if (matRef.current) {
      (matRef.current.uniforms.uColor.value as THREE.Color).copy(color.current);
    }

    // ---- NN-12: idle look-around + blink (whole-face micro-motion) ----
    // Runs on a wrapper GROUP so the spin/yaw-ease, morph and the shader-side
    // audio jaw (uAmp) stay on their own channels — zero interference by
    // construction. Frozen while TTS is speaking, while the user is listening,
    // during tool activity, and under prefers-reduced-motion. Amplitudes stay
    // ≤ 0.18 rad per the treatment plan (pitch ≤ 0.10, yaw ≤ 0.16).
    const g = groupRef.current;
    if (g) {
      const idleAllowed =
        debug.idle && !reduced && !ttsSpeaking && m > 0.5 &&
        agentState !== "tool" && agentState !== "listening" &&
        agentState !== "waiting";
      if (idleAllowed) {
        if (t >= nextLook.current) {
          nextLook.current = t + 4 + Math.random() * 5; // new target every 4–9 s
          lookTarget.current.x = (Math.random() * 2 - 1) * 0.1;
          lookTarget.current.y = (Math.random() * 2 - 1) * 0.16;
        }
      } else {
        // Ease back to front-facing rather than snapping.
        lookTarget.current.x = 0;
        lookTarget.current.y = 0;
      }
      const ease = Math.min(1, d * 1.5);
      lookCurrent.current.x += (lookTarget.current.x - lookCurrent.current.x) * ease;
      lookCurrent.current.y += (lookTarget.current.y - lookCurrent.current.y) * ease;
      g.rotation.x = lookCurrent.current.x;
      g.rotation.y = lookCurrent.current.y;

      // Blink: whole-face Y squash (peak −4.5%) on a 3–7 s cadence, ~0.22 s
      // long. The jaw lives in the vertex shader on uAmp — a different channel
      // entirely, so a blink can never fight the audio-reactive jaw.
      if (blinkEnd.current < 0 && idleAllowed && t >= nextBlink.current) {
        blinkEnd.current = t + 0.22;
        nextBlink.current = t + 3 + Math.random() * 4;
      }
      if (blinkEnd.current > 0) {
        const remain = blinkEnd.current - t;
        if (remain <= 0) {
          blinkEnd.current = -1;
          g.scale.y = 1;
        } else {
          const p = 1 - remain / 0.22; // 0 → 1 across the blink
          g.scale.y = 1 - Math.sin(p * Math.PI) * 0.045;
        }
      } else {
        g.scale.y = 1;
      }
    }

    // ---- Phase E: frame-time-driven quality profile (measured, not timer-driven) ----
    // Raw (unclamped) frame time is the pressure signal — the rendering-side
    // manifestation of GPU contention. Checked every 30 visible frames. Degrade is
    // responsive (>25% of frames <40fps → operations); recovery is sticky (~1.5s of
    // clean frames required). DWELL only debounces flapping; the trigger is measured.
    const buf = frameBuf.current;
    frameNo.current += 1;
    if (frameNo.current <= 90) {
      // Warmup: cold-start frames (shader compile, first draw, texture upload)
      // routinely spike >200ms and are NOT GPU pressure — keep them out of the
      // decision buffer entirely. Profile block is the last statement of this
      // useFrame, so the early return skips nothing else.
      return;
    }
    buf.push(delta * 1000);
    if (buf.length > 90) buf.shift();
    if (frameNo.current % 30 === 0 && buf.length >= 30) {
      const SLOW_MS = 25; // a frame slower than ~40 fps
      const SPIKE_MS = 200; // severe stall — compositor/GPU preemption under inference bursts
      let slow = 0;
      let spikes = 0;
      for (let i = 0; i < buf.length; i++) {
        if (buf[i] > SLOW_MS) slow++;
        if (buf[i] > SPIKE_MS) spikes++;
      }
      const slowRatio = slow / buf.length;
      const st = profRef.current;
      const now = performance.now();
      const DWELL_MS = 1500;
      if (st.profile === "cinematic") {
        // Sustained pressure OR severe-stall spikes both degrade (both are measured
        // frame times; spikes are how GPU preemption by Strata/XTTS bursts manifests
        // even when the median frame stays at 60fps pacing).
        if ((slowRatio > 0.25 || spikes >= 2) && now - st.lastSwitch > DWELL_MS) {
          st.profile = "operations";
          st.lastSwitch = now;
          st.recovery = 0;
          useStore.getState().setRenderProfile("operations");
        }
      } else if (now - st.lastSwitch > DWELL_MS) {
        // Recovery is strict: 3 consecutive clean-ish checks AND no severe stalls
        // in the window — prevents flapping back into CINEMATIC while GPU
        // preemption spikes persist under inference load.
        st.recovery = slowRatio < 0.05 && spikes === 0 ? st.recovery + 1 : 0;
        if (st.recovery >= 3) {
          st.profile = "cinematic";
          st.lastSwitch = now;
          st.recovery = 0;
          useStore.getState().setRenderProfile("cinematic");
        }
      }
    }
  });

  return (
    // NN-12: wrapper group carries idle look-around + blink so those transforms
    // never touch the points object's own rotation/scale channels.
    <group ref={groupRef}>
    {/* §3 face exclusion zone: the AC6 holo core orb was REMOVED (redesign
        brief 2026-12-17) — its additive Fresnel glow occluded the nose/mouth.
        Nothing may overlap the face; composition returns in Stage C/D. */}
    <points ref={points}>
      <bufferGeometry>
        <bufferAttribute attach="attributes-position" args={[cloud.positions, 3]} />
        <bufferAttribute attach="attributes-aSize" args={[cloud.sizes, 1]} />
        <bufferAttribute attach="attributes-aBright" args={[cloud.brights, 1]} />
        <bufferAttribute attach="attributes-aFacePos" args={[FACE_ATTRS.pos, 3]} />
        <bufferAttribute attach="attributes-aFaceSize" args={[FACE_ATTRS.size, 1]} />
        <bufferAttribute attach="attributes-aFaceBright" args={[FACE_ATTRS.bright, 1]} />
        <bufferAttribute attach="attributes-aFaceColor" args={[FACE_ATTRS.color, 3]} />
        <bufferAttribute attach="attributes-aJaw" args={[FACE_ATTRS.jaw, 1]} />
        <bufferAttribute attach="attributes-aDelay" args={[FACE_ATTRS.delay, 1]} />
      </bufferGeometry>
      <shaderMaterial
        ref={matRef}
        vertexShader={VERT}
        fragmentShader={FRAG}
        uniforms={uniforms}
        transparent
        depthWrite={false}
        blending={THREE.AdditiveBlending}
      />
    </points>
    </group>
  );
}

/* Aspect-aware camera fit: the face cloud measures x ∈ [-2.26, 2.60],
   y ∈ [-1.42, 1.43] (99.5%: x ±2.1). CR-2: fit BOTH axes. The old horizontal-
   only fit left a vertical half-extent of tan(25°)·2.9 ≈ 1.35 < 1.43, so the
   crown touched (and on some canvases crossed) the top edge. FACE_HALF_H = 1.85
   holds the head at ~77% of stage height with room for the bloom halo — the
   brief's "breathing room, never cropped" — the vertical term binds on landscape
   (wide) canvases; on portrait the horizontal term binds but is sized to the head
   subject, not the stray field (see FACE_HALF_W below). */
function CameraFit() {
  const camera = useThree((s) => s.camera);
  const size = useThree((s) => s.size);
  // NN-6: when an Ops drawer is open the face pans up into the clear upper
  // frame. A pure camera translation — proportions, fov and fit math unchanged.
  const opsPanelOpen = useStore((s) => s.opsPanelOpen);
  useEffect(() => {
    const cam = camera as THREE.PerspectiveCamera;
    if (!(cam instanceof THREE.PerspectiveCamera)) return;
    const aspect = size.width / Math.max(1, size.height);
    const tanHalf = Math.tan(THREE.MathUtils.degToRad(cam.fov / 2));
    // Head-subject fit, not stray-field fit. The cloud measures x ∈ [-2.26, 2.60],
    // but the head *subject* (98% of face-band density) ends at |x| ≈ 1.68; beyond
    // that is a sparse stray/bokeh field (~2% of particles — the floating rings).
    // Fitting the stray field (old 2.25) over-zoomed-out narrow portrait canvases,
    // shrinking the head to ~41% of stage height. 1.85 = 98th-pct + bloom halo
    // (matches FACE_HALF_H), so portrait zooms to the head and the sparse strays
    // bleed off the narrow edges. Landscape is unaffected: the vertical term binds
    // there (aspect ≥ ~1.2), and the wider frame still shows the full field.
    const FACE_HALF_W = 1.85;
    // Vertical spread incl. bloom-halo margin (~77% face fill). NN-6 pans the face
    // UP by 0.28 when an Ops drawer is open, lifting the crown (y=1.425) to 1.705
    // above the camera axis. With a constant 1.85 that leaves only 0.145 world
    // units of headroom, and the bloom halo (measured ~0.15 world units above the
    // crown) pushed past row 0 — cropping the top of the head. Widen the vertical
    // fit while the drawer is open so the zoomed-out frame absorbs the pan: the
    // crown+halo then lands ~0.24 world units (~24-40px) below the top edge.
    // Closed-drawer framing is unchanged (1.85).
    const FACE_HALF_H = opsPanelOpen ? 2.1 : 1.85;
    const zDist = Math.max(
      2.9,
      FACE_HALF_W / (tanHalf * aspect),
      FACE_HALF_H / tanHalf,
    );
    cam.position.set(0, opsPanelOpen ? -0.28 : 0, zDist);
    cam.updateProjectionMatrix();
  }, [camera, size, opsPanelOpen]);
  return null;
}

export default function SphereStage() {
  // IA-D2: badge + overlays render the DERIVED state, not the raw demo-cycle value.
  const shown: AgentState = useStore(selectAgentState);
  const renderProfile = useStore((s) => s.renderProfile);
  const cinematic = renderProfile === "cinematic";
  // AC6 holo: unacked crit alerts drive the CA ease + core/reticle red bleed.
  const alertActive = useStore((s) =>
    s.alerts.some((a) => !a.ack && a.severity === "crit"),
  );
  const stageRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = stageRef.current;
    if (!el) return;
    let raf = 0;
    // R3F mounts its drawing buffer at the canvas default (300x150) when the
    // stage has not laid out yet. Force a resize frame after mount and whenever
    // the stage settles so the face viewport matches the container.
    const fix = () => window.dispatchEvent(new Event("resize"));
    const rafId = requestAnimationFrame(fix);
    const timer = window.setTimeout(fix, 250);
    const ro = new ResizeObserver(() => {
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(fix);
    });
    ro.observe(el);
    return () => {
      ro.disconnect();
      cancelAnimationFrame(raf);
      cancelAnimationFrame(rafId);
      window.clearTimeout(timer);
    };
  }, []);
  // Dev-only test hook (stripped from production by the DEV gate, consistent with
  // the __ROCKY_RENDER__ surface): lets scripts/ exercise the Operations rendering
  // path deterministically instead of waiting for measured GPU pressure to trip it.
  useEffect(() => {
    if (!import.meta.env.DEV) return;
    (window as any).__ROCKY_SET_PROFILE__ = (p: "cinematic" | "operations") =>
      useStore.getState().setRenderProfile(p);
    // Increment C: deterministic state exercise for gates/screenshots (null = derive).
    (window as any).__ROCKY_SET_STATE__ = (s: AgentState | null) =>
      useStore.getState().setStateOverride(s);
    return () => {
      delete (window as any).__ROCKY_SET_PROFILE__;
      delete (window as any).__ROCKY_SET_STATE__;
    };
  }, []);
  return (
    <div ref={stageRef} className="relative h-full w-full">
      <Canvas
        // Phase 3: slightly tighter framing so the face holds ~3/4 of the
        // stage height at dashboard size (was 3.2 — the face read small).
        camera={{ position: [0, 0, 2.9], fov: 50 }}
        // Operations profile renders at 1x (no supersampling) to cut fragment
        // workload under GPU pressure; Cinematic keeps the full [1,2] range.
        dpr={cinematic ? [1, 2] : [1, 1]}
        gl={{ antialias: false }}
        onCreated={({ gl }) => {
          if (import.meta.env.DEV) {
            gl.domElement.addEventListener("webglcontextlost", () => {
              (window.__ROCKY_EVENTS__ ??= []).push("webglcontextlost");
            });
          }
        }}
      >
        {/* NN-3: pure-black stage — maximum contrast for the neon face. */}
        <color attach="background" args={["#000000"]} />
        <CameraFit />
        <RockySphere />
        {/* §3 face exclusion zone: the orbital telemetry reticle was REMOVED
            (redesign brief 2026-12-17) — its ring/ticks/hoop crossed the head
            silhouette. Edge-safe framing returns with the Stage C/D
            composition; nothing decorative may overlap the face. */}
        {cinematic ? (
          /* AC6 holo: selective bloom + alert-eased CA + CRT glass pass +
             NEUTRAL tonemap — see holo/HoloEffects.tsx. */
          <HoloEffects alertActive={alertActive} />
        ) : (
          // Operations: drop the Bloom pass (the dominant post-process cost).
          // Particles still glow via their own additive shader; face recognition,
          // morph, jaw displacement and audio response are fully preserved.
          <EffectComposer key="operations">
            <ToneMapping mode={ToneMappingMode.NEUTRAL} />
          </EffectComposer>
        )}
      </Canvas>
      {/* D-1: holographic projection surface — faint grid + concentric rings
          over the black stage so the face reads as embedded in a holo display
          instead of floating in a void. Portrait only, very low opacity;
          purely decorative, zero scene/particle impact. */}
      <div className="stage-holo pointer-events-none absolute inset-0" aria-hidden="true" />
      {/* NN-4: stage-local film — scanlines + edge vignette over the face so
          the projection itself carries the CRT/holo texture, not just the page. */}
      <div className="stage-film pointer-events-none absolute inset-0" aria-hidden="true" />
      {/* AC6 holo: chamfered HUD frame — cut-corner outline + corner brackets. */}
      <div className="holo-frame pointer-events-none absolute inset-0" aria-hidden="true">
        <svg className="h-full w-full" preserveAspectRatio="none" viewBox="0 0 100 100">
          <polygon
            points="3,0.5 97,0.5 99.5,3 99.5,97 97,99.5 3,99.5 0.5,97 0.5,3"
            fill="none"
            stroke="rgba(0,229,255,0.30)"
            strokeWidth="1"
            vectorEffect="non-scaling-stroke"
          />
        </svg>
      </div>
      <div className="pointer-events-none absolute bottom-3 left-1/2 -translate-x-1/2 portrait:hidden">
        <span
          className="num rounded border border-line bg-bg1/80 px-3 py-1 text-[14px] uppercase tracking-widest neon-text"
          style={{ color: STATE_COLOR[shown] }}
        >
          {shown}
        </span>
      </div>
      {/* Rendering quality profile (driven by measured frame time, not a timer). */}
      <div className="pointer-events-none absolute right-3 top-3">
        <span
          data-testid="render-profile"
          className="num rounded border border-line bg-bg1/80 px-2 py-0.5 text-[11px] uppercase tracking-widest"
          style={{ color: cinematic ? "#00ff9f" : "#ff9e00" }}
        >
          {cinematic ? "CINEMATIC" : "OPERATIONS"}
        </span>
      </div>
    </div>
  );
}