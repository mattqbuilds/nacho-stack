# Rocky Command Center — Face Framing + Neon-Noir Color Restoration

**Date:** 2026-12-15 · **Scope:** `rocky-command-ui` · **Status:** All gates green, uncommitted (awaiting authorization)

## 1. Root cause of head clipping

The old `CameraFit` fit the camera distance to the face cloud **horizontally only**
(`FACE_HALF_W`). With the 25° perspective FOV at that distance, the visible vertical
half-extent was `tan(25°) · 2.9 ≈ 1.35` world units, while the actual face cloud
(measured from `faceData.ts` FACE_POS, 30,000 points) spans `y ∈ [−1.419, +1.425]` —
half-height **1.425 > 1.35**, so the crown/forehead fell outside the frustum. In
portrait aspects the horizontal-only fit pulled the camera even closer, worsening it.

Measured true bounds: `x ∈ [−2.263, 2.602]`, `y ∈ [−1.419, 1.425]`, `z ∈ [−0.25, 0.25]`.

## 2. Camera / framing changes

Two-axis aspect-aware fit in `CameraFit` (committed in HEAD, re-verified this session —
working-tree diff touches **no** camera code):

- `FACE_HALF_W = 2.25`, `FACE_HALF_H = 1.85` (safety margin ≈ 0.42 units over the
  1.425 cloud half-height; jaw animation displaces chin down by at most
  `uAmp · 0.22 ≈ 0.22` units — still 0.2 units inside the frame, and the ops-panel
  camera pan (`y = −0.28`) leaves 0.145+ units of crown margin).
- Fit computes distance from **both** axes: `dist = max(halfW / (tan(fov/2)·aspect),
  halfH / tan(fov/2))` — no stretching/squashing (uniform perspective), recalculated
  on every viewport/resize event, portrait and landscape.
- Face remains centered; negative space preserved (visible margins at all 5 resolutions).

## 3. Shader / material color changes (working tree, `SphereStage.tsx`)

The sampled `faceData` colors are desaturated blue-white (density/luminance data, not
hue); the old grade multiplied them toward cyan and additive blending collapsed the
30k-point cloud into near-uniform white/cyan. Rebuilt the tint from **source luminance
+ stable face-space position + deterministic hashes** (zoning uses `aFacePos`, not the
animated position, so colors never flicker):

| Zone | Rule | Purpose |
|---|---|---|
| Deep blue `P_BLUE` | luminance-driven shadow mask (`srcLum` < 0.30–0.60) | shadow-side definition, features stay readable |
| Violet `P_VIOLET` | jaw zone `1 − smoothstep(−1.10, 0.20, y)` × 0.90 | real violet mass on mouth→chin→jaw (narrow band had collapsed to cyan) |
| Magenta `P_MAGENTA` | rim `smoothstep(0.25, 0.70, |x|)` × `step(0.62, hsh)` × 0.95 | selective pink rim accents (~30% of rim subset) |
| Emerald `P_GREEN` | `step(0.80, hsh2)` — **independent second hash** | ~14% green accent subset; previously keyed off `hsh`, nesting green inside magenta where it never read |
| White `P_WHITE` | `hiBand(0.74–0.92) × step(0.80, …) × 0.65` | limited highlight accent, not a wash (was 28% pick @ 0.80) |

Hue corrections for additive gain: `P_GREEN = vec3(0.15, 1.00, 0.18)` (blue 0.38 had
pushed post-gain hue to ~148°, the cyan boundary; now ~125° true green), `P_VIOLET`
low-green so it reads ~272° violet, not blue.

**Bloom:** `luminanceThreshold 0.15 → 0.42` (intensity 1.35 unchanged) so mid-tone hues
aren't washed toward white; OPERATIONS profile still drops the bloom pass entirely.

Untouched per invariants: `faceData.ts`, particle count, `uMorph`, audio/`ttsAmp`
pipeline, jaw displacement, blink/look-around, profile switching, visibility suspension,
GPU-preemption protection, `__ROCKY_RENDER_READY__`.

