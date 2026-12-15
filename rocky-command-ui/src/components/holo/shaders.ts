/* AC6 tactical holo — core shaders.
 *
 * The inner core is a low-poly icosahedron rendered ADDITIVELY with depth
 * writes off, sitting beneath the instanced particle cloud. It carries no
 * face attributes (those belong to the particle system) — it is driven purely
 * by the time / TTS-RMS / alert uniforms below, so it can never collapse or
 * fight the morph pipeline. */

export const CORE_VERT = /* glsl */ `
  uniform float uTime;
  uniform float uAmp;
  uniform float uAlert;
  varying vec3 vNormal;
  varying vec3 vViewDir;
  varying vec3 vLocal;
  void main() {
    // TTS RMS breathing: the core swells subtly with the voice envelope so
    // speech reads in the hologram's body, not just the jaw particles.
    float breathe = 1.0 + uAmp * 0.05 + sin(uTime * 1.3) * 0.008;
    vec3 p = position * breathe;
    // Crit-alert tension: high-frequency surface shiver along the normals.
    p += normal * sin(uTime * 31.0 + position.y * 17.0) * 0.006 * uAlert;
    vec4 wp = modelMatrix * vec4(p, 1.0);
    vNormal = normalize(mat3(modelMatrix) * normal);
    vViewDir = normalize(cameraPosition - wp.xyz);
    vLocal = position;
    gl_Position = projectionMatrix * viewMatrix * wp;
  }
`;

export const CORE_FRAG = /* glsl */ `
  uniform float uTime;
  uniform float uAmp;
  uniform float uAlert;
  uniform vec3 uCoreColor;
  uniform vec3 uGlowColor;
  uniform vec3 uAlertColor;
  varying vec3 vNormal;
  varying vec3 vViewDir;
  varying vec3 vLocal;
  void main() {
    vec3 n = normalize(vNormal);
    vec3 v = normalize(vViewDir);
    // Fresnel rim: grazing angles glow — the holographic edge signature.
    float fres = pow(1.0 - clamp(dot(n, v), 0.0, 1.0), 2.2);
    // Facet shading: the icosahedron's flat per-facet normals give the
    // low-poly read; a fixed key light from upper-left keeps facets distinct
    // without adding a light rig to the scene.
    float key = clamp(dot(n, normalize(vec3(-0.4, 0.8, 0.6))), 0.0, 1.0);
    // Projection refresh band sweeping up the core (single soft pulse per
    // sweep — two opposing smoothsteps shape one lobe of the sawtooth).
    float bandPhase = fract(vLocal.y * 0.9 - uTime * 0.35);
    float band = smoothstep(0.0, 0.35, bandPhase) * smoothstep(0.70, 0.35, bandPhase);
    vec3 col = uCoreColor * (0.10 + key * 0.16);        // dim faceted body
    col += uGlowColor * fres * (0.55 + uAmp * 0.45);   // fresnel rim (bloom food)
    col += uGlowColor * band * 0.18;                   // refresh band
    // Crit alert: everything bleeds toward red, rim pulses.
    float pulse = 0.5 + 0.5 * sin(uTime * 6.0);
    col = mix(col, uAlertColor * (0.6 + pulse * 0.5), uAlert * 0.65);
    // Additive blending — alpha is irrelevant; emission is what matters.
    gl_FragColor = vec4(col, 1.0);
  }
`;