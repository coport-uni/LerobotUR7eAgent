# Stand check, part 2b (offline, no robot): lens height, tilt and roll over
# the mat, the lens position in the base frame from the Hand-E fingertips
# at home, distances to the orange objects, and the board's x/y print scale
# from its homography, plus depth against PnP for several square sizes.
# Objects and fingertips are found automatically, so it works after the
# stand moves. Lifetime: until the C2 calibration replaces it.
#   .venv/bin/python claude_test/measure_stand_view.py <stand_check folder>
import json
import math
import sys

import cv2
import numpy as np
from inspect_robots_ur7e_capx.calibration import make_board

home_tcp_xy = np.array([0.4925, -0.1337])  # controller TCP at home
first_lens_xy = np.array([0.478, -0.615])  # 2026-12-16 first frame
ruler_x_mm, ruler_y_mm = 258 / 7, 188 / 5  # user's ruler, per square
plane_tol_m = 0.006
gripper_min_m = 0.15  # above every test object (cylinder 80 mm)
tip_band_m = 0.015
min_blob_px = 300

folder = sys.argv[1].rstrip("/") + "/"
k = np.array(json.load(open(folder + "summary.json"))["intrinsics"])
depth = np.load(folder + "depth.npz")["depth"]
image = cv2.imread(folder + "color.png")
gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
v, u = np.indices(depth.shape)
cam = np.stack(
    [(u - k[0, 2]) * depth / k[0, 0], (v - k[1, 2]) * depth / k[1, 1], depth],
    -1,
)
valid = (depth > 0.3) & (depth < 1.5)

# Largest plane by RANSAC: the mat (or the table around it).
pts = cam[valid]
rng = np.random.default_rng(0)
best = 0
for _ in range(600):
    a = pts[rng.choice(len(pts), 3, replace=False)]
    n = np.cross(a[1] - a[0], a[2] - a[0])
    if np.linalg.norm(n) < 1e-9:
        continue
    n /= np.linalg.norm(n)
    count = int((abs((pts - a[0]) @ n) < plane_tol_m).sum())
    if count > best:
        best, normal, point = count, n, a[0]
for _ in range(5):
    inl = pts[abs((pts - point) @ normal) < plane_tol_m]
    point = inl.mean(0)
    normal = np.linalg.svd(np.cov((inl - point).T))[0][:, 2]
if normal[1] > 0:
    normal = -normal
height = -(normal @ point)
tilt = math.degrees(math.asin(-normal[2]))
roll = math.degrees(math.atan2(normal[0], -normal[1]))
print(
    f"mat plane: lens {height:.3f} m above it, tilt {tilt:.2f} deg, "
    f"roll {roll:.2f} deg, inliers {best / len(pts):.2f}"
)
x_axis = np.array([1.0, 0, 0]) - normal[0] * normal
x_axis /= np.linalg.norm(x_axis)
rot = np.stack([x_axis, np.cross(normal, x_axis), normal])
world = cam @ rot.T
world[..., 2] += height

# Fingertips: the lowest band of the gripper column above the objects.
column = valid & (abs(u - k[0, 2]) < 120) & (world[..., 2] > gripper_min_m)
z_low = np.percentile(world[column][:, 2], 1)
tips = column & (world[..., 2] < z_low + tip_band_m)
tip = np.median(world[tips], 0)
lens_xy = home_tcp_xy - tip[:2]
moved = (lens_xy[1] - first_lens_xy[1]) * 1000
print(
    f"fingertips: {tips.sum()} px, {1000 * z_low:.0f} mm above the mat; "
    f"lens in base xy {lens_xy.round(3)} (first frame {first_lens_xy}), "
    f"moved y {moved:+.0f} mm"
)
print(f"highest image row with gripper pixels: {v[column].min()}")

orange = (hsv[..., 0] < 15) & (hsv[..., 1] > 160) & (hsv[..., 2] > 110)
count, labels, stats, _ = cv2.connectedComponentsWithStats(
    orange.astype(np.uint8)
)
for label in range(1, count):
    if stats[label, cv2.CC_STAT_AREA] < min_blob_px:
        continue
    blob = (labels == label) & (depth > 0)
    distance = np.median(np.linalg.norm(cam[blob], axis=1))
    top = 1000 * np.percentile(world[blob][:, 2], 95)
    xy = (np.median(world[blob][:, :2], 0) + lens_xy).round(3)
    left, row = stats[label, 0], stats[label, 1]
    print(
        f"orange object at px ({left}, {row}): {distance:.3f} m from the "
        f"lens, top {top:.0f} mm, base xy {xy}"
    )
print(f"image centre ray meets the mat at {height / -normal[2]:.3f} m")

board = make_board(0.038)
detector = cv2.aruco.ArucoDetector(
    cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
)
corners, ids, _ = detector.detectMarkers(gray)
if ids is None or len(ids) < 4:
    print("board: fewer than 4 markers in view; skipped")
    sys.exit(0)
board_ids = list(board.getIds().ravel())
objects = board.getObjPoints()
board_xy = np.concatenate(
    [objects[board_ids.index(int(i))][:, :2] for i in ids.ravel()]
)
image_xy = np.concatenate([c.reshape(-1, 2) for c in corners])
homography, _ = cv2.findHomography(board_xy, image_xy)
scaled = np.linalg.inv(k) @ homography
sx, sy = np.linalg.norm(scaled[:, 0]), np.linalg.norm(scaled[:, 1])
print(
    f"board: {len(ids)} markers, x/y print scale {sx / sy:.4f} from the "
    f"image, {ruler_x_mm / ruler_y_mm:.4f} by ruler"
)
for square in (0.038, 0.0372):
    objects_3d = make_board(square).getObjPoints()
    board_3d = np.concatenate(
        [objects_3d[board_ids.index(int(i))] for i in ids.ravel()]
    ).astype(np.float32)
    _, rvec, tvec = cv2.solvePnP(
        board_3d, image_xy.reshape(-1, 1, 2).astype(np.float32), k, None
    )
    camera_pts = board_3d @ cv2.Rodrigues(rvec)[0].T + tvec.ravel()
    errors = []
    for (cu, cv_), z in zip(image_xy, camera_pts[:, 2], strict=True):
        window = depth[int(cv_) - 3 : int(cv_) + 4, int(cu) - 3 : int(cu) + 4]
        window = window[window > 0]
        if len(window):
            errors.append(np.median(window) / z - 1)
    print(
        f"square {square * 1000:.1f} mm: depth vs PnP median "
        f"{100 * np.median(errors):+.2f} %"
    )
