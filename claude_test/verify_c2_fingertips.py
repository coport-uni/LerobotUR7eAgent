# Purpose: spec C2 contact check without contact (issue #46, user choice
# 2026-12-17). The CaP-X box floor (TCP z 0.05 m) keeps the tool off the
# mat, so instead of touching points the robot holds the closed Hand-E at
# six points inside the box and the RealSense finds the fingertips:
# depth -> camera points -> base frame with docs/calibration/
# realsense_camera_to_base.json, the Hand-E blob above the mat, its lowest
# 6 mm slice. That slice's centre and lowest height are compared with the
# FK fingertip end (controller TCP 180 mm, fingertip 160 mm from the
# flange, so 20 mm above the TCP along the tool axis). The camera sees
# the fingers from the -y side at about 45 deg, so the visible slice sits
# a few mm towards -y of the finger centre; per-axis errors are reported.
# The mat plane is fitted in the base frame as well (expected z -0.016 m).
# ROBOT MOVES (operator present, e-stop in reach), board holder removed.
#   .venv/bin/python claude_test/verify_c2_fingertips.py
# ruff: noqa: E501 (claude_test waiver)
import datetime
import json
import math
import time
from pathlib import Path

import cv2
import numpy as np
from inspect_robots import Action, Scene
from inspect_robots.errors import SafetyAbort
from inspect_robots.guard import ClampGuard, DeltaLimitGuard, GuardChain
from inspect_robots_ur7e_capx.embodiment import (
    Ur7eCapxEmbodiment,
    default_capx_home_deg,
    load_extrinsics,
)
from inspect_robots_ur7e_capx.ik import Ur7eIk, tcp_pose
from inspect_robots_ur7e_capx.ik_server import joint_bounds

extrinsics_file = "docs/calibration/realsense_camera_to_base.json"
home_q = np.array([float(v) for v in default_capx_home_deg.split(",")])
range_deg = 45.0
max_step_deg = 0.09 * 2 * range_deg / 20.0
settle_s = 2.0
depth_frames = 10
tip_from_tcp_m = 0.020
# Six TCP points inside the CaP-X box, home orientation.
targets_m = (
    (0.44, -0.17, 0.08),
    (0.60, -0.17, 0.08),
    (0.44, -0.03, 0.08),
    (0.60, -0.03, 0.08),
    (0.52, -0.10, 0.06),
    (0.52, -0.10, 0.12),
)
search_radius_m = 0.09  # around the FK tip, wide enough for a 20+ mm error
above_mat_m = 0.012
slice_m = 0.006
mat_expected_z = -0.016
spec_mean_mm = 5.0


def base_points(depth_m, k, cam_to_base):
    v, u = np.nonzero(depth_m > 0)
    z = depth_m[v, u]
    x = (u - k[0, 2]) * z / k[0, 0]
    y = (v - k[1, 2]) * z / k[1, 1]
    cam = np.stack([x, y, z], 1)
    return cam @ cam_to_base[:3, :3].T + cam_to_base[:3, 3]


def fit_mat(points, near_xy):
    # Mat plane: points within 0.25 m of the work centre and near the
    # expected height, robust plane by two trimmed least-squares passes.
    d = np.linalg.norm(points[:, :2] - near_xy, axis=1)
    pick = points[(d < 0.25) & (np.abs(points[:, 2] - mat_expected_z) < 0.04)]
    for _ in range(2):
        a = np.c_[pick[:, :2], np.ones(len(pick))]
        coef, *_ = np.linalg.lstsq(a, pick[:, 2], rcond=None)
        res = pick[:, 2] - a @ coef
        pick = pick[np.abs(res) < 3 * np.std(res) + 1e-4]
    return coef, float(np.std(res))


