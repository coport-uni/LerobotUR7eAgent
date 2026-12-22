# Purpose: issue #68, offline: re-segment the saved RealSense frames of two rim-probe setups with SAM3 and draw the bottle's depth points in a y-z slice through its centre, to see which surfaces the top-band estimate uses. Lifetime: until the Task 32 rim-stop cause is settled.
#   .venv/bin/python claude_test/plot_capx_bottle_depth_slice.py OUT.jpg
# ruff: noqa: E501 (claude_test waiver)
import sys

import cv2
import numpy as np

sys.path.insert(0, "claude_test")
import verify_capx_bottle as b

sam3 = b.make_sam3()
root = b.repo_dir / "docs/verification/2026-12-22_capx_bottle_rim_probe"
W, H, s = 500, 500, 5000  # px per m
canvas = np.full((H, W, 3), 255, np.uint8)
colors = {"b_as_left": (0, 0, 255), "b_straight": (255, 0, 0)}
info = {}
for setup, col in colors.items():
    img = cv2.imread(str(root / setup / "before_realsense.jpg"))
    d = np.load(root / setup / "depth_before.npz")
    res = [
        r
        for r in sam3.segment(
            cv2.cvtColor(img, cv2.COLOR_BGR2RGB), b.bottle_prompt
        )
        if r["score"] >= b.min_score
    ]
    m = np.asarray(max(res, key=lambda r: r["score"])["mask"], bool)
    p = b.base_points(m, d["depth"], d["K"])
    top = b.top_of(p)
    cy = top["centre_m"][1]
    band = p[
        np.abs(p[:, 0] - top["centre_m"][0]) < 0.006
    ]  # slice through the centre in x
    for _, y, z in band:
        u = int(W / 2 + (y - cy) * s)
        v = int(H - (z - 0.02) * s)
        if 0 <= u < W and 0 <= v < H:
            cv2.circle(canvas, (u, v), 1, col, -1)
    info[setup] = (top, len(p), float(np.percentile(p[:, 2], 99.5)))
    print(setup, top, "points", len(p), "z p99.5", round(info[setup][2], 4))
for z in (0.04, 0.06, 0.08, 0.09, 0.10):
    v = int(H - (z - 0.02) * s)
    cv2.line(canvas, (0, v), (W, v), (200, 200, 200), 1)
    cv2.putText(canvas, f"z {z}", (5, v - 2), 0, 0.4, (100, 100, 100), 1)
cv2.putText(
    canvas,
    "red: b_as_left  blue: b_straight  (y rel. to each top centre; camera on the left)",
    (5, 15),
    0,
    0.35,
    (0, 0, 0),
    1,
)
cv2.imwrite(sys.argv[1], canvas)