## 4. Before / after

- **Before:** user screenshot (`dashboard_20261214_182145`, resaved
  `cache/scratch/user_shot_resized.jpg`) — crown clipped, face predominantly white/cyan.
- **After:** `artifacts/frame-{res}-{profile}.png` — 10 fresh canvas captures
  (5 resolutions × CINEMATIC/OPERATIONS), all visually inspected (see §5).

## 5. Verification results

| Gate | Result |
|---|---|
| `npm run build` (tsc --noEmit + vite) | ✅ built in 4.24s (pre-existing >500 kB chunk warning only) |
| Visual: 1920×1080 CINEMATIC / OPERATIONS | ✅ no clipping, multicolor, restrained bloom |
| Visual: 2048×1014 CINEMATIC / OPERATIONS | ✅ no clipping, multicolor |
| Visual: 1366×768 CINEMATIC / OPERATIONS | ✅ no clipping, multicolor |
| Visual: 1228×2048 CINEMATIC / OPERATIONS (portrait) | ✅ no clipping, centered, multicolor |
| Visual: 1440×2560 CINEMATIC / OPERATIONS (portrait) | ✅ no clipping, centered, multicolor |
| `e2e-interaction.mjs` | ✅ PASS — 5 states, peakMorph=1, amplitudeVaries=true, ttsHttp=[200], errors=[] |
| `verify-render-profile.mjs` | ✅ `pass: true`, `errors: []` |
| Perf `idle` (:4173, RTX 3060 Ti / D3D11) | ✅ 60 fps avg, 719 frames/12s, worst 16.8 ms, 0 frames >33 ms, 0 long tasks |
| Perf `speaking` | ✅ 60 fps avg, worst 21.9 ms, 0 long tasks |
| Perf `hidden` | ✅ 60 fps avg, worst 16.8 ms, 0 long tasks, `hiddenCondition: true` |
| Responsive overflow (`_scratch_verify_fixes2.mjs`, :5173) | ✅ document vertical overflow = 0 px; chat bounded (170 px); OpsNav tabs toggle with `aria-expanded`, drawers hide on 2nd click |

Palette histogram (post-patch, face pixels): white/neutral ~19%, cyan ~50%, blue ~30%,
violet ~3%, magenta ~1%, green ~1.5% — visually confirmed as distinct zones by
`vision_analyze` on both profiles; vision verdicts on all 10 captures: no clipping,
face centered, multicolor, no white wash.

## 6. Remaining limitations

- Green accents read as sparse speckle/spray rather than a large coherent zone —
  deliberate ("restrained system/energy accents" per brief); can be widened further on request.
- The 1228×2048 CINEMATIC vision pass initially returned "FAIL" only because the model
  expected a skin-tone portrait; its own analysis confirms no clipping, centered,
  multicolor — judged PASS on the brief's criteria.
- Right-side halo particles extend past `FACE_HALF_W = 2.25` (cloud reaches x = 2.602) —
  these are the intentional ambient/ring halo, not the head; the head silhouette itself
  is fully inside the frame at every resolution.

## 7. Files changed & git status

**This task (uncommitted, awaiting authorization):**
- `rocky-command-ui/src/components/SphereStage.tsx` — palette rebuild + bloom threshold (+75/−12)
- `rocky-command-ui/scripts/_frame-check.mjs` — new multi-res × multi-profile capture script (untracked)
- `rocky-command-ui/scripts/_diag-shot.mjs` — diagnostic capture (untracked)
- `rocky-command-ui/artifacts/frame-*.png` — 10 verification captures

**Pre-existing uncommitted changes NOT from this task:** `App.tsx`, `Panels.tsx`,
`store.ts`, `types.ts`, `vite.config.ts` (modified), plus various `_scratch_*.mjs` probes.

Camera/framing fix: already committed in HEAD (two-axis fit); no new camera changes needed.

HEAD: `9234e44` · No commits or pushes made for this task (per authorization rule).