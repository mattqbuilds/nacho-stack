// Diagnostic surface for scripts/verify-rocky-render.mjs.
// Dev-only instrumentation consumed by the Playwright harness; safe to
// keep — it costs nothing in production beyond one object write per frame.
declare global {
  interface Window {
    __ROCKY_RENDER_READY__?: boolean;
    __ROCKY_RENDER__?: {
      frames: number;
      morph: number;
      amplitude: number;
      particleCount: number;
      faceDataLoaded: boolean;
      calls: number;
      points: number;
    };
    __ROCKY_EVENTS__?: string[];
  }
}

export {};