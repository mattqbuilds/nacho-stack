#!/usr/bin/env python3
"""Phase 6: verify jaw animation = expected displacement from FACE_JAW data.

Projects FACE_POS through the render camera, computes per-particle expected
pixel drop at uAmp=1 (jaw = uAmp*aJaw*m; faceP.y -= jaw*0.17), aggregates to a
grid, then block-matches the amp0 vs amp1 captures (Gaussian-blurred, NCC) and
compares measured vs expected displacement per block.
"""
import re
import numpy as np
from PIL import Image, ImageFilter

ROOT = r"C:\AI\nacho-stack\rocky-command-ui"
OUT = ROOT + r"\artifacts"
W, H = 1180, 676
HUD = H - 40  # exclude debug HUD strip
aspect = W / H
TAN25 = np.tan(np.radians(25.0))

src = open(ROOT + r"\src\faceData.ts", encoding="utf-8").read()
def parse(name, dim):
    m = re.search(r"export const " + name + r"[^=]*=\s*\[(.*?)\];", src, re.S)
    nums = np.array([float(v) for v in re.findall(r"-?\d+(?:\.\d+)?(?:[eE][-+\d]+)?", m.group(1))])
    return nums.reshape(-1, dim)

pos = parse("FACE_POS", 3)
bright = parse("FACE_BRIGHT", 1).ravel()
jaw = parse("FACE_JAW", 1).ravel()

def project(p):
    d = 3.2 - p[:, 2]
    hh = d * TAN25
    hw = hh * aspect
    u = (0.5 + p[:, 0] / (2 * hw)) * W
    v = (0.5 - p[:, 1] / (2 * hh)) * H
    return u, v, hh

u, v, hh = project(pos)
keep = (v >= 0) & (v <= HUD)
# expected drop in px at uAmp=1, m=1: dy = aJaw * 0.17 / (2*hh) * H
dy_px = jaw * 0.17 / (2 * hh) * H

# ---- expected displacement grid (24px cells, brightness-weighted mean dy) ----
CELL = 24
gx, gy = W // CELL, (HUD) // CELL
exp_sum = np.zeros((gy, gx), np.float64)
exp_cnt = np.zeros((gy, gx), np.float64)
cu = np.clip(u[keep].astype(int) // CELL, 0, gx - 1)
cv = np.clip(v[keep].astype(int) // CELL, 0, gy - 1)
wts = bright[keep]
np.add.at(exp_sum, (cv, cu), dy_px[keep] * wts)
np.add.at(exp_cnt, (cv, cu), wts)
exp_dy = np.where(exp_cnt > 0, exp_sum / np.maximum(exp_cnt, 1e-9), np.nan)

# ---- measured displacement: block NCC on blurred captures ----
def load(p):
    im = Image.open(OUT + "\\" + p).convert("L")
    return np.asarray(im.filter(ImageFilter.GaussianBlur(3)), dtype=np.float32)[:HUD]

f0 = load("face-canvas.png")    # amp 0
f9 = load("speaking-canvas.png") # amp 0.9
f1 = load("amp1-canvas.png")    # amp 1

BLK = 48
def best_shift(a, b, lo=-12, hi=48):
    """shift s.t. b shifted UP by s matches a => content moved DOWN by s."""
    best = (0, -2.0)
    for s in range(lo, hi + 1):
        if s >= 0:
            x1 = a[: a.shape[0] - s] if s else a
            x2 = b[s:]
        else:
            x1 = a[-s:]
            x2 = b[: b.shape[0] + s]
        x1 = x1.ravel(); x2 = x2.ravel()
        x1 = x1 - x1.mean(); x2 = x2 - x2.mean()
        den = np.sqrt((x1 * x1).sum() * (x2 * x2).sum())
        c = float((x1 * x2).sum() / den) if den > 1e-6 else -2.0
        if c > best[1]:
            best = (s, c)
    return best

meas = {}
for name, img in [("amp0.9", f9), ("amp1.0", f1)]:
    grid = {}
    for by in range(0, HUD - BLK, BLK):
        for bx in range(0, W - BLK, BLK):
            a = f0[by:by + BLK, bx:bx + BLK]
            b = img[by:by + BLK, bx:bx + BLK]
            if a.mean() < 6:  # empty block
                continue
            s, c = best_shift(a, b)
            if c > 0.3:
                grid[(by, bx)] = (s, c)
    meas[name] = grid
    print("%s: %d matchable blocks" % (name, len(grid)))

# ---- compare expected vs measured ----
def cell_of(by, bx):
    return int((by + BLK // 2) // CELL), int((bx + BLK // 2) // CELL)

for name in ("amp0.9", "amp1.0"):
    grid = meas[name]
    pairs = []
    for (by, bx), (s, c) in grid.items():
        cy, cx = cell_of(by, bx)
        e = exp_dy[cy, cx]
        if not np.isnan(e):
            pairs.append((e, s, c))
    e_arr = np.array([p[0] for p in pairs]); s_arr = np.array([p[1] for p in pairs], float)
    r = np.corrcoef(e_arr, s_arr)[0, 1] if len(pairs) > 3 else float("nan")
    print("\n== %s vs expected ==" % name)
    print("blocks with expectation: %d   corr(expected_dy, measured_shift) = %.3f" % (len(pairs), r))
    # stratify by expected magnitude
    for lo, hi, lbl in [(0, 4, "expected ~0-4px (lip/upper face)"),
                        (4, 15, "expected 4-15px (mid jaw)"),
                        (15, 60, "expected 15-60px (chin/neck)")]:
        sel = (e_arr >= lo) & (e_arr < hi)
        if sel.sum():
            print("  %-34s n=%3d  mean measured shift %+.1f px (mean expected %.1f)" %
                  (lbl, sel.sum(), s_arr[sel].mean(), e_arr[sel].mean()))
        else:
            print("  %-34s n=  0" % lbl)

# where is the big expected motion?
big = np.argwhere(np.nan_to_num(exp_dy) > 15)
if len(big):
    print("\nexpected >15px cells: %d, v-range y[%d,%d] px, u-range x[%d,%d] px" %
          (len(big), (big[:, 0] * CELL).min(), (big[:, 0] * CELL).max(),
           (big[:, 1] * CELL).min(), (big[:, 1] * CELL).max()))
lip = np.argwhere((np.nan_to_num(exp_dy) > 0.5) & (np.nan_to_num(exp_dy) <= 6))
if len(lip):
    print("expected 0.5-6px cells: %d, v-range y[%d,%d]" % (len(lip), (lip[:, 0] * CELL).min(), (lip[:, 0] * CELL).max()))