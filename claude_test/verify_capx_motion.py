# Issue #36, spec A4, operator choice (b) on 2026-12-10: run the
# ur7e_capx embodiment on the real UR7e from the pose it is in now (used
# as "home" and as the centre of the +/-50 mm box) instead of the bench
# home, because the RealSense sees the Hand-E in this pose.
#
# Steps (ROBOT MOVES, operator present, e-stop in reach):
#   1. Refusals before motion: the IK refuses a 49 mm target that leaves
#      the workspace (y-), and the guard chain aborts a 60 mm target that
#      leaves the box; neither is sent to the robot.
#   2. For x+, x-, y+, z+, z-: move the TCP 49 mm, settle, measure, move
#      back, settle, measure. Joint-space interpolation at 0.405 deg per
#      20 Hz tick (ur7e_capx max_speed_frac 0.09 of the 90 deg range per
#      second), every action through ClampGuard, DeltaLimitGuard, the
#      workspace guard and the box guard, as a real rollout would.
#   3. Measure: readback FK TCP (reached error) and the gripper shift in
#      the RealSense depth (translation-only trimmed ICP of the lower
#      0.10 m of the Hand-E blob), compared with the FK displacement in
#      size (spec: 50 +/- 5 mm) and direction (one best-fit rotation
#      must map all five FK vectors onto the camera ones).
#   --reanalyse <run dir> repeats step 3 on a run's saved depth without
#   the robot (used for attempt 2, whose live whole-blob estimate failed
#   on z; see hand_points()).
# Records (spec 5.1 R1-R5) into docs/verification/<date>_capx_A4_motion/:
#   console.txt, joints.csv (every tick), before/after grids of the four
#   cameras per move, motion.mp4 (2x2 grid, whole run), depth_*.npz,
#   summary.json.
#   .venv/bin/python claude_test/verify_capx_motion.py
import argparse
import csv
import datetime
import json
import math
import shutil
import subprocess
import time
from pathlib import Path

import cv2
import numpy as np
from inspect_robots import Action, Scene
from inspect_robots.errors import SafetyAbort
from inspect_robots.guard import ClampGuard, DeltaLimitGuard, GuardChain
from inspect_robots_ur7e_capx.embodiment import Ur7eCapxEmbodiment
from inspect_robots_ur7e_capx.ik import IkError, Ur7eIk, tcp_pose

# The pose the robot was in at the first attempt (2026-12-10 03:07);
# reset() moves back to it with the slow controller moveJ.
start_joints = (-0.001, -94.418, -109.174, -66.410, 89.976, -179.976)
step_m = 0.049
box_m = 0.05
refusal_m = 0.06
range_deg = 45.0
max_step_deg = 0.09 * 2 * range_deg / 20.0  # 0.405 deg per tick
settle_s = 1.5
depth_frames = 10
moves = (("x+", 0, 1), ("x-", 0, -1), ("y+", 1, 1), ("z+", 2, 1), ("z-", 2, -1))
refused_move = ("y-", 1, -1)
# Hand-E region in the 640x480 RealSense image in this pose (it hangs at
# x 220-280, y 0-125; margin for 49 mm of motion) and the foreground
# depth band that separates it from the arm and wall behind it.
roi = (150, 0, 350, 300)  # x0, y0, x1, y1
foreground_m = (0.45, 0.85)
camera_order = ("realsense", "top_left", "top_right", "top_mid")
# 2026-12-10, operator choice: top_left (/dev/video18) stream will not
# start, so the run goes on with the other two ceiling cameras.
hikvision_cameras = ("top_right", "top_mid")
tile = (480, 360)
video_fps = 20
# Height of the lower Hand-E kept for registration, measured up from
# its lowest point. It must stay below the smallest fully visible
# height (0.13 m: 131 px at 0.6 m after z+, the top cut by the image
# edge) and keep the finger and body shape; 0.08-0.10 m gave the same
# result on the attempt-2 depth, 0.06 m and less lost the shape.
hand_window_m = 0.10
# Spec A4 pass band for the camera-seen distance: 50 +/- 5 mm.
nominal_mm = 50.0
tolerance_mm = 5.0
icp_points = 4000
icp_iterations = 40
icp_keep = 0.6
raw_video_store = Path("/tmp/claude-0/s/460483091771/scratchpad")


