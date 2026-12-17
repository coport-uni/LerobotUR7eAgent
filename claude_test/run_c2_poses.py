# Purpose: plan and run the C2 eye-to-hand calibration poses (issue #46,
# spec C2). The board sits on the holder of
# docs/calibration/UR7e_CaPX_보드홀더_설계사양서.md; its square area is
# modelled from that spec and projected with the camera pose estimated
# before C2 (lens, tilt, roll, yaw of make_board_holder_figs.py).
#
#   --plan  (no robot) choose 15-25 poses inside the CaP-X box, TCP z
#           0.15-0.30 m, with the whole square area in the RealSense
#           image, facing it within max_view_deg, the plate clear of the
#           mat, and every joint-space path between poses inside the box;
#           writes plan.json and preview.jpg.
#   --move  (ROBOT MOVES, operator present, e-stop in reach) home, then
#           every planned pose in joint space at 0.405 deg per 20 Hz tick
#           through the clamp, delta, workspace guards; at each pose a
#           RealSense 1280x720 colour frame (PNG), two ceiling frames and
#           the board detection; samples.json pairs every detected
#           board_to_camera with the readback flange_to_base; back home,
#           then --solve on the run. --payload-kg sets the controller
#           payload for the run (holder on) and restores it afterwards.
#   --solve RUN  (no robot) solve_eye_to_hand on RUN/samples.json, the
#           per-sample residuals and a leave-one-out spread of the camera
#           pose; writes RUN/camera_to_base.json (the embodiment's
#           extrinsics file format) and RUN/solve.json.
# Output: docs/verification/<date>_capx_C2_poses/ (plan), run<suffix>/ (move).
#   .venv/bin/python claude_test/run_c2_poses.py --plan
#   .venv/bin/python claude_test/run_c2_poses.py --move [--suffix _noboard]
#       [--payload-kg 1.40 --payload-cog 0,-0.022,0.099]
#   .venv/bin/python claude_test/run_c2_poses.py --solve docs/verification/.../run
# ruff: noqa: E501 (claude_test waiver)
import argparse
import datetime
import itertools
import json
import math
import re
import time
from pathlib import Path

import cv2
import numpy as np
from inspect_robots_ur7e_capx.embodiment import (
    capx_workspace,
    default_capx_home_deg,
)
from inspect_robots_ur7e_capx.ik import IkError, Ur7eIk, tcp_pose
from inspect_robots_ur7e_capx.ik_server import joint_bounds

home_q = np.array([float(v) for v in default_capx_home_deg.split(",")])
range_deg = 45.0
workspace = capx_workspace()
# Spec 3.4: the plate hangs about 98 mm below the TCP, so the TCP never
# goes below 0.15 m with the holder on; the box top is 0.30 m.
tcp_z_m = (0.15, 0.30)
# Controller TCP 180 mm, fingertip end 160 mm from the flange (user).
tip_from_tcp_m = 0.020
mat_z_m = -0.016
# Lowest plate point above the mat; C2 runs with the mat cleared (the
# 80 mm cylinder at home would reach above the plate edge).
plate_clearance_m = 0.05
min_lens_distance_m = 0.30  # D435i colour is sharp and depth valid beyond
max_view_deg = 55.0
image_size = (640, 480)
image_margin_px = 15
pose_count = 20
lift_m = 0.05
path_samples = 25
max_step_deg = 0.09 * 2 * range_deg / 20.0  # 0.405 deg per tick
settle_s = 1.5
capture_size = (1280, 720)

# Holder geometry (spec chapters 2-4): u toward the camera, v along the
# plate width, h up toward the flange; origin at the fingertip-end centre.
tilt = math.radians(25)
u_top, h_top, d_paper = 53.0, 60.0, 11.0
plate_len, plate_w = 196.0, 297.0
squares_mm = (258.0, 188.0)
squares_s0 = 4.0

# Camera estimate before C2 (spec 3.4, make_board_holder_figs.py).
k_mat = np.array([[607.439, 0, 322.676], [0, 607.259, 245.627], [0, 0, 1]])
lens = np.array([0.471, -0.488, 0.525])
image_shift = np.array([-3.0, -15.0])


