import { BlendFunction, Effect } from "postprocessing";
import { wrapEffect } from "@react-three/postprocessing";
import { Color, Uniform } from "three";
import type { WebGLRenderer, WebGLRenderTarget } from "three";

/* AC6 tactical holo — animated CRT / optical-glass pass.
 *
 * A screen-space effect built on the postprocessing@6.39.6 conventions:
 *   - void mainUv(inout vec2 uv)  → optical barrel distortion of the sample
 *     coordinates (clamped so the curved edge never samples past the frame)
 *   - void mainImage(...)         → scanlines, rolling interference band,
 *     sub-1% flicker and corner falloff over the input color
 *
 * BlendFunction.SRC replaces the buffer (same contract ToneMappingEffect
 * uses); the effect darkens multiplicatively, so ToneMapping downstream
 * still rolls off the result instead of clipping it.
 *
 * Scanline frequency is uv-space (not texel-space): postprocessing does NOT
 * inject a texelSize uniform into arbitrary effect shaders (it exists only
 * inside the Kawase blur internals), so a fixed uv frequency keeps the lines
 * a constant fraction of stage height at any resolution/dpr. */

const FRAG = /* glsl */ `
  uniform float uTime;
  uniform float uScan;
  uniform float uCurvature;
  uniform vec3 uTint;

  void mainUv(inout vec2 uv) {
    vec2 cc = uv - 0.5;
    float r2 = dot(cc, cc);
    uv = clamp(uv + cc * r2 * uCurvature, vec2(0.002), vec2(0.998));
  }

  void mainImage(const in vec4 inputColor, const in vec2 uv, out vec4 outputColor) {
    // Fine scanlines — ~54 full cycles across the stage height.
    float lines = 0.5 + 0.5 * sin(uv.y * 340.0);
    float scan = 1.0 - uScan * lines;
    // Rolling interference band drifting up the glass (one soft lobe per sweep).
    float roll = fract(uv.y * 0.55 - uTime * 0.09);
    float band = smoothstep(0.0, 0.18, roll) * smoothstep(0.42, 0.18, roll);
    // Slow flicker — two incommensurate sines, well under 1% depth.
    float flicker = 1.0 + sin(uTime * 9.3) * 0.004 + sin(uTime * 23.7) * 0.003;
    // Corner falloff — optical glass edge, mixed shallow so it never dims
    // the face itself (the DOM stage-film vignette already carries the rest).
    float vig = smoothstep(0.92, 0.30, length(uv - 0.5));
    vec3 col = inputColor.rgb * scan * flicker * mix(0.72, 1.0, vig);
    col += uTint * band * 0.028;
    outputColor = vec4(col, 1.0);
  }
`;

export interface CrtScanlineOptions {
  /** Scanline darkening depth, 0..1 (default 0.16). */
  scan?: number;
  /** Barrel distortion strength (default 0.06 — subtle glass bend). */
  curvature?: number;
  /** Interference-band tint. */
  tint?: string;
}

export class CrtScanlineEffect extends Effect {
  constructor(options: CrtScanlineOptions = {}) {
    super("CrtScanlineEffect", FRAG, {
      blendFunction: BlendFunction.SRC,
      uniforms: new Map<string, Uniform>([
        ["uTime", new Uniform(0)],
        ["uScan", new Uniform(options.scan ?? 0.16)],
        ["uCurvature", new Uniform(options.curvature ?? 0.06)],
        // vec3 uniforms need a Color (or Vector3/sequence) — three's
        // setValueV3f falls through to uniform3fv for anything else and a
        // string throws "cannot be converted to a sequence" every frame.
        ["uTint", new Uniform(new Color(options.tint ?? "#37e6ff"))],
      ]),
    });
  }

  update(
    _renderer: WebGLRenderer,
    _inputBuffer: WebGLRenderTarget,
    deltaTime: number,
  ): void {
    (this.uniforms.get("uTime") as Uniform<number>).value += deltaTime;
  }
}

export const CrtScanline = wrapEffect(CrtScanlineEffect);