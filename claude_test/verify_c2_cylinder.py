# Purpose: spec C2 position check with a held cylinder (issue #49, user
# choice 2026-12-17), replacing the fingertip check of #48: the fingers
# hide behind the Hand-E body from the RealSense. The orange 35 mm x
# 80 mm cylinder is held in the closed fingers and sticks out
# protrusion_m below the fingertips (ruler, user). At six TCP points
# inside the CaP-X box the RealSense colour finds the orange pixels, the
# aligned depth puts them in the base frame with
# docs/calibration/realsense_camera_to_base.json, a circle of the known
# radius is fitted to the part below the fingertips (the cylinder axis)
# and the lowest visible rim gives the lower end. Both are compared with
# FK: axis on the TCP axis, lower end protrusion_m below the fingertips
# (20 mm above the controller TCP). The Hand-E centres the cylinder
# along its closing axis (base y at home), not along x, so a constant x
# offset can be the placement; the spread over the six points is the
# calibration's share.
# ROBOT MOVES (operator present, e-stop in reach).
#   .venv/bin/python claude_test/verify_c2_cylinder.py [--protrusion-mm 52]
# ruff: noqa: E501 (claude_test waiver)
import argparse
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
radius_m = 0.0175
# Below the fingertips by this much before fitting, so no finger pixel
# enters the circle fit.
below_tip_m = 0.008
# Six TCP points inside the CaP-X box, home orientation. With 52 mm out,
# the cylinder end is 32 mm below the TCP: at z 0.08 it is 64 mm above
# the mat.
targets_m = (
    (0.44, -0.17, 0.08),
    (0.60, -0.17, 0.08),
    (0.44, -0.03, 0.08),
    (0.60, -0.03, 0.08),
    (0.52, -0.10, 0.08),
    (0.52, -0.10, 0.14),
)
# Orange PLA in OpenCV HSV (H 0-179).
orange_low = np.array([5, 120, 90])
orange_high = np.array([22, 255, 255])
spec_mean_mm = 5.0


def fit_circle(
    xy: np.ndarray, radius: float, lens_xy: np.ndarray
) -> np.ndarray:
    """Centre of a circle of known radius through surface points."""
    # The camera sees the near side only: start one radius behind the
    # visible arc, away from the lens, then Gauss-Newton on |p - c| = r,
    # so the fit cannot settle on the mirrored centre in front of it.
    away = xy.mean(0) - lens_xy
    centre = xy.mean(0) + radius * away / np.linalg.norm(away)
    for _ in range(30):
        d = xy - centre
        dist = np.linalg.norm(d, axis=1) + 1e-9
        res = dist - radius
        jac = -d / dist[:, None]
        step, *_ = np.linalg.lstsq(jac, -res, rcond=None)
        centre = centre + step
        if np.linalg.norm(step) < 1e-7:
            break
    return centre