def camera_rotation() -> np.ndarray:
    t, roll, yaw = math.radians(44.93), math.radians(-1.89), math.radians(92.67)
    heading = np.array([math.cos(yaw), math.sin(yaw), 0])
    up = np.array([0, 0, 1.0])
    forward = math.cos(t) * heading - math.sin(t) * up
    right = np.cross(forward, up)
    right /= np.linalg.norm(right)
    down = np.cross(forward, right)
    right = math.cos(roll) * right + math.sin(roll) * down
    return np.stack([right, np.cross(forward, right), forward])


cam_rot = camera_rotation()


def plate_uvh(s: float, v: float, d: float = d_paper) -> np.ndarray:
    return np.array(
        [
            u_top + s * math.sin(tilt) + d * math.cos(tilt),
            v,
            h_top - s * math.cos(tilt) + d * math.sin(tilt),
        ]
    )


def holder_points_tcp(points_uvh: np.ndarray) -> np.ndarray:
    # Tool frame at home: x_t = base +y, y_t = base +x, z_t = base -z, so
    # u (base -y) = -x_t, v (base +x) = +y_t, h (base +z) = -z_t.
    u, v, h = points_uvh.T / 1000.0
    return np.stack([-u, v, -(h + tip_from_tcp_m)], axis=1)


half_sq = squares_mm[0] / 2
square_corners = np.array(
    [
        plate_uvh(squares_s0, -half_sq),
        plate_uvh(squares_s0, half_sq),
        plate_uvh(squares_s0 + squares_mm[1], half_sq),
        plate_uvh(squares_s0 + squares_mm[1], -half_sq),
    ]
)
plate_corners = np.array(
    [
        plate_uvh(s, v, d)
        for s in (0.0, plate_len)
        for v in (-plate_w / 2, plate_w / 2)
        for d in (-20.0, d_paper)
    ]
)
board_centre = plate_uvh(squares_s0 + squares_mm[1] / 2, 0.0)
board_normal_uvh = np.array([math.cos(tilt), 0.0, math.sin(tilt)])
squares_tcp = holder_points_tcp(square_corners)
plate_tcp = holder_points_tcp(plate_corners)
centre_tcp = holder_points_tcp(board_centre[None])[0]
normal_tcp = np.array([-board_normal_uvh[0], 0.0, -board_normal_uvh[2]])