class Run:
    def __init__(self, out_dir: Path) -> None:
        self.out_dir = out_dir
        self.log_file = open(out_dir / "console.txt", "w")
        self.csv_file = open(out_dir / "joints.csv", "w", newline="")
        self.csv = csv.writer(self.csv_file)
        self.csv.writerow(
            ["t_s", "phase"]
            + [f"cmd_j{i}" for i in range(1, 7)]
            + [f"read_j{i}" for i in range(1, 7)]
            + ["read_gripper", "fk_x", "fk_y", "fk_z"]
        )
        self.video_path = out_dir / "motion_raw.mp4"
        self.video = cv2.VideoWriter(
            str(self.video_path),
            cv2.VideoWriter_fourcc(*"mp4v"),
            video_fps,
            (tile[0] * 2, tile[1] * 2),
        )
        self.t0 = time.monotonic()

    def say(self, text: str) -> None:
        print(text, flush=True)
        self.log_file.write(text + "\n")
        self.log_file.flush()

    def record(self, phase: str, command, observation) -> None:
        state = observation.state["joint_pos"]
        tcp = tcp_pose(state)[:3, 3]
        self.csv.writerow(
            [f"{time.monotonic() - self.t0:.3f}", phase]
            + [f"{v:.4f}" for v in command[:6]]
            + [f"{v:.4f}" for v in state]
            + [f"{v:.5f}" for v in tcp]
        )
        self.video.write(grid(observation, phase))

    def close(self) -> None:
        self.video.release()
        self.log_file.close()
        self.csv_file.close()


def grid(observation, caption: str) -> np.ndarray:
    tiles = []
    for name in camera_order:
        if name in observation.images:
            image = cv2.cvtColor(observation.images[name], cv2.COLOR_RGB2BGR)
            image = cv2.resize(image, tile)
        else:
            image = np.zeros((tile[1], tile[0], 3), dtype=np.uint8)
            name = f"{name}: stream down"
        cv2.putText(
            image,
            name,
            (8, 24),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (255, 255, 255),
            2,
            cv2.LINE_AA,
        )
        tiles.append(image)
    top = np.hstack(tiles[:2])
    bottom = np.hstack(tiles[2:])
    frame = np.vstack([top, bottom])
    cv2.putText(
        frame,
        caption,
        (8, frame.shape[0] - 12),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.8,
        (0, 255, 255),
        2,
        cv2.LINE_AA,
    )
    return frame


def hand_points(depth: np.ndarray, k: np.ndarray) -> np.ndarray:
    """3-D points (camera frame, m) of the lower Hand-E in one depth map.

    Only the part within ``hand_window_m`` above the lowest point is
    kept, so both clouds of a move hold the same physical part of the
    Hand-E: whole-blob clouds failed on z (attempt 2) because z+ pushes
    the top of the Hand-E out of the image and z- brings the wrist into
    the same depth band, where it merges with the blob.
    """
    x0, y0, x1, y1 = roi
    patch = np.nan_to_num(depth[y0:y1, x0:x1])
    mask = (patch > foreground_m[0]) & (patch < foreground_m[1])
    # Keep the largest connected blob (the Hand-E); the near table
    # edge falls in the same depth band at the bottom of the region.
    count, labels, stats, _ = cv2.connectedComponentsWithStats(
        mask.astype(np.uint8), connectivity=8
    )
    largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    v, u = np.nonzero(labels == largest)
    z = patch[v, u]
    u = u + x0
    v = v + y0
    points = np.column_stack(
        [(u - k[0, 2]) * z / k[0, 0], (v - k[1, 2]) * z / k[1, 1], z]
    )
    # Camera y points down in the image, so the lowest point has max y.
    return points[points[:, 1] >= points[:, 1].max() - hand_window_m]


def gripper_cloud(embodiment: Ur7eCapxEmbodiment) -> tuple:
    """Lower Hand-E points, their count and the median depth map."""
    stack = []
    for _ in range(depth_frames):
        time.sleep(1 / 30)
        stack.append(embodiment.realsense.read().depth_m())
    depth = np.median(np.where(np.stack(stack) > 0, np.stack(stack), np.nan), 0)
    points = hand_points(depth, embodiment.realsense.intrinsics)
    return points, int(len(points)), depth


