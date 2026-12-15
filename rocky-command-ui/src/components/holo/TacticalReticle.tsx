import { useEffect, useMemo, useRef } from "react";
import { useFrame } from "@react-three/fiber";
import * as THREE from "three";
import { useStore } from "../../store";

/* AC6 tactical holo — orbital telemetry reticle: a screen-locked HUD layer
   (sibling of the face group, so idle look-around/blink never drags it).
   Main ring + 36 radial ticks + a tilted precessing orbital hoop + four
   target-lock corner brackets. Everything is additive with depth writes off,
   so the lines glow THROUGH the particle volume instead of occluding it. */

const CYAN = new THREE.Color("#00e5ff");
const RED = new THREE.Color("#ff2957");
const _tint = new THREE.Color(); // scratch — no per-frame allocation

const RING_R = 1.62;
const ORBIT_R = 1.78;
const TICK_R1 = 1.5;
const BRACKET_X = 1.98;
const BRACKET_Y = 1.52;
const ARM = 0.3;

function circleGeometry(r: number, seg: number): THREE.BufferGeometry {
  const pos = new Float32Array(seg * 3);
  for (let i = 0; i < seg; i++) {
    const a = (i / seg) * Math.PI * 2;
    pos[i * 3] = Math.cos(a) * r;
    pos[i * 3 + 1] = Math.sin(a) * r;
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.BufferAttribute(pos, 3));
  return g;
}

function tickGeometry(): THREE.BufferGeometry {
  const pos: number[] = [];
  const N = 36;
  for (let i = 0; i < N; i++) {
    const a = (i / N) * Math.PI * 2;
    const major = i % 9 === 0; // every 90°
    const r2 = major ? TICK_R1 + 0.22 : TICK_R1 + 0.1;
    const c = Math.cos(a);
    const s = Math.sin(a);
    pos.push(c * TICK_R1, s * TICK_R1, 0, c * r2, s * r2, 0);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(pos), 3));
  return g;
}

function bracketGeometry(): THREE.BufferGeometry {
  const pos: number[] = [];
  // [cx, cy, sx, sy] — sx/sy point inward toward the target.
  const corners: Array<[number, number, number, number]> = [
    [-BRACKET_X, BRACKET_Y, 1, -1],
    [BRACKET_X, BRACKET_Y, -1, -1],
    [-BRACKET_X, -BRACKET_Y, 1, 1],
    [BRACKET_X, -BRACKET_Y, -1, 1],
  ];
  for (const [cx, cy, sx, sy] of corners) {
    pos.push(cx, cy, 0, cx + sx * ARM, cy, 0); // horizontal arm
    pos.push(cx, cy, 0, cx, cy + sy * ARM, 0); // vertical arm
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(pos), 3));
  return g;
}

function lineMaterial(opacity: number): THREE.LineBasicMaterial {
  return new THREE.LineBasicMaterial({
    color: CYAN.clone(),
    transparent: true,
    opacity,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  });
}

export function TacticalReticle() {
  const rootRef = useRef<THREE.Group>(null);
  const tickRef = useRef<THREE.LineSegments>(null);
  const orbRef = useRef<THREE.Group>(null);
  const ampSmooth = useRef(0);
  const alertSmooth = useRef(0);
  const hiddenRef = useRef(false);
  const reduced = useMemo(
    () => window.matchMedia("(prefers-reduced-motion: reduce)").matches,
    [],
  );

  useEffect(() => {
    const onVis = () => {
      hiddenRef.current = document.visibilityState === "hidden";
    };
    document.addEventListener("visibilitychange", onVis);
    return () => document.removeEventListener("visibilitychange", onVis);
  }, []);

  const ringGeo = useMemo(() => circleGeometry(RING_R, 96), []);
  const orbGeo = useMemo(() => circleGeometry(ORBIT_R, 96), []);
  const tickGeo = useMemo(tickGeometry, []);
  const bracketGeo = useMemo(bracketGeometry, []);
  const ringMat = useMemo(() => lineMaterial(0.28), []);
  const tickMat = useMemo(() => lineMaterial(0.4), []);
  const orbMat = useMemo(() => lineMaterial(0.15), []);
  const bracketMat = useMemo(() => lineMaterial(0.5), []);

  useFrame((_, delta) => {
    if (hiddenRef.current) return;
    const snap = useStore.getState();
    const d = Math.min(delta, 0.1);
    const ampRaw = snap.ttsSpeaking ? snap.ttsAmp : 0;
    ampSmooth.current += (ampRaw - ampSmooth.current) * Math.min(1, d * 10);
    const crit = snap.alerts.some((a) => !a.ack && a.severity === "crit");
    alertSmooth.current += ((crit ? 1 : 0) - alertSmooth.current) * Math.min(1, d * 4);
    const amp = ampSmooth.current;
    const alert = alertSmooth.current;

    // Tint + opacity respond to the voice envelope and crit alerts.
    _tint.copy(CYAN).lerp(RED, alert);
    ringMat.color.copy(_tint);
    tickMat.color.copy(_tint);
    orbMat.color.copy(_tint);
    bracketMat.color.copy(_tint);
    ringMat.opacity = 0.24 + amp * 0.16 + alert * 0.14;
    tickMat.opacity = 0.34 + amp * 0.2 + alert * 0.16;
    bracketMat.opacity = 0.46 + amp * 0.22;

    if (!reduced) {
      if (tickRef.current) tickRef.current.rotation.z += d * (0.1 + alert * 0.55);
      if (orbRef.current) orbRef.current.rotation.z -= d * 0.07;
      if (rootRef.current) {
        // Slow HUD sway + lock breathing on the voice envelope.
        const t = performance.now() / 1000;
        rootRef.current.rotation.z = Math.sin(t * 0.05) * 0.03;
        rootRef.current.scale.setScalar(1 + amp * 0.015);
      }
    }
  });

  return (
    <group ref={rootRef} position={[0, 0, -0.35]}>
      <lineLoop geometry={ringGeo} material={ringMat} />
      <lineSegments ref={tickRef} geometry={tickGeo} material={tickMat} />
      <group ref={orbRef} rotation={[1.12, 0, 0]}>
        <lineLoop geometry={orbGeo} material={orbMat} />
      </group>
      <lineSegments geometry={bracketGeo} material={bracketMat} />
    </group>
  );
}