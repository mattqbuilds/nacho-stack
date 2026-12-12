#!/usr/bin/env python3
"""Phase 7 regression extras: mid-to-face IoU and face-to-speaking IoU.

Reuses the phase5 projection (FACE_POS -> screen) to build the expected face
mask, then compares measured masks of mid-canvas.png and speaking-canvas.png
against it / each other. Baselines: mid-to-face ~0.748, face-to-speaking ~0.982.
"""
import re
import numpy as np
from PIL import Image

ROOT = r"C:\AI\nacho-stack\rocky-command-ui"
OUT = ROOT + r"\artifacts"
W, H = 1180, 676
aspect = W / H
TAN25 = np.tan(np.radians(25.0))

src = open(ROOT + r"\src\faceData.ts", encoding="utf-8").read()
def parse(name, dim):
    m = re.search(r"export const " + name + r"[^=]*=\s*\[(.*?)\];", src, re.S)
    nums = np.array([float(v) for v in re.findall(r"-?\d+(?:\.\d+)?(?:[eE][-+\d]+)?", m.group(1))])
    return nums.reshape(-1, dim)

pos = parse("FACE_POS", 3)
bright = parse("FACE_BRIGHT", 1).ravel()
size = parse("FACE_SIZE", 1).ravel()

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

fu, fv = project(pos)
spread = int(np.ceil(np.mean(size) * 14.0 / 3.2 / 2)) + 2
weights = np.clip(bright * (0.55 + bright * 0.8) * 0.5, 0, 1)
exp_mask = expected_image(fu, fv, weights, spread) > 0.25

def measured(path, thresh=40):
    im = np.asarray(Image.open(OUT + "\\" + path).convert("L"), dtype=np.float32)
    m = im > thresh
    m[H - 40:, :] = False
    return m

def iou(a, b):
    return float((a & b).sum()) / max(1, int((a | b).sum()))

sphere = measured("sphere-canvas.png")
mid = measured("mid-canvas.png")
face = measured("face-canvas.png")
speak = measured("speaking-canvas.png")

# Morph-progression IoUs (measured-vs-measured), matching the acceptance report's
# baseline definitions exactly: sphere->mid 0.316, mid->face 0.748, face->speaking 0.982.
print("IoU(sphere meas, mid meas):         %.4f   (baseline sphere->mid      ~0.316)" % iou(sphere, mid))
print("IoU(mid meas, face meas):           %.4f   (baseline mid->face        ~0.748)" % iou(mid, face))
print("IoU(face meas, speaking meas):      %.4f   (baseline face->speaking   ~0.982)" % iou(face, speak))
# Fidelity cross-check (same method as phase5_metrics.py): expected face projection vs measured.
print("IoU(face expected, face meas):      %.4f   (baseline face fidelity    ~0.8514)" % iou(exp_mask, face))
print("mask px: sphere=%d mid=%d face=%d speaking=%d expected=%d"
      % (sphere.sum(), mid.sum(), face.sum(), speak.sum(), exp_mask.sum()))