def shift_between(before: np.ndarray, after: np.ndarray) -> np.ndarray:
    """Translation taking the ``before`` cloud onto ``after`` (camera, m).

    Trimmed nearest-neighbour registration, translation only (the TCP
    keeps its orientation): only the best-matching 60 % of points vote,
    so the part of the Hand-E that the image edge cuts off in one of
    the two clouds does not bias the result the way a median would.
    """
    rng = np.random.default_rng(0)
    source = before[
        rng.choice(len(before), min(icp_points, len(before)), False)
    ]
    targets = after.astype(np.float32)
    index_tree = cv2.flann_Index(targets, {"algorithm": 1, "trees": 4})
    shift = np.median(after, 0) - np.median(before, 0)
    for _ in range(icp_iterations):
        query = (source + shift).astype(np.float32)
        found, squared = index_tree.knnSearch(query, 1, params={})
        index = found[:, 0]
        distance = np.sqrt(squared[:, 0])
        keep = distance <= np.quantile(distance, icp_keep)
        shift = shift + np.median(
            after[index[keep]] - (source + shift)[keep], 0
        )
    return shift


def main(suffix: str = "") -> None:
    today = datetime.date.today().isoformat()
    out_dir = Path(f"docs/verification/{today}_capx_A4_motion{suffix}")
    if (out_dir / "summary.json").exists():
        raise SystemExit(f"{out_dir} holds a run already; pass --suffix")
    out_dir.mkdir(parents=True, exist_ok=True)
    run = Run(out_dir)

    start_q = list(start_joints)
    home_text = ",".join(f"{v:.3f}" for v in start_q)
    run.say(f"start joints (used as home): {home_text}")

    embodiment = Ur7eCapxEmbodiment(
        home_deg=home_text,
        range_deg=range_deg,
        box_m=box_m,
        operator_gate=False,
        hikvision=",".join(hikvision_cameras),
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
    solver = Ur7eIk(
        [v - range_deg for v in start_q],
        [v + range_deg for v in start_q],
        embodiment.workspace,
    )
    summary: dict = {
        "start_joints": start_q,
        "hand_window_m": hand_window_m,
        "moves": {},
    }
    try:
        observation = embodiment.reset(Scene(id="A4", instruction="A4"))
        state = np.asarray(observation.state["joint_pos"], dtype=float)
        gripper = float(state[-1])
        last_command = np.asarray(start_q, float)
        start_tcp = tcp_pose(state)
        summary["intrinsics"] = embodiment.realsense.intrinsics.tolist()
        run.say(f"start TCP {np.round(start_tcp[:3, 3], 4).tolist()} m")
        cv2.imwrite(str(out_dir / "start.png"), grid(observation, "start"))
        start_cam, start_n, start_depth = gripper_cloud(embodiment)
        np.savez_compressed(out_dir / "depth_start.npz", depth=start_depth)
        run.say(
            f"gripper in camera at start: median "
            f"{np.round(np.median(start_cam, 0), 4).tolist()} m "
            f"({start_n} points)"
        )

        # 1. refusals before motion
        name, axis, sign = refused_move
        target = start_tcp.copy()
        target[axis, 3] += sign * step_m
        try:
            solver.solve(target, state[:6])
            run.say(f"REFUSAL CHECK FAILED: {name} 49 mm was accepted")
            summary["refusal_ik"] = "accepted (unexpected)"
        except IkError as exc:
            run.say(f"refused before motion, {name} 49 mm: {exc}")
            summary["refusal_ik"] = str(exc)
        target = start_tcp.copy()
        target[2, 3] += refusal_m
        far = solver.solve(target, state[:6])
        try:
            chain.review(Action(data=np.array([*far, gripper])), {})
            run.say("BOX CHECK FAILED: 60 mm target passed the guards")
            summary["refusal_box"] = "passed (unexpected)"
        except SafetyAbort as exc:
            run.say(f"refused before motion, z+ 60 mm: {exc}")
            summary["refusal_box"] = str(exc)

        def go(goal_joints, phase):
            # Straight TCP line from the last command to the goal, solved
            # with IK at every waypoint. Joint-space interpolation bowed
            # +51.6 mm out of the 50 mm box on z+ (attempt 1).
            nonlocal observation, last_command
            goal = np.asarray(goal_joints, float)
            begin = tcp_pose(last_command)
            end_pose = tcp_pose(goal)
            span = float(np.max(np.abs(goal - last_command)))
            count = max(1, math.ceil(span / max_step_deg))
            command = last_command.copy()
            for index in range(1, count + 1):
                waypoint = end_pose.copy()
                fraction = index / count
                waypoint[:3, 3] = begin[:3, 3] + fraction * (
                    end_pose[:3, 3] - begin[:3, 3]
                )
                command = solver.solve(waypoint, command)
                if index == count:
                    command = goal
                action = chain.review(
                    Action(data=np.array([*command, gripper])), store
                )
                observation = embodiment.step(action).observation
                run.record(phase, command, observation)
            last_command = goal.copy()
            end = time.monotonic() + settle_s
            while time.monotonic() < end:
                action = chain.review(
                    Action(data=np.array([*goal, gripper])), store
                )
                observation = embodiment.step(action).observation
                run.record(phase + " settle", goal, observation)

        # 2. moves
        for name, axis, sign in moves:
            target = start_tcp.copy()
            target[axis, 3] += sign * step_m
            goal = solver.solve(target, state[:6])
            cv2.imwrite(
                str(out_dir / f"move_{name}_before.png"),
                grid(observation, f"{name} before"),
            )
            run.say(f"--- {name}: moving {step_m * 1000:.0f} mm")
            go(goal, f"{name} out")
            reached = tcp_pose(observation.state["joint_pos"])[:3, 3]
            cam, n, depth = gripper_cloud(embodiment)
            cv2.imwrite(
                str(out_dir / f"move_{name}_after.png"),
                grid(observation, f"{name} after"),
            )
            np.savez_compressed(out_dir / f"depth_{name}.npz", depth=depth)
            go(start_q, f"{name} back")
            back = tcp_pose(observation.state["joint_pos"])[:3, 3]
            back_cam, _, _ = gripper_cloud(embodiment)
            fk_disp = reached - start_tcp[:3, 3]
            cam_disp = shift_between(start_cam, cam)
            result = {
                "reached_error_mm": round(
                    float(np.linalg.norm(reached - target[:3, 3])) * 1000, 2
                ),
                "fk_displacement_mm": round(
                    float(np.linalg.norm(fk_disp)) * 1000, 2
                ),
                "camera_displacement_mm": round(
                    float(np.linalg.norm(cam_disp)) * 1000, 2
                ),
                "camera_vector_mm": np.round(cam_disp * 1000, 1).tolist(),
                "camera_median_mm": round(
                    float(
                        np.linalg.norm(
                            np.median(cam, 0) - np.median(start_cam, 0)
                        )
                    )
                    * 1000,
                    2,
                ),
                "fk_vector_mm": np.round(fk_disp * 1000, 1).tolist(),
                "camera_points": n,
                "pass_50_5": bool(
                    abs(float(np.linalg.norm(cam_disp)) * 1000 - nominal_mm)
                    <= tolerance_mm
                ),
                "return_error_mm": round(
                    float(np.linalg.norm(back - start_tcp[:3, 3])) * 1000, 2
                ),
                "camera_return_mm": round(
                    float(np.linalg.norm(shift_between(start_cam, back_cam)))
                    * 1000,
                    2,
                ),
            }
            summary["moves"][name] = result
            run.say(f"{name}: {result}")
    except SafetyAbort as exc:
        run.say(f"ABORTED by a guard: {exc}")
        summary["aborted"] = str(exc)
    finally:
        embodiment.close()
        run.close()
        (out_dir / "summary.json").write_text(json.dumps(summary, indent=2))
    if "aborted" in summary:
        return

    # Camera-seen displacement vectors must keep the FK angles between
    # them: a rotation-free check that needs no extrinsics.
    names = [m[0] for m in moves]
    angle_rows = []
    for i, a in enumerate(names):
        for b in names[i + 1 :]:
            first, second = summary["moves"][a], summary["moves"][b]
            fk = vector_angle(first["fk_vector_mm"], second["fk_vector_mm"])
            cam = vector_angle(
                first["camera_vector_mm"], second["camera_vector_mm"]
            )
            angle_rows.append((a, b, round(fk, 1), round(cam, 1)))
            run_line = f"angle {a}/{b}: FK {fk:.1f} deg, camera {cam:.1f} deg"
            print(run_line)
            with open(out_dir / "console.txt", "a") as log:
                log.write(run_line + "\n")
    summary["angles_fk_vs_camera_deg"] = angle_rows
    summary["direction_residual_mm"] = dict(
        zip(
            names,
            direction_fit(
                [summary["moves"][n]["fk_vector_mm"] for n in names],
                [summary["moves"][n]["camera_vector_mm"] for n in names],
            ),
            strict=True,
        )
    )
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2))

    video = out_dir / "motion.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(run.video_path),
            "-c:v",
            "libx264",
            "-crf",
            "30",
            "-pix_fmt",
            "yuv420p",
            str(video),
        ],
        check=False,
    )
    if video.exists() and video.stat().st_size > 0:
        # Keep the large mp4v original out of the repository.
        shutil.move(str(run.video_path), raw_video_store / run.video_path.name)
    print(f"saved to {out_dir}")


