import { useEffect, useMemo, useRef } from "react";
import { useFrame } from "@react-three/fiber";
import * as THREE from "three";
import { useStore } from "../../store";
import { CORE_VERT, CORE_FRAG } from "./shaders";

/* AC6 tactical holo — inner core: a Fresnel-lit low-poly icosahedron plus a
   wireframe containment cage, riding INSIDE the instanced particle cloud.
   Self-contained: reads the store directly each frame (the same getState
   pattern RockySphere uses) — no prop drilling from SphereStage. */

const CORE_RADIUS = 0.78;
const CAGE_RADIUS = 1.06;

const CYAN = new THREE.Color("#00e5ff");
const RED = new THREE.Color("#ff2957");
const _tint = new THREE.Color(); // scratch — no per-frame allocation

export function HoloCore() {
  const coreRef = useRef<THREE.Mesh>(null);
  const coreMatRef = useRef<THREE.ShaderMaterial>(null);
  const cageRef = useRef<THREE.Mesh>(null);
  const cageMatRef = useRef<THREE.MeshBasicMaterial>(null);
  const ampSmooth = useRef(0);
  const alertSmooth = useRef(0);
  const hiddenRef = useRef(false);
  const reduced = useMemo(
    () => window.matchMedia("(prefers-reduced-motion: reduce)").matches,
    [],
  );

  // Phase D discipline: suspend per-frame work while the tab is hidden.
  useEffect(() => {
    const onVis = () => {
      hiddenRef.current = document.visibilityState === "hidden";
    };
    document.addEventListener("visibilitychange", onVis);
    return () => document.removeEventListener("visibilitychange", onVis);
  }, []);

  // Icosahedron geometry is non-indexed (a vertex soup per face), so
  // computeVertexNormals yields FLAT per-facet normals — the low-poly read
  // comes from the geometry itself, not a flatShading flag.
  const coreGeo = useMemo(() => {
    const g = new THREE.IcosahedronGeometry(CORE_RADIUS, 1);
    g.computeVertexNormals();
    return g;
  }, []);
  const cageGeo = useMemo(() => new THREE.IcosahedronGeometry(CAGE_RADIUS, 1), []);

  const uniforms = useMemo(
    () => ({
      uTime: { value: 0 },
      uAmp: { value: 0 },
      uAlert: { value: 0 },
      uCoreColor: { value: new THREE.Color(0.05, 0.22, 0.3) },
      uGlowColor: { value: new THREE.Color(0.0, 0.9, 1.0) },
      uAlertColor: { value: RED.clone() },
    }),
    [],
  );

  useFrame((state, delta) => {
    if (hiddenRef.current) return;
    const snap = useStore.getState();
    const d = Math.min(delta, 0.1);
    // Voice envelope — real TTS RMS only (the mock audioAmp must never
    // twitch the hologram), smoothed on the same cadence as the stage jaw.
    const ampRaw = snap.ttsSpeaking ? snap.ttsAmp : 0;
    ampSmooth.current += (ampRaw - ampSmooth.current) * Math.min(1, d * 10);
    // Crit-alert bleed (unacked critical alerts), eased.
    const crit = snap.alerts.some((a) => !a.ack && a.severity === "crit");
    alertSmooth.current += ((crit ? 1 : 0) - alertSmooth.current) * Math.min(1, d * 4);

    // R3F clones the `uniforms` prop into the live material, so write through
    // the material ref (falling back to the seed before mount).
    const u = coreMatRef.current?.uniforms ?? uniforms;
    u.uTime.value = state.clock.elapsedTime;
    u.uAmp.value = ampSmooth.current;
    u.uAlert.value = alertSmooth.current;

    // Cage: cyan → red + brighter on alert.
    const cage = cageMatRef.current;
    if (cage) {
      _tint.copy(CYAN).lerp(RED, alertSmooth.current);
      cage.color.copy(_tint);
      cage.opacity = 0.07 + alertSmooth.current * 0.09;
    }

    if (!reduced) {
      if (coreRef.current) {
        coreRef.current.rotation.y += d * 0.25;
        coreRef.current.rotation.x += d * 0.07;
      }
      if (cageRef.current) {
        cageRef.current.rotation.y -= d * 0.11;
        cageRef.current.rotation.z += d * 0.05;
      }
    }
  });

  return (
    <group>
      <mesh ref={coreRef} geometry={coreGeo}>
        <shaderMaterial
          ref={coreMatRef}
          vertexShader={CORE_VERT}
          fragmentShader={CORE_FRAG}
          uniforms={uniforms}
          transparent
          depthWrite={false}
          blending={THREE.AdditiveBlending}
        />
      </mesh>
      <mesh ref={cageRef} geometry={cageGeo}>
        <meshBasicMaterial
          ref={cageMatRef}
          color="#00e5ff"
          wireframe
          transparent
          opacity={0.07}
          depthWrite={false}
          blending={THREE.AdditiveBlending}
        />
      </mesh>
    </group>
  );
}