def project(points_base: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    cam = (points_base - lens) @ cam_rot.T
    pix = cam @ k_mat.T
    return pix[:, :2] / pix[:, 2:3] + image_shift, cam[:, 2]


def to_base(pose: np.ndarray, points_tcp: np.ndarray) -> np.ndarray:
    return points_tcp @ pose[:3, :3].T + pose[:3, 3]


def board_check(joints: np.ndarray) -> tuple[str | None, dict]:
    """Why the board view or plate fails at these joints, plus numbers."""
    pose = tcp_pose(joints)
    tcp = pose[:3, 3]
    info: dict = {"tcp_m": np.round(tcp, 4).tolist()}
    if not tcp_z_m[0] <= tcp[2] <= tcp_z_m[1]:
        return f"TCP z {tcp[2]:.3f} outside {tcp_z_m}", info
    reason = workspace.violation(joints)
    if reason:
        return reason, info
    plate = to_base(pose, plate_tcp)
    lowest = float(plate[:, 2].min())
    info["plate_lowest_z_m"] = round(lowest, 4)
    if lowest < mat_z_m + plate_clearance_m:
        return f"plate down to z {lowest:.3f}", info
    lens_gap = float(np.linalg.norm(plate - lens, axis=1).min())
    info["plate_to_lens_m"] = round(lens_gap, 3)
    if lens_gap < min_lens_distance_m:
        return f"plate {lens_gap:.3f} m from the lens", info
    pix, depth = project(to_base(pose, squares_tcp))
    info["corners_px"] = np.round(pix).astype(int).tolist()
    w, h = image_size
    m = image_margin_px
    if (depth <= 0).any() or not (
        (pix[:, 0] >= m).all()
        and (pix[:, 0] <= w - m).all()
        and (pix[:, 1] >= m).all()
        and (pix[:, 1] <= h - m).all()
    ):
        return "squares leave the image", info
    centre = to_base(pose, centre_tcp[None])[0]
    normal = pose[:3, :3] @ normal_tcp
    to_lens = lens - centre
    distance = float(np.linalg.norm(to_lens))
    view = math.degrees(math.acos(float(normal @ to_lens) / distance))
    info["board_distance_m"] = round(distance, 3)
    info["view_deg"] = round(view, 1)
    if view > max_view_deg:
        return f"board seen at {view:.0f} deg", info
    return None, info


def rotation(axis: str, deg: float) -> np.ndarray:
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    if axis == "x":
        return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
    if axis == "y":
        return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def path_reason(
    start: np.ndarray, end: np.ndarray, tcp_floor: bool = True
) -> str | None:
    for fraction in np.linspace(0, 1, path_samples):
        joints = start + fraction * (end - start)
        pose = tcp_pose(joints)
        reason = workspace.violation(joints)
        if reason:
            return reason
        if tcp_floor and not tcp_z_m[0] <= pose[2, 3] <= tcp_z_m[1]:
            return f"path TCP z {pose[2, 3]:.3f}"
        lowest = float(to_base(pose, plate_tcp)[:, 2].min())
        if lowest < mat_z_m + plate_clearance_m:
            return f"path plate down to z {lowest:.3f}"
    return None


def rotation_angle_deg(a: np.ndarray, b: np.ndarray) -> float:
    cos = (np.trace(a.T @ b) - 1) / 2
    return math.degrees(math.acos(max(-1.0, min(1.0, cos))))


def plan(out_dir: Path) -> None:
    lower, upper = joint_bounds(home_q.tolist(), range_deg)
    solver = Ur7eIk(lower, upper, workspace)
    home_pose = tcp_pose(home_q)
    candidates = []
    rejected: dict[str, int] = {}
    positions = itertools.product(
        (0.44, 0.52, 0.60), (-0.17, -0.10, -0.03), (0.20, 0.25)
    )
    angles = (-20.0, -10.0, 0.0, 10.0, 20.0)
    for x, y, z in positions:
        for rx, ry, rz in itertools.product(angles, angles, angles):
            turn = rotation("z", rz) @ rotation("y", ry) @ rotation("x", rx)
            target = np.eye(4)
            target[:3, :3] = turn @ home_pose[:3, :3]
            target[:3, 3] = (x, y, z)
            try:
                joints = solver.solve(target, home_q)
            except IkError:
                rejected["ik"] = rejected.get("ik", 0) + 1
                continue
            reason, info = board_check(joints)
            if reason:
                key = re.split(r" -?[0-9]", reason)[0]
                rejected[key] = rejected.get(key, 0) + 1
                continue
            candidates.append(
                {
                    "position_m": [x, y, z],
                    "turn_deg": [rx, ry, rz],
                    "joints_deg": np.round(joints, 3).tolist(),
                    "rotation": target[:3, :3],
                    **info,
                }
            )
    print(f"{len(candidates)} candidate poses pass; rejected {rejected}")
    if len(candidates) < pose_count:
        raise SystemExit("too few poses pass the checks")

    # Greedy spread: each next pose maximises its smallest rotation from
    # the chosen ones, with position spread as the tie-breaker, so the
    # rotation axes vary (hand-eye needs non-parallel rotations).
    chosen = [max(candidates, key=lambda c: sum(map(abs, c["turn_deg"])))]
    while len(chosen) < pose_count:

        def score(c):
            rot = min(
                rotation_angle_deg(c["rotation"], o["rotation"]) for o in chosen
            )
            pos = min(
                np.linalg.norm(np.subtract(c["position_m"], o["position_m"]))
                for o in chosen
            )
            return rot + 50.0 * pos

        remaining = [c for c in candidates if c not in chosen]
        chosen.append(max(remaining, key=score))

    # The home TCP sits at z 0.1497, just under the 0.15 floor: the run
    # first lifts 50 mm straight up, and only that leg skips the floor
    # (the plate clearance is still checked on it).
    lift = home_pose.copy()
    lift[2, 3] += lift_m
    lift_q = solver.solve(lift, home_q)

    # Order by nearest joint distance from the lift, then check every path.
    ordered, current = [], lift_q
    pool = list(chosen)
    while pool:
        nearest = min(
            pool,
            key=lambda c: np.abs(np.subtract(c["joints_deg"], current)).max(),
        )
        ordered.append(nearest)
        pool.remove(nearest)
        current = np.asarray(nearest["joints_deg"])
    stops = (
        [home_q, lift_q]
        + [np.asarray(c["joints_deg"]) for c in ordered]
        + [lift_q, home_q]
    )
    last_leg = len(stops) - 2
    for index, (a, b) in enumerate(itertools.pairwise(stops)):
        reason = path_reason(a, b, tcp_floor=index not in (0, last_leg))
        if reason:
            raise SystemExit(f"path {index}->{index + 1}: {reason}")
    travel = sum(np.abs(b - a).max() for a, b in itertools.pairwise(stops))

    pairs = [
        rotation_angle_deg(a["rotation"], b["rotation"])
        for a, b in itertools.combinations(ordered, 2)
    ]
    for c in ordered:
        c.pop("rotation")
    summary = {
        "made": datetime.datetime.now().isoformat(timespec="seconds"),
        "home_deg": home_q.tolist(),
        "lift_deg": np.round(lift_q, 3).tolist(),
        "tcp_z_m": tcp_z_m,
        "max_view_deg": max_view_deg,
        "plate_clearance_m": plate_clearance_m,
        "candidates": len(candidates),
        "rejected": rejected,
        "pair_rotation_deg": {
            "min": round(min(pairs), 1),
            "median": round(float(np.median(pairs)), 1),
            "max": round(max(pairs), 1),
        },
        "travel_s": round(travel / max_step_deg / 20.0, 1),
        "poses": ordered,
    }
    (out_dir / "plan.json").write_text(json.dumps(summary, indent=1))
    draw_preview(out_dir, ordered)
    print(
        json.dumps({k: v for k, v in summary.items() if k != "poses"}, indent=1)
    )
    for i, c in enumerate(ordered, 1):
        print(
            f"{i:2d} pos {c['position_m']} turn {c['turn_deg']} "
            f"dist {c['board_distance_m']} view {c['view_deg']} "
            f"plate z {c['plate_lowest_z_m']}"
        )


def draw_preview(out_dir: Path, poses: list[dict]) -> None:
    photo = cv2.imread("docs/verification/2026-12-16_capx_stand_tilt/color.png")
    tiles = []
    for i, c in enumerate(poses, 1):
        tile = photo.copy()
        quad = np.array(c["corners_px"], np.int32)
        cv2.polylines(tile, [quad], True, (0, 220, 255), 3)
        cv2.putText(
            tile,
            f"{i}: turn {c['turn_deg']} z {c['position_m'][2]:.2f}",
            (10, 30),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (255, 255, 255),
            2,
        )
        tiles.append(cv2.resize(tile, (320, 240)))
    while len(tiles) % 5:
        tiles.append(np.zeros_like(tiles[0]))
    rows = [np.hstack(tiles[i : i + 5]) for i in range(0, len(tiles), 5)]
    cv2.imwrite(str(out_dir / "preview.jpg"), np.vstack(rows))


def move(
    out_dir: Path,
    payload_kg: float | None = None,
    payload_cog: list[float] | None = None,
) -> None:
    from inspect_robots import Action, Scene
    from inspect_robots.errors import SafetyAbort
    from inspect_robots.guard import ClampGuard, DeltaLimitGuard, GuardChain
    from inspect_robots_ur7e_capx.calibration import (
        detect_board,
        measured_print_scale,
    )
    from inspect_robots_ur7e_capx.embodiment import Ur7eCapxEmbodiment
    from inspect_robots_ur7e_capx.ik import flange_pose

    plan_file = out_dir.parent / "plan.json"
    if not plan_file.exists():
        # No plan made today: reuse the newest one, copied next to the run.
        latest = sorted(
            Path("docs/verification").glob("*_capx_C2_poses/plan.json")
        )
        latest = [f for f in latest if f != plan_file]
        if not latest:
            raise SystemExit("no C2 plan found; run --plan first")
        plan_file.write_text(latest[-1].read_text())
        print(f"plan copied from {latest[-1]}")
    plan_data = json.loads(plan_file.read_text())
    poses = plan_data["poses"]
    log = open(out_dir / "console.txt", "w")

    def say(text: str) -> None:
        print(text, flush=True)
        log.write(text + "\n")
        log.flush()

    embodiment = Ur7eCapxEmbodiment(
        operator_gate=False,
        range_deg=range_deg,
        realsense_width=capture_size[0],
        realsense_height=capture_size[1],
    )
    space = embodiment.info.action_space
    contributed = embodiment.contribute_guards(space).guards
    chain = GuardChain(
        ClampGuard(space),
        DeltaLimitGuard(space),
        *(g for _, g in contributed),
        names=["clamp", "delta"] + [n for n, _ in contributed],
    )
    store: dict = {}
    results = []
    samples = []
    summary: dict = {"plan": plan_data["made"], "results": results}
    old_payload = None
    try:
        observation = embodiment.reset(Scene(id="C2", instruction="C2 poses"))
        driver = embodiment.robot.driver
        if payload_kg is not None:
            old_payload = (
                float(driver._receive.getPayload()),
                list(driver._receive.getPayloadCog()),
            )
            say(f"payload was {old_payload[0]:.3f} kg, CoG {old_payload[1]}")
            driver._control.setPayload(payload_kg, payload_cog)
            summary["payload_kg"] = payload_kg
            summary["payload_cog_m"] = payload_cog
            say(f"payload set to {payload_kg:.3f} kg, CoG {payload_cog}")
        state = np.asarray(observation.state["joint_pos"], float)
        gripper = float(state[-1])
        last = state[:6].copy()
        say(f"home joints {np.round(last, 3).tolist()}")
        intrinsics = embodiment.realsense.intrinsics
        distortion = embodiment.realsense.distortion
        summary["intrinsics"] = np.asarray(intrinsics).tolist()
        summary["distortion"] = np.asarray(distortion).tolist()

        def go(goal: np.ndarray, phase: str) -> None:
            nonlocal observation, last
            count = max(
                1, math.ceil(float(np.abs(goal - last).max()) / max_step_deg)
            )
            for index in range(1, count + 1):
                command = last + index / count * (goal - last)
                action = chain.review(
                    Action(data=np.array([*command, gripper])), store
                )
                observation = embodiment.step(action).observation
            last = goal.copy()
            end = time.monotonic() + settle_s
            while time.monotonic() < end:
                action = chain.review(
                    Action(data=np.array([*goal, gripper])), store
                )
                observation = embodiment.step(action).observation

        lift_q = np.asarray(plan_data["lift_deg"], float)
        say("--- lift 50 mm")
        go(lift_q, "lift")
        for i, pose in enumerate(poses, 1):
            goal = np.asarray(pose["joints_deg"], float)
            say(
                f"--- pose {i}/{len(poses)} turn {pose['turn_deg']} at {pose['position_m']}"
            )
            go(goal, f"pose {i}")
            reached = np.asarray(observation.state["joint_pos"], float)[:6]
            tcp = tcp_pose(reached)[:3, 3]
            color = observation.images["realsense"]
            bgr = cv2.cvtColor(np.asarray(color), cv2.COLOR_RGB2BGR)
            cv2.imwrite(str(out_dir / f"pose_{i:02d}_realsense.png"), bgr)
            for name in ("top_right", "top_mid"):
                if name in observation.images:
                    cv2.imwrite(
                        str(out_dir / f"pose_{i:02d}_{name}.jpg"),
                        cv2.cvtColor(
                            np.asarray(observation.images[name]),
                            cv2.COLOR_RGB2BGR,
                        ),
                    )
            detection = detect_board(
                np.asarray(color),
                intrinsics,
                distortion,
                print_scale=measured_print_scale,
            )
            result = {
                "pose": i,
                "joint_error_deg": round(
                    float(np.abs(reached - goal).max()), 3
                ),
                "tcp_m": np.round(tcp, 4).tolist(),
                "tcp_error_mm": round(
                    float(np.linalg.norm(tcp - pose["tcp_m"])) * 1000, 2
                ),
                "board_detected": detection is not None,
                "corners": detection[1] if detection else 0,
            }
            if detection is not None:
                samples.append(
                    {
                        "pose": i,
                        "joints_deg": reached.tolist(),
                        "flange_to_base": flange_pose(
                            np.radians(reached)
                        ).tolist(),
                        "board_to_camera": detection[0].tolist(),
                        "corners": detection[1],
                    }
                )
            results.append(result)
            say(json.dumps(result))
        say("--- back home")
        go(lift_q, "lift")
        go(home_q.copy(), "home")
        reached = np.asarray(observation.state["joint_pos"], float)[:6]
        summary["home_error_deg"] = round(
            float(np.abs(reached - home_q).max()), 3
        )
        say(f"home error {summary['home_error_deg']} deg")
    except SafetyAbort as exc:
        say(f"ABORTED by a guard: {exc}")
        summary["aborted"] = str(exc)
    finally:
        if old_payload is not None and embodiment.robot is not None:
            embodiment.robot.driver._control.setPayload(*old_payload)
            say(f"payload restored to {old_payload[0]:.3f} kg")
        embodiment.close()
        summary["samples"] = len(samples)
        (out_dir / "summary.json").write_text(json.dumps(summary, indent=1))
        (out_dir / "samples.json").write_text(json.dumps(samples, indent=1))
        log.close()
    if len(samples) >= 3 and "aborted" not in summary:
        solve(out_dir)


def board_corners(run_dir: Path, samples: list[dict]) -> list[dict]:
    """ChArUco corners per pose, cached in corners.json.

    The cache is built once from the saved frames, so a run can be
    re-solved later with the large PNGs kept outside the repository.
    """
    from inspect_robots_ur7e_capx.calibration import make_board

    cache = run_dir / "corners.json"
    if cache.exists():
        return json.loads(cache.read_text())
    board = make_board()
    detector = cv2.aruco.CharucoDetector(board)
    found = []
    for s in samples:
        bgr = cv2.imread(str(run_dir / f"pose_{s['pose']:02d}_realsense.png"))
        corners, ids, _, _ = detector.detectBoard(
            cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        )
        object_points, image_points = board.matchImagePoints(corners, ids)
        found.append(
            {
                "pose": s["pose"],
                "ids": ids.ravel().tolist(),
                "object_m": object_points.reshape(-1, 3).tolist(),
                "image_px": image_points.reshape(-1, 2).tolist(),
            }
        )
    cache.write_text(json.dumps(found))
    return found


def redetect(run_dir: Path, samples: list[dict], scale: float) -> list:
    """Board poses from the saved corners with a uniform print scale."""
    from inspect_robots_ur7e_capx.calibration import to_matrix

    intrinsics = np.asarray(
        json.loads((run_dir / "summary.json").read_text())["intrinsics"]
    )
    boards = []
    for entry in board_corners(run_dir, samples):
        object_points = np.asarray(entry["object_m"], np.float64) * np.array(
            [scale, scale, 1.0]
        )
        ok, rvec, tvec = cv2.solvePnP(
            object_points,
            np.asarray(entry["image_px"], np.float64),
            intrinsics,
            np.zeros(5),
            flags=cv2.SOLVEPNP_ITERATIVE,
        )
        boards.append(to_matrix(rvec, tvec))
    return boards


def solve(
    run_dir: Path, scale: float | None = None, fit_scale: bool = False
) -> None:
    from inspect_robots_ur7e_capx.calibration import (
        board_square_m,
        measured_print_scale,
        save_result,
        solve_eye_to_hand,
    )

    samples = json.loads((run_dir / "samples.json").read_text())
    flanges = [np.asarray(s["flange_to_base"]) for s in samples]
    scan = []
    if fit_scale:
        # The uniform print scale moves every PnP translation in
        # proportion, so the robot's metric motion fixes it: take the
        # scale with the smallest hand-eye residual.
        base = redetect(run_dir, samples, 1.0)
        for value in np.arange(0.950, 1.0301, 0.001):
            moved = [b.copy() for b in base]
            for b in moved:
                b[:3, 3] *= value
            r = solve_eye_to_hand(moved, flanges)
            scan.append((float(r.residual_mm.mean()), round(float(value), 3)))
        scale = min(scan)[1]
    if scale is None:
        boards = [np.asarray(s["board_to_camera"]) for s in samples]
        print_scale = measured_print_scale
        name = "camera_to_base.json"
    else:
        boards = redetect(run_dir, samples, scale)
        print_scale = (scale, scale)
        name = f"camera_to_base_scale{scale:.3f}.json"
    result = solve_eye_to_hand(boards, flanges)
    save_result(
        run_dir / name,
        result,
        square_m=board_square_m,
        samples=len(samples),
        print_scale=print_scale,
        note=f"C2 {run_dir.name}, poses {[s['pose'] for s in samples]}",
    )
    # Leave-one-out: how far the camera pose moves when any one sample
    # is dropped (spec C2 stability check).
    full = result.camera_to_base
    shifts_mm, turns_deg = [], []
    for k in range(len(samples)):
        rest = [i for i in range(len(samples)) if i != k]
        part = solve_eye_to_hand(
            [boards[i] for i in rest], [flanges[i] for i in rest]
        ).camera_to_base
        shifts_mm.append(
            float(np.linalg.norm(part[:3, 3] - full[:3, 3]) * 1000)
        )
        turns_deg.append(rotation_angle_deg(part[:3, :3], full[:3, :3]))
    lens_at = full[:3, 3]
    report = {
        "print_scale_xy": [round(v, 4) for v in print_scale],
        "square_mm": round(board_square_m * 1000 * print_scale[1], 2),
        "scale_scan_min": min(scan) if scan else None,
        "samples": len(samples),
        "lens_in_base_m": np.round(lens_at, 4).tolist(),
        "lens_estimate_before_m": lens.tolist(),
        "lens_vs_estimate_mm": round(
            float(np.linalg.norm(lens_at - lens) * 1000), 1
        ),
        "residual_mm": np.round(result.residual_mm, 2).tolist(),
        "residual_deg": np.round(result.residual_deg, 3).tolist(),
        "residual_mm_mean": round(float(result.residual_mm.mean()), 2),
        "residual_mm_max": round(float(result.residual_mm.max()), 2),
        "leave_one_out_mm_max": round(max(shifts_mm), 2),
        "leave_one_out_deg_max": round(max(turns_deg), 3),
        "board_to_flange": np.round(result.board_to_flange, 4).tolist(),
    }
    (run_dir / name.replace("camera_to_base", "solve")).write_text(
        json.dumps(report, indent=1)
    )
    print(
        json.dumps(
            {k: v for k, v in report.items() if k != "board_to_flange"},
            indent=1,
        )
    )


def plan_dir_name() -> str:
    return f"{datetime.date.today().isoformat()}_capx_C2_poses"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--plan", action="store_true")
    group.add_argument("--move", action="store_true")
    group.add_argument("--solve", type=Path, metavar="RUN")
    parser.add_argument("--suffix", default="")
    parser.add_argument("--payload-kg", type=float)
    parser.add_argument("--payload-cog", default="0,0,0")
    parser.add_argument("--square-scale", type=float)
    parser.add_argument("--fit-scale", action="store_true")
    args = parser.parse_args()
    if args.solve:
        solve(args.solve, args.square_scale, args.fit_scale)
        raise SystemExit
    target = Path("docs/verification") / plan_dir_name()
    if args.move:
        target = target / f"run{args.suffix}"
    target.mkdir(parents=True, exist_ok=True)
    if args.plan:
        plan(target)
    else:
        cog = [float(v) for v in args.payload_cog.split(",")]
        move(target, args.payload_kg, cog if args.payload_kg else None)
