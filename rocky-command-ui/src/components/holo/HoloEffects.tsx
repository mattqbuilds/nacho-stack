import { useMemo, useRef } from "react";
import { useFrame } from "@react-three/fiber";
import {
  EffectComposer,
  Bloom,
  ChromaticAberration,
  ToneMapping,
} from "@react-three/postprocessing";
import { ToneMappingMode } from "postprocessing";
import type { ChromaticAberrationEffect } from "postprocessing";
import * as THREE from "three";
import { CrtScanline } from "./CrtScanline";

/* AC6 tactical holo — cinematic post stack.
 *
 * Pass order (mirrors the verified BR2049 baseline exactly, then adds glass):
 *   1. Bloom — luminance-SELECTIVE (threshold 0.42): only the hot face cores,
 *      bloom patches and the core rim exceed it; mid-tone hues are not washed.
 *      (True Selection-based SelectiveBloom would need a darkened duplicate
 *      layer + selectionMap plumbing — the threshold path gives the same
 *      "only bright things bloom" contract at zero architectural risk.)
 *   2. ChromaticAberration — radial lens fringe; the offset is EASED between
 *      rest [0.0008, 0.0005] and alert [0.0032, 0.0020] in useFrame, so crit
 *      states get the "subtle CA on alert" without re-rendering the composer.
 *   3. CrtScanline — animated optical-glass pass (barrel + scanlines + roll).
 *   4. ToneMapping NEUTRAL — rolls off HDR additive accumulation (unchanged).
 *
 * The composer keeps key="cinematic" so profile switches remount it exactly
 * as before; OPERATIONS never renders this tree (ToneMapping-only path). */

const CA_REST = new THREE.Vector2(0.0008, 0.0005);
const CA_ALERT = new THREE.Vector2(0.0032, 0.002);

export function HoloEffects({ alertActive }: { alertActive: boolean }) {
  const caRef = useRef<ChromaticAberrationEffect>(null);
  const target = useMemo(() => CA_REST.clone(), []);

  useFrame((_, delta) => {
    const ca = caRef.current;
    if (!ca) return;
    target.copy(alertActive ? CA_ALERT : CA_REST);
    // Frame-rate-independent ease (~6/s) toward the target offset.
    const k = Math.min(1, Math.min(delta, 0.1) * 6);
    ca.offset.x += (target.x - ca.offset.x) * k;
    ca.offset.y += (target.y - ca.offset.y) * k;
  });

  return (
    <EffectComposer key="cinematic">
      <Bloom
        intensity={1.0}
        luminanceThreshold={0.42}
        luminanceSmoothing={0.3}
        mipmapBlur
      />
      {/* Stable module-level Vector2 reference → R3F applies it once at mount
          and never re-applies it, so the imperative ease above owns the value
          across re-renders. */}
      <ChromaticAberration
        ref={caRef}
        offset={CA_REST}
        radialModulation
        modulationOffset={0.35}
      />
      <CrtScanline />
      <ToneMapping mode={ToneMappingMode.NEUTRAL} />
    </EffectComposer>
  );
}