def direction_fit(fk_vectors, camera_vectors) -> list[float]:
    """Per-move residual (mm) after the best rotation FK -> camera.

    With no extrinsics yet (A5), one rotation must map every FK
    displacement onto the camera-seen one; a large residual on a move
    means the camera saw it in the wrong direction (Kabsch fit).
    """
    a = np.asarray(fk_vectors, float)
    b = np.asarray(camera_vectors, float)
    u, _, vt = np.linalg.svd(a.T @ b)
    flip = np.diag([1.0, 1.0, np.sign(np.linalg.det(u @ vt))])
    rotation = u @ flip @ vt
    return np.round(np.linalg.norm(a @ rotation - b, axis=1), 2).tolist()


def reanalyse(out_dir: Path, intrinsics: np.ndarray) -> None:
    """Recompute the camera displacements from a run's saved depth.

    No robot: reads depth_start.npz and depth_<move>.npz (every move
    starts from the start pose, back within 0.06 mm) and adds
    ``camera_reanalysis`` to summary.json, keeping the live values.
    """
    summary = json.loads((out_dir / "summary.json").read_text())

    def load(name: str) -> np.ndarray:
        depth = np.load(out_dir / f"depth_{name}.npz")["depth"]
        return hand_points(depth, intrinsics)

    start_cam = load("start")
    rows = {}
    for name, _, _ in moves:
        shift = shift_between(start_cam, load(name)) * 1000
        rows[name] = {
            "camera_displacement_mm": round(float(np.linalg.norm(shift)), 2),
            "camera_vector_mm": np.round(shift, 1).tolist(),
            "fk_displacement_mm": summary["moves"][name]["fk_displacement_mm"],
        }
    names = [m[0] for m in moves]
    residual = direction_fit(
        [summary["moves"][n]["fk_vector_mm"] for n in names],
        [rows[n]["camera_vector_mm"] for n in names],
    )
    for name, value in zip(names, residual, strict=True):
        rows[name]["direction_residual_mm"] = value
        distance = rows[name]["camera_displacement_mm"]
        rows[name]["pass_50_5"] = bool(
            abs(distance - nominal_mm) <= tolerance_mm
        )
        print(f"{name}: {rows[name]}")
    summary["camera_reanalysis"] = {
        "hand_window_m": hand_window_m,
        "intrinsics": np.asarray(intrinsics).round(4).tolist(),
        "moves": rows,
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2))
    with open(out_dir / "console.txt", "a") as log:
        log.write(
            f"\n--- reanalysis from saved depth, window {hand_window_m} m\n"
        )
        for name in names:
            log.write(f"{name}: {rows[name]}\n")


def vector_angle(first, second) -> float:
    a, b = np.asarray(first, float), np.asarray(second, float)
    cos = a @ b / (np.linalg.norm(a) * np.linalg.norm(b))
    return math.degrees(math.acos(max(-1.0, min(1.0, float(cos)))))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--reanalyse",
        type=Path,
        help="recompute from this run folder's depth (no robot)",
    )
    parser.add_argument(
        "--intrinsics-from",
        type=Path,
        help="summary.json holding the 640x480 colour intrinsics",
    )
    parser.add_argument(
        "--suffix",
        default="",
        help="appended to the run folder name, e.g. _attempt3",
    )
    args = parser.parse_args()
    if args.reanalyse:
        source = args.intrinsics_from or args.reanalyse / "summary.json"
        reanalyse(
            args.reanalyse,
            np.asarray(json.loads(source.read_text())["intrinsics"]),
        )
    else:
        main(args.suffix)
