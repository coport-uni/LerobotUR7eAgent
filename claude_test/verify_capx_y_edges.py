# Purpose: issue #61 (user request 2026-12-18): after widening the CaP-X
# y range to -0.25..+0.05, move the TCP to both y edges (10 mm inside)
# and the centre, and check the RealSense there:
#   * SAM3 still finds the arm end ("robotic hand"), with how much valid
#     depth. Attempt 1 showed that no prompt isolates the Hand-E alone
#     ("gripper" scored 0.0 and took the whole arm or the rails), so the
#     gripper is not located from the camera; FK gives its position;
#   * the mat beside the gripper (-x side, away from the cube) reads at
#     the calibrated height (the far edge is 0.8 m away), and how noisy;
#   * the cube on the mat is found at the same place wherever the arm
#     does not cover it (attempt 1: the arm at y_low hid it).
# Motion: from the CaP-X home, moveL at TCP z 0.15 to above each point,
# down to TCP z 0.05 (fingertips 70 mm above the mat), back up, and home
# at the end; 0.05 m/s. Each target is checked by the IK solver with the
# capx joint bounds and workspace before the robot moves.
#   set -a; . ./.env; set +a
#   .venv/bin/python claude_test/verify_capx_y_edges.py
# ruff: noqa: E501 (claude_test waiver)
import json
import math
import os
import sys
import time

import cv2
import numpy as np

sys.path.insert(0, "claude_test")
import verify_follower as vf  # noqa: E402
from inspect_robots_capx._servers import Sam3Client  # noqa: E402
from inspect_robots_ur7e_capx.embodiment import (  # noqa: E402
    capx_workspace,
    capx_y_m,
    default_capx_home_deg,
    mat_z_m,
)
from inspect_robots_ur7e_capx.ik import Ur7eIk  # noqa: E402
from inspect_robots_ur7e_capx.realsense import RealSenseCamera  # noqa: E402

edge_margin_m = 0.010
point_x_m = 0.52
centre_y_m = -0.10
travel_z_m = 0.15
measure_z_m = 0.05
speed_m_s = 0.05
accel_m_s2 = 0.1
joint_speed_rad_s = 0.3
joint_accel_rad_s2 = 0.5
home_tolerance_deg = 0.05
joint_range_deg = 45.0
# The mat is read beside the gripper on the -x side (the cube is at +x),
# in a square patch, at the calibrated mat height.
mat_offset_x_m = -0.08
mat_patch_px = 15
calibrated_mat_z_m = -0.0115
# Judgement bounds (reported with the raw values).
min_sam3_score = 0.5
max_mat_error_m = 0.005
min_mat_valid = 0.95
max_cube_drift_m = 0.005
# The cube counts as hidden when the arm mask covers this share of the
# cube mask seen with the arm at the centre.
hidden_share = 0.5
arm_prompt = "robotic hand"
cube_prompt = "orange cube"
mask_alpha = 0.45

points = (
    ("centre", point_x_m, centre_y_m),
    ("y_low", point_x_m, capx_y_m[0] + edge_margin_m),
    ("y_high", point_x_m, capx_y_m[1] - edge_margin_m),
)
extrinsics = np.array(
    json.loads(
        (
            vf.repo_dir / "docs/calibration/realsense_camera_to_base.json"
        ).read_text()
    )["camera_to_base"]
)
out_dir = vf.repo_dir / "docs/verification" / f"{vf.today}_capx_y_edges"


def to_base(u, v, z, k):
    cam = np.array(
        [(u - k[0, 2]) * z / k[0, 0], (v - k[1, 2]) * z / k[1, 1], z, 1.0]
    )
    return (extrinsics @ cam)[:3]


def mask_centre(mask, depth, k):
    vs, us = np.nonzero(mask & (depth > 0))
    if not len(us):
        return None
    pts = np.array([to_base(u, v, depth[v, u], k) for u, v in zip(us, vs)])
    return np.median(pts, axis=0)


