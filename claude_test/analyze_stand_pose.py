# Stand check, part 2 (offline, no robot): camera height, tilt, roll and the
# gripper / cylinder positions from one check_stand_setup.py folder. Tilt is
# computed three ways (depth plane, ChArUco PnP, table-line vanishing points).
# Lifetime: until the C2 calibration replaces it.
#   .venv/bin/python claude_test/analyze_stand_pose.py <stand_check folder>
import json
import math
import sys

import cv2
import numpy as np
from inspect_robots_ur7e_capx.calibration import make_board

D = sys.argv[1].rstrip("/") + "/"
s = json.load(open(D + "summary.json"))
K = np.array(s["intrinsics"])
d = np.load(D + "depth.npz")["depth"]
img = cv2.imread(D + "color.png")
v, u = np.indices(d.shape)
m = (d > 0.3) & (d < 1.5)
P = np.stack([(u - K[0, 2]) * d / K[0, 0], (v - K[1, 2]) * d / K[1, 1], d], -1)
pts = P[m]
rng = np.random.default_rng(0)
best = 0
for _ in range(500):
    a = pts[rng.choice(len(pts), 3, False)]
    n = np.cross(a[1] - a[0], a[2] - a[0])
    line = np.linalg.norm(n)
    if line < 1e-6:
        continue
    n /= line
    c = n @ a[0]
    k = (abs(pts @ n - c) < 0.006).sum()
    if k > best:
        best, bn, bc = k, n, c
for _ in range(5):
    q = pts[abs(pts @ bn - bc) < 0.008]
    c0 = q.mean(0)
    bn = np.linalg.svd(np.cov((q - c0).T))[0][:, 2]
    bc = bn @ c0
if bn[1] > 0:
    bn, bc = -bn, -bc  # up normal (camera y down)
H = -bc
print(
    "DEPTH plane: inlier",
    best / len(pts),
    "height",
    H,
    "tilt down",
    math.degrees(math.asin(-bn[2])),
    "roll",
    math.degrees(math.atan2(bn[0], -bn[1])),
)


def rep(n, height_m, tag):
    up = n
    ax = np.array([0, 0, 1.0])
    t = math.degrees(math.asin(-(ax @ up)))
    r = height_m / (-(ax @ up))
    print(tag, "height %.3f tilt %.2f axis->table %.3f" % (height_m, t, r))


rep(bn, H, "depth")
b = make_board(0.038)
g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
_, _, c, i = cv2.aruco.CharucoDetector(b).detectBoard(g)
print("markers", len(i))
if len(i) >= 4:
    ob = b.getObjPoints()
    ids = list(b.getIds().ravel())
    o = np.concatenate([ob[ids.index(int(j))] for j in i.ravel()]).astype(
        np.float32
    )
    im = np.concatenate([q.reshape(-1, 2) for q in c]).reshape(-1, 1, 2)
    ok, r, t = cv2.solvePnP(o, im, K, None)
    R = cv2.Rodrigues(r)[0]
    R_b = n = R[:, 2]
    n = n if n[1] < 0 else -n
    Hb = -(n @ t.ravel())
    rep(n, Hb, "board PnP")
    pr = cv2.projectPoints(o, r, t, K, None)[0]
    print("reproj", np.linalg.norm(pr - im, axis=2).mean())
    e = [
        (d[int(y) - 3 : int(y) + 4, int(x) - 3 : int(x) + 4])
        for x, y in im.reshape(-1, 2)
    ]
    cp = o.reshape(-1, 3) @ R.T + t.ravel()
    e = [
        np.median(w[w > 0]) / z - 1
        for w, z in zip(e, cp[:, 2])
        if (w > 0).any()
    ]
    print("depth vs pnp % median", 100 * np.median(e), "n", len(e))
# table frame: z up, x = image right projected on the table refined by slot lines  # noqa: E501
up = bn
x = np.array([1, 0, 0]) - up[0] * up
x /= np.linalg.norm(x)
y = np.cross(up, x)
R = np.stack([x, y, up])
W = P @ R.T
W[..., 2] += H
# slot direction via long lines back-projected to the plane
L = cv2.createLineSegmentDetector().detect(g)[0].reshape(-1, 4)
ang = []
for x1, y1, x2, y2 in L:
    if math.hypot(x2 - x1, y2 - y1) < 120:
        continue
    r = []
    for a, bb in ((x1, y1), (x2, y2)):
        ray = R @ np.array(
            [(a - K[0, 2]) / K[0, 0], (bb - K[1, 2]) / K[1, 1], 1]
        )
        r.append(ray[:2] * (-H / ray[2]))
    A = math.degrees(math.atan2(*(r[1] - r[0])[::-1]))
    A = (A + 90) % 180 - 90
    if abs(A) < 20:
        ang.append(A)
