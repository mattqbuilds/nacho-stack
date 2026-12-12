#!/usr/bin/env python3
"""Phase 5 metric: compare measured capture masks against expected projections.

Renders an expected intensity image from FACE_POS (brightness-weighted,
point-spread kernel), thresholds it, and computes IoU / centroid / coverage
stats against the actual Playwright canvas capture. Also writes side-by-side
overlay images for human inspection.
"""
import re
import numpy as np
from PIL import Image, ImageDraw

ROOT = r"C:\AI\nacho-stack\rocky-command-ui"
OUT = ROOT + r"\artifacts"

src = open(ROOT + r"\src\faceData.ts", encoding="utf-8").read()
def parse(name, dim):
    m = re.search(r"export const " + name + r"[^=]*=\s*\[(.*?)\];", src, re.S)
    nums = np.array([float(v) for v in re.findall(r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?", m.group(1))])
    return nums.reshape(-1, dim)

pos = parse("FACE_POS", 3)
bright = parse("FACE_BRIGHT", 1).ravel()
color = parse("FACE_COLOR", 3)
size = parse("FACE_SIZE", 1).ravel()

W, H = 1180, 676
aspect = W / H
TAN25 = np.tan(np.radians(25.0))

def project(p):
    d = 3.2 - p[:, 2]
    hh = d * TAN25
    hw = hh * aspect
    u = (0.5 + p[:, 0] / (2 * hw)) * W
    v = (0.5 - p[:, 1] / (2 * hh)) * H
    return u, v

def expected_image(u, v, weights, spread_px):
    img = np.zeros((H, W), np.float32)
    x0 = np.clip(u.astype(int) - spread_px, 0, W - 1)
    x1 = np.clip(u.astype(int) + spread_px, 0, W - 1)
    y0 = np.clip(v.astype(int) - spread_px, 0, H - 1)
    y1 = np.clip(v.astype(int) + spread_px, 0, H - 1)
    for a, b, c, d2, w in zip(x0, x1, y0, y1, weights):
        img[c:d2 + 1, a:b + 1] += w
    return np.clip(img, 0, 1)

def measured_mask(path, thresh=40):
    im = np.asarray(Image.open(path).convert("L"), dtype=np.float32)
    m = im > thresh
    m[H - 40:, :] = False  # HUD strip
    return m, im

def iou(a, b):
    inter = (a & b).sum()
    union = (a | b).sum()
    return float(inter) / max(1, int(union))

def dilate(mask, r):
    out = mask.copy()
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if dx * dx + dy * dy <= r * r:
                out |= np.roll(np.roll(mask, dy, 0), dx, 1)
    return out

# ---------- FACE ----------
fu, fv = project(pos)
# gl_PointSize = aFaceSize * dpr * 14 / dist ; dist~3.2, dpr=1 -> ~4.4*size px, /2 radius
spread = int(np.ceil(np.mean(size) * 14.0 / 3.2 / 2)) + 2  # ~ +2px glow
weights = np.clip(bright * (0.55 + bright * 0.8) * 0.5, 0, 1)
exp_face = expected_image(fu, fv, weights, spread)
exp_mask = exp_face > 0.25

meas_face, img_face = measured_mask(OUT + r"\face-canvas.png")
meas_sphere, img_sphere = measured_mask(OUT + r"\sphere-canvas.png")

# sphere expected for reference
th = np.linspace(0, 2 * np.pi, 2000)
rr = 1.0 + np.random.default_rng(7).normal(0, 0.035, th.size)
sph = np.stack([np.cos(th) * rr, np.sin(th) * rr, np.zeros(th.size)], 1)
su, sv = project(sph)
exp_sphere = expected_image(su, sv, np.full(th.size, 0.6), 5)
exp_sphere_mask = exp_sphere > 0.25

print("== FACE ==")
print("expected mask px:", int(exp_mask.sum()), "measured mask px:", int(meas_face.sum()))
print("IoU(face expected, face measured):", round(iou(exp_mask, meas_face), 4))
print("IoU(sphere expected, face measured):", round(iou(exp_sphere_mask, meas_face), 4))
print("IoU(face expected, sphere measured):", round(iou(exp_mask, meas_sphere), 4))
ey, ex = np.nonzero(exp_mask); my, mx = np.nonzero(meas_face)
print("expected centroid frac: (%.3f, %.3f)  measured: (%.3f, %.3f)" % (
    ex.mean() / W, ey.mean() / H, mx.mean() / W, my.mean() / H))
print("expected bbox px: x[%d,%d] y[%d,%d]" % (ex.min(), ex.max(), ey.min(), ey.max()))
print("measured bbox px: x[%d,%d] y[%d,%d]" % (mx.min(), mx.max(), my.min(), my.max()))
# coverage: fraction of expected mask covered by measurement, and vice versa
print("expected covered by measured: %.3f" % ((exp_mask & meas_face).sum() / exp_mask.sum()))
print("measured explained by expected: %.3f" % ((exp_mask & meas_face).sum() / meas_face.sum()))

# ---------- overlays ----------
def overlay(img, mask, path, color=(255, 60, 60)):
    rgb = np.stack([img] * 3, -1).astype(np.uint8)
    rgb[mask] = (0.4 * rgb[mask] + 0.6 * np.array(color)).astype(np.uint8)
    Image.fromarray(rgb).save(path)

overlay(img_face, meas_face & ~exp_mask, OUT + r"\face-measured-not-expected.png")
overlay(img_face, exp_mask & ~meas_face, OUT + r"\face-expected-not-measured.png")

# side-by-side: expected projection render vs actual capture
side = np.concatenate([
    (exp_face * 255).astype(np.uint8),
    np.full((H, 8), 255, np.uint8),
    img_face.astype(np.uint8),
], axis=1)
Image.fromarray(side).save(OUT + r"\face-expected-vs-actual.png")

# also dump the raw expected projection as a standalone PNG
Image.fromarray((exp_face * 255).astype(np.uint8)).save(OUT + r"\face-expected-projection.png")
print("\nwrote overlays to", OUT)