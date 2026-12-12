import { Canvas, useFrame } from "@react-three/fiber";
import { EffectComposer, Bloom, ToneMapping } from "@react-three/postprocessing";
import { ToneMappingMode } from "postprocessing";
import { useMemo, useRef } from "react";
import * as THREE from "three";
import { useStore } from "../store";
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

const STATE_COLOR: Record<AgentState, string> = {
  idle: "#00e5ff",
  listening: "#4dc8ff",
  thinking: "#b44dff",
  speaking: "#00ff9f",
  tool: "#ff9e00",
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
    float jaw = uAmp * aJaw * m;
    vec3 faceP = aFacePos + shimmer;
    faceP.y -= jaw * 0.17;
    faceP.z += jaw * 0.04;

    vec3 pos = mix(position, faceP, m);
    vBright = mix(aBright, aFaceBright, m);
    // Match the reference's cool cyan palette: the sampled source colors are a
    // desaturated blue-white, which additive blending renders as neutral white.
    // Saturate them and push the hue toward blue so dense cores read cyan.
    float fl = dot(aFaceColor, vec3(0.299, 0.587, 0.114));
    vec3 graded = mix(vec3(fl), aFaceColor, 1.6) * vec3(0.68, 0.92, 1.22);
    vTint = mix(uColor, graded, m);
    vec4 mv = modelViewMatrix * vec4(pos, 1.0);
    gl_PointSize = mix(aSize, aFaceSize, m) * uPixelRatio * (13.5 / -mv.z);
    gl_Position = projectionMatrix * mv;
  }
`;

const FRAG = /* glsl */ `
  varying float vBright;
  varying vec3 vTint;
  void main() {
    vec2 uv = gl_PointCoord - 0.5;
    float d = length(uv);
    float alpha = smoothstep(0.5, 0.0, d);
    alpha *= alpha;
    vec3 col = vTint * (0.5 + vBright * 0.55);
    gl_FragColor = vec4(col, alpha * vBright * 0.65);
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
  // Debug hooks: ?face=1 snaps to the face (screenshot/testing),
  // ?amp=0.9 forces the voice envelope (jaw verification),
  // ?morph=0.5 pins the transition for frame-accurate captures.
  const debug = useMemo(() => {
    // Debug query params are test-only; production builds ignore them.
    if (!import.meta.env.DEV) return { face: false, amp: null, morph: null };
    const q = new URLSearchParams(window.location.search);
    const raw = q.get("amp");
    const n = raw != null ? Number(raw) : NaN;
    const rawM = q.get("morph");
    const nM = rawM != null ? Number(rawM) : NaN;
    return {
      face: q.has("face"),
      amp: Number.isFinite(n) ? Math.min(1, Math.max(0, n)) : null,
      morph: Number.isFinite(nM) ? Math.min(1, Math.max(0, nM)) : null,
    };
  }, []);
  const morph = useRef(debug.face ? 1 : debug.morph ?? 0);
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
    }),
    [],
  );

  useFrame((state, delta) => {
    const { agentState, audioAmp, ttsSpeaking, ttsAmp } = useStore.getState();
    const pts = points.current;
    if (!pts) return;
    const t = performance.now() / 1000;

    // Face morph — driven by real Rocky TTS playback (or the ?face debug
    // param / ?morph pin), never by the mock agent-state script.
    const faceOn = ttsSpeaking || debug.face;
    const morphTarget = debug.morph ?? (faceOn ? 1 : 0);
    morph.current += (morphTarget - morph.current) * Math.min(1, delta * 2.2);
    const m = morph.current;
    const amp = debug.amp ?? (ttsSpeaking ? ttsAmp : audioAmp);
    // R3F clones the `uniforms` prop into the live material, so the memoized
    // object is only the initial seed — the renderer reads
    // matRef.current.uniforms. Write through the material ref (falling back to
    // the memoized object on the first frame, before the material mounts).
    const u = matRef.current?.uniforms ?? uniforms;
    u.uMorph.value = m;
    u.uTime.value = t;
    u.uAmp.value = amp;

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
      agentState === "warning" ? 0.3 : 0.15;
    if (!reduced) pts.rotation.y += delta * speed * (1 - m);
    // While the face is up, ease yaw back to front-facing so Rocky looks
    // at the camera instead of showing his profile.
    if (m > 0.02) {
      const twoPi = Math.PI * 2;
      let yaw = pts.rotation.y % twoPi;
      if (yaw > Math.PI) yaw -= twoPi;
      else if (yaw < -Math.PI) yaw += twoPi;
      pts.rotation.y -= yaw * Math.min(1, delta * 3) * m;
    }

    // Radial breathing per state + audio amplitude displacement (sphere).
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
      }
      const s = r / len;
      arr[ix] = bx * s;
      arr[ix + 1] = by * s;
      arr[ix + 2] = bz * s;
    }
    pts.geometry.attributes.position.needsUpdate = true;

    // Color lerp toward state color
    const target = new THREE.Color(STATE_COLOR[agentState]);
    color.current.lerp(target, Math.min(1, delta * 3));
    if (matRef.current) {
      (matRef.current.uniforms.uColor.value as THREE.Color).copy(color.current);
    }
  });

  return (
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
  );
}

export default function SphereStage() {
  const agentState = useStore((s) => s.agentState);
  const ttsSpeaking = useStore((s) => s.ttsSpeaking);
  const shown: AgentState = ttsSpeaking ? "speaking" : agentState;
  return (
    <div className="relative h-full w-full">
      <Canvas
        camera={{ position: [0, 0, 3.2], fov: 50 }}
        dpr={[1, 2]}
        gl={{ antialias: false }}
        onCreated={({ gl }) => {
          if (import.meta.env.DEV) {
            gl.domElement.addEventListener("webglcontextlost", () => {
              (window.__ROCKY_EVENTS__ ??= []).push("webglcontextlost");
            });
          }
        }}
      >
        <color attach="background" args={["#030308"]} />
        <RockySphere />
        <EffectComposer>
          <Bloom
            intensity={0.7}
            luminanceThreshold={0.4}
            luminanceSmoothing={0.25}
            mipmapBlur
          />
          {/* Roll off HDR additive accumulation instead of clipping to white:
              keeps dense cores blue/cyan rather than blown-out 255,255,255. */}
          <ToneMapping mode={ToneMappingMode.NEUTRAL} />
        </EffectComposer>
      </Canvas>
      <div className="pointer-events-none absolute bottom-3 left-1/2 -translate-x-1/2">
        <span
          className="num rounded border border-line bg-bg1/80 px-3 py-1 text-[11px] uppercase tracking-widest neon-text"
          style={{ color: STATE_COLOR[shown] }}
        >
          {shown}
        </span>
      </div>
    </div>
  );
}