yaw = np.median(ang)
print("slot yaw rel camera", yaw, "n", len(ang), np.std(ang))
a = math.radians(yaw)
Rz = np.array(
    [[math.cos(a), math.sin(a), 0], [-math.sin(a), math.cos(a), 0], [0, 0, 1]]
)
W = W @ Rz.T
hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
o = (hsv[..., 0] < 15) & (hsv[..., 1] > 180) & (hsv[..., 2] > 120) & (d > 0)
o[:140] = 0
o[220:] = 0
Q = W[o]
hh, ww = np.where(
    (hsv[..., 0] < 15) & (hsv[..., 1] > 180) & (hsv[..., 2] > 120)
)
s_ = (hh > 140) & (hh < 220)
# The search window fits the first frame only; after the stand or the
# objects move, use measure_stand_view.py instead.
if len(Q) and s_.any():
    print(
        "cylinder n",
        len(Q),
        "median",
        np.median(Q, 0),
        "zmax",
        np.percentile(Q[:, 2], 98),
    )
    print(
        "cyl px u", ww[s_].min(), ww[s_].max(), "v", hh[s_].min(), hh[s_].max()
    )
else:
    print("cylinder not found in the first-frame window")
for lo, hi in ((0, 40), (40, 70), (72, 105)):
    z = np.zeros_like(m)
    z[lo:hi, 325:395] = 1
    q = W[z & m & (g < 90)]
    q = q[q[:, 2] > 0.06]
    if len(q):
        print(
            "grip rows",
            lo,
            hi,
            "n",
            len(q),
            "median",
            np.median(q, 0).round(4),
            "zmin/max",
            q[:, 2].min().round(3),
            q[:, 2].max().round(3),
        )

off = np.array([0.4918, -0.1334])
print("camera pos in slot frame = (0,0,%.3f)" % H)
# fingertip: lowest dark part of the gripper, rows 72-108
z = np.zeros_like(m)
z[60:110, 340:378] = 1
hist = []
for r in range(0, 112, 8):
    z = np.zeros_like(m)
    z[r : r + 8, 318:398] = 1
    q = W[z & m]
    q = q[(q[:, 2] > 0.08) & (q[:, 2] < 0.5)]
    if len(q) > 20:
        hist.append((r, len(q), *np.median(q, 0).round(3)))
for h_ in hist:
    print(h_)
bad = d <= 0
zz = W[..., 2]
far = m & (zz < -0.03) | (d >= 1.5)
tb = np.zeros_like(m)
tb[110:] = 1
print(
    "rows>=110: hole %.1f%% false-far %.1f%%"
    % (100 * bad[tb].mean(), 100 * far[tb].mean())
)
t = abs(zz) < 0.1
t &= m & tb
print(
    "table residual mm std",
    1000 * np.std(zz[t]),
    "p5/p95",
    np.percentile(zz[t], [5, 95]) * 1000,
)
print("--- image-only orientation")
Ki = np.linalg.inv(K)


def vp(lines):
    normals = []
    for x1, y1, x2, y2 in lines:
        n = np.cross(Ki @ [x1, y1, 1], Ki @ [x2, y2, 1])
        normals.append(n / np.linalg.norm(n) * math.hypot(x2 - x1, y2 - y1))
    normals = np.array(normals)
    dv = np.linalg.svd(normals)[2][-1]
    for _ in range(10):
        r_ = abs(normals @ dv) / np.linalg.norm(normals, axis=1)
        k = r_ <= np.percentile(r_, 70)
        dv = np.linalg.svd(normals[k])[2][-1]
    return dv, k.sum()


hor = [
    line
    for line in L
    if math.hypot(line[2] - line[0], line[3] - line[1]) > 120
    and abs(
        math.degrees(
            math.atan((line[3] - line[1]) / (line[2] - line[0] + 1e-9))
        )
    )
    < 8
]
sid = [
    line
    for line in L
    if math.hypot(line[2] - line[0], line[3] - line[1]) > 60
    and abs(
        math.degrees(math.atan2(abs(line[3] - line[1]), abs(line[2] - line[0])))
    )
    > 50
    and not (325 < line[0] < 395)
]
dx, nx = vp(hor)
dy, ny = vp(sid)
dx *= np.sign(dx[0])
dy *= np.sign(dy[2])
print("n", nx, ny, "angle between", math.degrees(math.acos(dx @ dy)))
for tag, n in (
    ("vp", np.cross(dx, dy)),
    ("depth", bn),
    ("board", R_b if "R_b" in dir() else bn),
):
    n = n / np.linalg.norm(n)
    n = n if n[1] < 0 else -n
    print(
        tag,
        "tilt %.2f roll %.2f"
        % (
            math.degrees(math.asin(-n[2])),
            math.degrees(math.atan2(n[0], -n[1])),
        ),
    )
print("yaw of axis vs table +y from vp", math.degrees(math.asin(dx[2])))
cz = d[o]
print(
    "cylinder camera z",
    np.median(cz),
    "range",
    np.median(np.linalg.norm(P[o], axis=1)),
)
zt = np.zeros_like(m)
zt[60:112, 340:378] = 1
sel = zt & (g < 70) & (abs(W[..., 1] - 0.472) < 0.03)
rows = np.where(sel)[0]
if rows.size:
    print(
        "finger bottom row",
        rows.max(),
        "W",
        np.median(W[(sel) & (v >= rows.max() - 3)], 0),
    )
else:
    print("fingers not found in the first-frame window")