def main() -> None:
    today = datetime.date.today().isoformat()
    out_dir = Path(f"docs/verification/{today}_capx_C2_fingertips")
    out_dir.mkdir(parents=True, exist_ok=True)
    lines = []

    def say(text):
        print(text, flush=True)
        lines.append(text)

    cam_to_base = load_extrinsics(extrinsics_file)
    embodiment = Ur7eCapxEmbodiment(
        operator_gate=False,
        range_deg=range_deg,
        realsense_width=1280,
        realsense_height=720,
        extrinsics_file=extrinsics_file,
    )
    space = embodiment.info.action_space
    contributed = embodiment.contribute_guards(space).guards
    chain = GuardChain(
        ClampGuard(space),
        DeltaLimitGuard(space),
        *(g for _, g in contributed),
        names=["clamp", "delta"] + [n for n, _ in contributed],
    )
    lower, upper = joint_bounds(home_q.tolist(), range_deg)
    solver = Ur7eIk(lower, upper, embodiment.workspace)
    store: dict = {}
    results = []
    summary: dict = {"extrinsics": extrinsics_file, "results": results}
    try:
        observation = embodiment.reset(
            Scene(id="C2tips", instruction="C2 tips")
        )
        state = np.asarray(observation.state["joint_pos"], float)
        gripper = float(state[-1])
        last = state[:6].copy()
        k = np.asarray(embodiment.realsense.intrinsics)
        home_pose = tcp_pose(home_q)

        def go(goal):
            nonlocal observation, last
            begin, end_pose = tcp_pose(last), tcp_pose(goal)
            count = max(
                1, math.ceil(float(np.abs(goal - last).max()) / max_step_deg)
            )
            command = last.copy()
            for index in range(1, count + 1):
                # Straight TCP line, IK at every waypoint.
                waypoint = end_pose.copy()
                waypoint[:3, 3] = begin[:3, 3] + index / count * (
                    end_pose[:3, 3] - begin[:3, 3]
                )
                command = (
                    goal if index == count else solver.solve(waypoint, command)
                )
                action = chain.review(
                    Action(data=np.array([*command, gripper])), store
                )
                observation = embodiment.step(action).observation
            last = goal.copy()
            stop = time.monotonic() + settle_s
            while time.monotonic() < stop:
                action = chain.review(
                    Action(data=np.array([*goal, gripper])), store
                )
                observation = embodiment.step(action).observation

        mat_coef = None
        for i, xyz in enumerate(targets_m, 1):
            target = home_pose.copy()
            target[:3, 3] = xyz
            goal = solver.solve(target, last)
            say(f"--- point {i}: TCP {xyz}")
            go(goal)
            reached = np.asarray(observation.state["joint_pos"], float)[:6]
            pose = tcp_pose(reached)
            tip = pose[:3, 3] - pose[:3, 2] * tip_from_tcp_m
            depths = []
            for _ in range(depth_frames):
                frame = embodiment.realsense.read()
                depths.append(frame.depth_m())
                time.sleep(0.05)
            stack = np.stack(depths)
            depth = np.where(
                (stack > 0).sum(0) >= depth_frames // 2,
                np.median(np.where(stack > 0, stack, np.nan), 0),
                0,
            )
            depth = np.nan_to_num(depth)
            points = base_points(depth, k, cam_to_base)
            if mat_coef is None:
                mat_coef, mat_noise = fit_mat(points, np.array([0.52, -0.10]))
                summary["mat_plane"] = {
                    "z_at_centre_m": round(
                        float(mat_coef @ [0.52, -0.10, 1]), 4
                    ),
                    "slope_x": round(float(mat_coef[0]), 4),
                    "slope_y": round(float(mat_coef[1]), 4),
                    "noise_mm": round(mat_noise * 1000, 2),
                }
                say(f"mat plane: {summary['mat_plane']}")
            height = (
                points[:, 2]
                - np.c_[points[:, :2], np.ones(len(points))] @ mat_coef
            )
            near = (
                np.linalg.norm(points[:, :2] - tip[:2], axis=1)
                < search_radius_m
            )
            blob = points[
                near & (height > above_mat_m) & (points[:, 2] < tip[2] + 0.08)
            ]
            low = blob[blob[:, 2] < np.percentile(blob[:, 2], 1) + slice_m]
            seen = np.r_[np.median(low[:, :2], 0), np.percentile(blob[:, 2], 1)]
            error = (seen - tip) * 1000
            result = {
                "point": i,
                "tcp_m": np.round(pose[:3, 3], 4).tolist(),
                "fk_tip_m": np.round(tip, 4).tolist(),
                "camera_tip_m": np.round(seen, 4).tolist(),
                "error_mm": np.round(error, 1).tolist(),
                "error_norm_mm": round(float(np.linalg.norm(error)), 1),
                "tip_above_mat_mm": round(
                    float((tip[2] - mat_coef @ [*tip[:2], 1]) * 1000), 1
                ),
                "blob_points": int(len(blob)),
                "slice_points": int(len(low)),
            }
            results.append(result)
            say(json.dumps(result))
            bgr = cv2.cvtColor(
                np.asarray(observation.images["realsense"]), cv2.COLOR_RGB2BGR
            )
            cv2.imwrite(
                str(out_dir / f"point_{i}_realsense.jpg"),
                bgr,
                [cv2.IMWRITE_JPEG_QUALITY, 88],
            )
        say("--- back home")
        go(home_q.copy())
        errors = np.array([r["error_mm"] for r in results])
        summary["mean_error_mm"] = np.round(errors.mean(0), 1).tolist()
        summary["mean_error_norm_mm"] = round(
            float(np.linalg.norm(errors, axis=1).mean()), 1
        )
        summary["error_spread_mm"] = np.round(errors.std(0), 1).tolist()
        summary["pass_spec_mean_5mm"] = (
            summary["mean_error_norm_mm"] <= spec_mean_mm
        )
        say(
            f"mean error per axis {summary['mean_error_mm']} mm, spread {summary['error_spread_mm']} mm, mean norm {summary['mean_error_norm_mm']} mm"
        )
    except SafetyAbort as exc:
        say(f"ABORTED by a guard: {exc}")
        summary["aborted"] = str(exc)
    finally:
        embodiment.close()
        (out_dir / "console.txt").write_text("\n".join(lines) + "\n")
        (out_dir / "summary.json").write_text(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