def main(protrusion_m: float) -> None:
    today = datetime.date.today().isoformat()
    out_dir = Path(f"docs/verification/{today}_capx_C2_cylinder")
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
    summary: dict = {
        "extrinsics": extrinsics_file,
        "protrusion_m": protrusion_m,
        "results": results,
    }
    try:
        observation = embodiment.reset(
            Scene(id="C2cyl", instruction="C2 cylinder")
        )
        state = np.asarray(observation.state["joint_pos"], float)
        gripper = float(state[-1])
        summary["gripper_percent"] = gripper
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

        for i, xyz in enumerate(targets_m, 1):
            target = home_pose.copy()
            target[:3, 3] = xyz
            goal = solver.solve(target, last)
            say(f"--- point {i}: TCP {xyz}")
            go(goal)
            reached = np.asarray(observation.state["joint_pos"], float)[:6]
            pose = tcp_pose(reached)
            axis_dir = pose[:3, 2]
            tip = pose[:3, 3] - axis_dir * tip_from_tcp_m
            end_fk = tip + axis_dir * protrusion_m
            frames = []
            for _ in range(depth_frames):
                frames.append(embodiment.realsense.read())
                time.sleep(0.05)
            color = frames[-1].color
            stack = np.stack([f.depth_m() for f in frames])
            valid = stack > 0
            depth = np.where(
                valid.sum(0) >= depth_frames // 2,
                np.nanmedian(np.where(valid, stack, np.nan), 0),
                0,
            )
            depth = np.nan_to_num(depth)
            hsv = cv2.cvtColor(color, cv2.COLOR_RGB2HSV)
            mask = cv2.inRange(hsv, orange_low, orange_high) > 0
            mask = (
                cv2.erode(mask.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
            )
            v, u = np.nonzero(mask & (depth > 0))
            z = depth[v, u]
            cam = np.stack(
                [(u - k[0, 2]) * z / k[0, 0], (v - k[1, 2]) * z / k[1, 1], z], 1
            )
            pts = cam @ cam_to_base[:3, :3].T + cam_to_base[:3, 3]
            # Keep the cylinder near the FK axis (40 mm) and below the tips.
            near = np.linalg.norm(pts[:, :2] - end_fk[:2], axis=1) < 0.04
            part = pts[near & (pts[:, 2] < tip[2] - below_tip_m)]
            result = {
                "point": i,
                "tcp_m": np.round(pose[:3, 3], 4).tolist(),
                "orange_px": int(mask.sum()),
                "fit_points": int(len(part)),
            }
            if len(part) < 50:
                result["error"] = "too few cylinder points"
            else:
                centre = fit_circle(part[:, :2], radius_m, cam_to_base[:2, 3])
                lowest = float(np.percentile(part[:, 2], 1))
                axis_err = (centre - pose[:3, 3][:2]) * 1000
                end_err = (lowest - end_fk[2]) * 1000
                fit_res = (
                    np.linalg.norm(part[:, :2] - centre, axis=1) - radius_m
                )
                result.update(
                    {
                        "camera_axis_xy_m": np.round(centre, 4).tolist(),
                        "fk_axis_xy_m": np.round(pose[:3, 3][:2], 4).tolist(),
                        "axis_error_xy_mm": np.round(axis_err, 1).tolist(),
                        "camera_end_z_m": round(lowest, 4),
                        "fk_end_z_m": round(float(end_fk[2]), 4),
                        "end_error_z_mm": round(end_err, 1),
                        "error_norm_mm": round(
                            float(np.linalg.norm([*axis_err, end_err])), 1
                        ),
                        "circle_fit_rms_mm": round(
                            float(np.sqrt((fit_res**2).mean()) * 1000), 2
                        ),
                    }
                )
            results.append(result)
            say(json.dumps(result))
            bgr = cv2.cvtColor(np.asarray(color), cv2.COLOR_RGB2BGR)
            cv2.imwrite(
                str(out_dir / f"point_{i}_realsense.jpg"),
                bgr,
                [cv2.IMWRITE_JPEG_QUALITY, 88],
            )
        say("--- back home")
        go(home_q.copy())
        good = [r for r in results if "axis_error_xy_mm" in r]
        if good:
            e = np.array(
                [[*r["axis_error_xy_mm"], r["end_error_z_mm"]] for r in good]
            )
            summary["mean_error_mm"] = np.round(e.mean(0), 1).tolist()
            summary["spread_mm"] = np.round(e.std(0), 1).tolist()
            summary["mean_error_norm_mm"] = round(
                float(np.linalg.norm(e, axis=1).mean()), 1
            )
            summary["pass_spec_mean_5mm"] = (
                summary["mean_error_norm_mm"] <= spec_mean_mm
            )
            say(
                f"mean error x, y, z {summary['mean_error_mm']} mm, spread {summary['spread_mm']} mm, mean norm {summary['mean_error_norm_mm']} mm"
            )
    except SafetyAbort as exc:
        say(f"ABORTED by a guard: {exc}")
        summary["aborted"] = str(exc)
    finally:
        embodiment.close()
        (out_dir / "console.txt").write_text("\n".join(lines) + "\n")
        (out_dir / "summary.json").write_text(json.dumps(summary, indent=1))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--protrusion-mm", type=float, default=52.0)
    main(parser.parse_args().protrusion_mm / 1000.0)