def segment(client, color, prompt):
    results = client.segment(color, prompt)
    if not results:
        return None
    best = max(results, key=lambda r: r["score"])
    return float(best["score"]), np.asarray(best["mask"], dtype=bool)


def mat_reading(depth, k, x, y):
    inverse = np.linalg.inv(extrinsics)
    cam = inverse @ np.array([x + mat_offset_x_m, y, mat_z_m, 1.0])
    u = int(round(cam[0] * k[0, 0] / cam[2] + k[0, 2]))
    v = int(round(cam[1] * k[1, 1] / cam[2] + k[1, 2]))
    half = mat_patch_px // 2
    patch = depth[v - half : v + half + 1, u - half : u + half + 1]
    valid = patch > 0
    zs = [
        to_base(u + du, v + dv, patch[dv + half, du + half], k)[2]
        for dv in range(-half, half + 1)
        for du in range(-half, half + 1)
        if patch[dv + half, du + half] > 0
    ]
    return {
        "pixel": [u, v],
        "distance_m": round(float(np.median(patch[valid])), 3)
        if valid.any()
        else None,
        "valid": round(float(valid.mean()), 3),
        "z_m": round(float(np.median(zs)), 4) if zs else None,
        "z_std_mm": round(float(np.std(zs)) * 1000, 2) if zs else None,
    }


def overlay(color, masks, mat_px, path):
    shown = cv2.cvtColor(color, cv2.COLOR_RGB2BGR).astype(np.float32)
    for mask, colour in masks:
        if mask is not None:
            shown[mask] = (1 - mask_alpha) * shown[
                mask
            ] + mask_alpha * np.array(colour, np.float32)
    shown = shown.astype(np.uint8)
    half = mat_patch_px // 2
    cv2.rectangle(
        shown,
        (mat_px[0] - half, mat_px[1] - half),
        (mat_px[0] + half, mat_px[1] + half),
        (0, 255, 255),
        2,
    )
    cv2.imwrite(str(path), shown)


def describe(found, depth, k):
    if found is None:
        return None
    score, mask = found
    centre = mask_centre(mask, depth, k)
    return {
        "score": round(score, 3),
        "pixels": int(mask.sum()),
        "valid_depth": round(float((depth[mask] > 0).mean()), 3),
        "base_m": None if centre is None else np.round(centre, 4).tolist(),
    }


def main():
    out_dir.mkdir(parents=True, exist_ok=True)
    sam3 = Sam3Client(
        os.environ.get("CAPX_SAM3_URL", f"http://{os.environ['IP']}:17042")
    )
    home_deg = np.array([float(v) for v in default_capx_home_deg.split(",")])
    ik = Ur7eIk(
        home_deg - joint_range_deg, home_deg + joint_range_deg, capx_workspace()
    )
    robot = vf.make_robot_from_config(vf.make_config())
    robot.connect()
    camera = RealSenseCamera()
    camera.connect()
    ev = vf.Evidence("capx_y_edges")
    lines, rows, masks = [], [], {}

    def log(text):
        lines.append(text)
        print(text, flush=True)

    try:
        driver = robot.driver
        start = np.degrees(driver.joints())
        off = float(np.abs(start - home_deg).max())
        log(
            f"start joints {np.round(start, 3).tolist()} (off home {off:.4f} deg)"
        )
        if off > home_tolerance_deg:
            raise SystemExit("not at the CaP-X home; nothing moved")
        home_pose = list(driver.tcp_pose())
        rotvec = home_pose[3:]
        rotation = cv2.Rodrigues(np.array(rotvec))[0]
        for name, x, y in points:
            for z in (travel_z_m, measure_z_m):
                target = np.eye(4)
                target[:3, :3] = rotation
                target[:3, 3] = (x, y, z)
                ik.solve(target, home_deg)  # raises IkError when refused
        log("all targets accepted by the IK solver with the capx bounds")
        for name, x, y in points:
            driver.move_l([x, y, travel_z_m, *rotvec], speed_m_s, accel_m_s2)
            driver.move_l([x, y, measure_z_m, *rotvec], speed_m_s, accel_m_s2)
            time.sleep(vf.settle_s)
            tcp = np.array(driver.tcp_pose()[:3])
            ev.save(name, robot.get_observation())
            frame = camera.read()
            color, depth = frame.color, frame.depth_m()
            k = camera.intrinsics.copy()
            cv2.imwrite(
                str(out_dir / f"{name}_realsense.jpg"),
                cv2.cvtColor(color, cv2.COLOR_RGB2BGR),
            )
            np.savez_compressed(out_dir / f"{name}_depth.npz", depth=depth, K=k)
            arm = segment(sam3, color, arm_prompt)
            cube = segment(sam3, color, cube_prompt)
            masks[name] = (arm[1] if arm else None, cube[1] if cube else None)
            row = {
                "point": name,
                "tcp_m": np.round(tcp, 4).tolist(),
                "arm": describe(arm, depth, k),
                "cube": describe(cube, depth, k),
                "mat": mat_reading(depth, k, x, y),
            }
            overlay(
                color,
                [
                    (masks[name][0], (255, 0, 255)),
                    (masks[name][1], (0, 255, 0)),
                ],
                row["mat"]["pixel"],
                out_dir / f"{name}_overlay.jpg",
            )
            log(json.dumps(row))
            rows.append(row)
            driver.move_l([x, y, travel_z_m, *rotvec], speed_m_s, accel_m_s2)
        driver.move_l(home_pose, speed_m_s, accel_m_s2)
        driver.move_j(
            [math.radians(a) for a in home_deg],
            joint_speed_rad_s,
            joint_accel_rad_s2,
        )
        end = np.degrees(driver.joints())
        log(f"home again, error {float(np.abs(end - home_deg).max()):.4f} deg")
        ev.save("home_end", robot.get_observation())
    finally:
        camera.disconnect()
        robot.disconnect()

    checks = {}
    checks["arm_found"] = all(
        r["arm"] and r["arm"]["score"] >= min_sam3_score for r in rows
    )
    checks["mat_height"] = all(
        r["mat"]["z_m"] is not None
        and abs(r["mat"]["z_m"] - calibrated_mat_z_m) <= max_mat_error_m
        for r in rows
    )
    checks["mat_valid"] = all(r["mat"]["valid"] >= min_mat_valid for r in rows)
    reference = masks["centre"][1]
    visible = []
    for r in rows:
        arm_mask = masks[r["point"]][0]
        covered = 0.0
        if reference is not None and arm_mask is not None:
            covered = float((arm_mask & reference).sum() / reference.sum())
        r["cube_covered_by_arm"] = round(covered, 3)
        if covered < hidden_share:
            visible.append(r)
    checks["cube_found_where_visible"] = bool(visible) and all(
        r["cube"] and r["cube"]["score"] >= min_sam3_score for r in visible
    )
    cubes = np.array(
        [
            r["cube"]["base_m"]
            for r in visible
            if r["cube"] and r["cube"]["base_m"]
        ]
    )
    cube_drift = (
        float(np.linalg.norm(cubes - cubes.mean(axis=0), axis=1).max())
        if len(cubes)
        else math.inf
    )
    checks["cube_still"] = cube_drift <= max_cube_drift_m
    hidden = [r["point"] for r in rows if r not in visible]
    log(
        f"cube visible at {[r['point'] for r in visible]}, hidden by the arm at {hidden}"
    )
    log(f"cube drift between visible positions {cube_drift * 1000:.1f} mm")
    for r in rows:
        m = r["mat"]
        log(
            f"{r['point']}: mat {m['distance_m']} m away, z {m['z_m']} m "
            f"(calibration {calibrated_mat_z_m}), std {m['z_std_mm']} mm, "
            f"cube covered {r['cube_covered_by_arm']}"
        )
    log(f"checks {checks}")
    log(f"RESULT: {'PASS' if all(checks.values()) else 'FAIL'}")
    summary = {
        "rows": rows,
        "cube_drift_mm": round(cube_drift * 1000, 1),
        "checks": checks,
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    (out_dir / "console.txt").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
