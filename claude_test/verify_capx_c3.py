# Purpose: spec C3 (issue #61, user decisions 2026-12-17): `capx` on Opus
# 5.5 picks up the orange cube, lifts it, holds it at least 2 s, moves it
# 30 mm along base +y or -y (alternating, as in B09) and sets it down.
# 10 trials, at most 30 LLM calls and 900 s each, operator present. The
# LLM sees the RealSense and a 480 px top_mid (attempt 1: HTTP 413).
# Per trial: CaP-X home, before frames (3 HikVision + RealSense colour and
# depth) and the cube position (SAM3 + depth + calibration, top-face
# centre), the CLI in a pty with the gate answered, an RTDE csv and a
# 3-camera mp4 during the run, then the arm is released and lifted
# straight up and sent home, after frames and the cube position again.
# Success, two stages (user decision):
#   lift_hold: after the first low point, the TCP rose at least 30 mm and
#     stayed within 5 mm of one height for at least 2 s, and the cube
#     left its spot (moved at least 15 mm);
#   move: the cube ended 30 +/- 10 mm along the instructed direction and
#     within 10 mm across it.
# Records into docs/verification/<date>_capx_C3_pick/trialNN/: cli_log.txt,
# before/after jpgs, depth npz/png, motion.mp4, hold_frame.jpg, rtde.csv,
# turns.md, usage.json, inspect_log.json, summary.json; results.json.
# THIS SCRIPT MOVES THE ROBOT AND SPENDS ANTHROPIC API CREDIT.
#   (set -a; . ./.env; set +a; .venv/bin/python claude_test/verify_capx_c3.py --trials 1)
# ruff: noqa: E501 (claude_test waiver)
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

os.environ.setdefault("C1_MODEL", "anthropic/claude-opus-5-5")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import cv2  # noqa: E402
import inspect_robots_ur7e_capx.embodiment as embodiment_module  # noqa: E402
import numpy as np  # noqa: E402
import recover_from_stop  # noqa: E402
import verify_capx_c1 as c1  # noqa: E402
import verify_follower as vf  # noqa: E402
from rtde_receive import RTDEReceiveInterface  # noqa: E402
from verify_agent import (  # noqa: E402
    Cameras,
    Sampler,
    bin_dir,
    camera_lag_margin_s,
    log_summary,
)
from verify_keyboard_teleop import repo_dir, robot_ip, today  # noqa: E402

model = c1.model
# User decision 2026-12-18 after attempt 1 (HTTP 413, request too large):
# the LLM sees the RealSense and top_mid only, top_mid downscaled to the
# policy's default ceiling_image_width (480 px). All three ceiling cameras
# are still recorded here for motion.mp4.
llm_ceiling_cameras = "top_mid"
max_llm_calls = 30
run_timeout_s = 900.0
control_hz = 20
max_steps = int(run_timeout_s * control_hz)
move_mm = 30.0
move_tolerance_mm = 10.0
across_tolerance_mm = 10.0
lift_min_m = 0.030
hold_band_m = 0.005
hold_min_s = 2.0
cube_moved_min_mm = 15.0
low_band_m = 0.010
min_cube_score = 0.5
top_face_band_m = embodiment_module.top_face_band_m
clear_z_m = 0.12
lift_z_m = 0.15
lift_speed_m_s = 0.05
lift_accel_m_s2 = 0.1
recorder_fps = c1.StackRecorder.fps
rtsp_lag_s = 1.0
safety_normal = 1
extrinsics_file = repo_dir / "docs/calibration/realsense_camera_to_base.json"
extrinsics = np.array(json.loads(extrinsics_file.read_text())["camera_to_base"])
# C3_SERIES names a later series (user decision 2026-12-18: one folder
# per model for the repeat, e.g. "_opus_r2", "_sonnet").
out_root = (
    repo_dir
    / "docs"
    / "verification"
    / f"{today}_capx_C3_pick{os.environ.get('C3_SERIES', '')}"
)
c1.run_timeout_s = run_timeout_s  # run_cli reads it from its module


def instruction_for(sign):
    axis = "+y" if sign > 0 else "-y"
    return (
        "주황색 큐브를 집어 5 cm 들어 올린 채 2초 이상 유지한 뒤, "
        f"base 좌표계 {axis} 방향으로 30 mm 옮겨 매트 위에 내려놓고 "
        "그리퍼를 연 다음, 팔을 5 cm 들어 올리고 끝내라."
    )


def cli_argv(instruction, log_dir):
    return [
        str(bin_dir / "inspect-robots"),
        "run",
        "--instruction",
        instruction,
        "--policy",
        "ur7e_capx",
        "-P",
        f"model={model}",
        "-P",
        f"max_llm_calls={max_llm_calls}",
        "--embodiment",
        "ur7e_capx",
        "-E",
        f"hikvision={llm_ceiling_cameras}",
        "-E",
        f"extrinsics_file={extrinsics_file}",
        "--max-steps",
        str(max_steps),
        "--log-dir",
        str(log_dir),
        "--store-frames",
    ]


def start_ik_server(log_path):
    """The UR7e IK server with the full CaP-X box (no 50 mm test box)."""
    if c1.port_open(c1.ik_port):
        raise SystemExit(
            f"an IK server already runs on {c1.ik_port}; stop it (it may carry the C1 box)"
        )
    log = open(log_path, "w")
    proc = subprocess.Popen(
        [str(bin_dir / "ur7e-ik-server")], stdout=log, stderr=subprocess.STDOUT
    )
    deadline = time.monotonic() + 20
    while not c1.port_open(c1.ik_port):
        if proc.poll() is not None or time.monotonic() > deadline:
            raise RuntimeError(f"IK server did not start; see {log_path}")
        time.sleep(0.2)
    print(f"IK server started on {c1.ik_port} (no test box)")
    return proc


def cube_position(sam3, out_dir, label):
    """Cube top-face centre (base m), yaw and score from one RealSense frame."""
    from inspect_robots_ur7e_capx.realsense import RealSenseCamera

    camera = RealSenseCamera()
    camera.connect()
    try:
        frame = camera.read()
        k = camera.intrinsics.copy()
    finally:
        camera.disconnect()
    color, depth = frame.color, frame.depth_m()
    cv2.imwrite(
        str(out_dir / f"{label}_realsense.jpg"),
        cv2.cvtColor(color, cv2.COLOR_RGB2BGR),
    )
    np.savez_compressed(out_dir / f"depth_{label}.npz", depth=depth, K=k)
    results = sam3.segment(color, "orange cube")
    if not results:
        return {"found": False}
    best = max(results, key=lambda r: r["score"])
    mask = np.asarray(best["mask"], dtype=bool)
    shown = cv2.cvtColor(color, cv2.COLOR_RGB2BGR)
    shown[mask] = (0.55 * shown[mask] + 0.45 * np.array([0, 255, 0])).astype(
        np.uint8
    )
    cv2.imwrite(str(out_dir / f"{label}_cube_mask.jpg"), shown)
    vs, us = np.nonzero(mask & (depth > 0))
    if best["score"] < min_cube_score or not len(us):
        return {"found": False, "score": round(float(best["score"]), 3)}
    z = depth[vs, us]
    cam = np.stack(
        [
            (us - k[0, 2]) * z / k[0, 0],
            (vs - k[1, 2]) * z / k[1, 1],
            z,
            np.ones_like(z),
        ]
    )
    base = (extrinsics @ cam)[:3].T
    top_z = float(np.percentile(base[:, 2], 95))
    top = base[base[:, 2] >= top_z - top_face_band_m]
    (cx, cy), (w, h), angle = cv2.minAreaRect(top[:, :2].astype(np.float32))
    return {
        "found": True,
        "score": round(float(best["score"]), 3),
        # From trial 6 on: the 2nd-98th percentile midpoint; the median
        # leans toward the camera (analyse_c3_cube_centre.py).
        "centre_m": [
            round(float(np.percentile(top[:, axis], [2, 98]).mean()), 4)
            for axis in (0, 1)
        ],
        "median_m": [
            round(float(np.median(top[:, 0])), 4),
            round(float(np.median(top[:, 1])), 4),
        ],
        "top_z_m": round(top_z, 4),
        "top_points": int(len(top)),
        "yaw_deg": round(float(angle), 1),
    }


def redact_gpu_host(path):
    """Hide the perception server's address (the repository is public)."""
    for name in ("CAPX_SAM3_URL", "CAPX_GRASPNET_URL"):
        host = urlsplit(os.environ.get(name, "")).hostname
        if host and host not in ("127.0.0.1", "localhost"):
            path.write_text(path.read_text().replace(host, "<gpu-host>"))


def hold_analysis(rows):
    """Lift and hold after the first low point, from the RTDE TCP samples."""
    if len(rows) < 2:
        return {"hold_s": 0.0}
    t = np.array([r[0] for r in rows])
    z = np.array([r[3][2] for r in rows])
    z_low = float(z.min())
    first_low = int(np.argmax(z <= z_low + low_band_m))
    best = (0.0, None, None)
    start = None
    lifted = False
    for i in range(first_low, len(z)):
        if z[i] < z[first_low] + lift_min_m:
            if lifted and z[i] < z_low + low_band_m:
                break  # descended again after the lift: the place
            start = None
            continue
        lifted = True
        if start is None or abs(z[i] - z[start]) > hold_band_m:
            start = i
        duration = t[i] - t[start]
        if duration > best[0]:
            best = (float(duration), start, i)
    hold_s, i0, i1 = best
    return {
        "grasp_low_z_m": round(float(z[first_low]), 4),
        "grasp_low_t_s": round(float(t[first_low] - t[0]), 2),
        "hold_s": round(hold_s, 2),
        "hold_z_m": round(float(z[i0]), 4) if i0 is not None else None,
        "hold_mid_t": float((t[i0] + t[i1]) / 2) if i0 is not None else None,
        "lift_m": round(float(z[i0] - z[first_low]), 4)
        if i0 is not None
        else None,
    }


def release_and_clear():
    """After the CLI: open the gripper, lift straight up, then home.

    The CLI releases the robot when it exits; the arm may stand low next
    to the cube. Opening first sets a held cube down where it is; the lift
    keeps the home moveJ (a long joint6 turn) away from the mat.
    """
    receive = RTDEReceiveInterface(robot_ip)
    safety = receive.getSafetyMode()
    receive.disconnect()
    if safety != safety_normal:
        # Trial 2 (2026-12-18): a follower move_l during a protective stop
        # hung the script; leave the arm for the operator instead.
        return {
            "skipped": f"safety mode {safety}; the operator must release it"
        }
    robot = vf.make_robot_from_config(vf.make_config())
    robot.connect()
    note = {}
    try:
        driver = robot.driver
        note["gripper_raw_before"] = driver.gripper_position()
        note["object_detected"] = bool(driver.gripper_object_detected())
        if note["object_detected"]:
            driver.gripper_open()
        tcp = list(driver.tcp_pose())
        note["tcp_after_run_m"] = [round(v, 4) for v in tcp[:3]]
        if tcp[2] < clear_z_m:
            driver.move_l(
                tcp[:2] + [lift_z_m] + tcp[3:], lift_speed_m_s, lift_accel_m_s2
            )
            note["lifted"] = True
    finally:
        robot.disconnect()
    c1.go_home()
    return note


def hold_frame(video_path, start_monotonic, hold_mid, out_path):
    if hold_mid is None:
        return False
    index = int((hold_mid + rtsp_lag_s - start_monotonic) * recorder_fps)
    cap = cv2.VideoCapture(str(video_path))
    cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, index))
    ok, frame = cap.read()
    cap.release()
    if ok:
        cv2.imwrite(str(out_path), frame)
    return bool(ok)


def one_trial(receive, cams, sam3, number):
    name = f"trial{number:02d}"
    out_dir = out_root / name
    out_dir.mkdir(parents=True, exist_ok=True)
    cams.out_dir = out_dir
    sign = 1 if number % 2 else -1
    instruction = instruction_for(sign)
    print(f"\n--- {name}: {instruction}")
    c1.go_home()
    time.sleep(1.0)
    before_cube = cube_position(sam3, out_dir, "before")
    print(f"  cube before: {before_cube}")
    if not before_cube["found"]:
        return {"trial": name, "skipped": "cube not found before the trial"}
    target_y = before_cube["centre_m"][1] + sign * move_mm / 1000
    if not c1_box_ok(before_cube["centre_m"][0], target_y):
        return {
            "trial": name,
            "skipped": f"target y {target_y:.3f} outside the box",
        }
    cams.grab("before")
    log_dir = Path(f"/tmp/ur7e_capx_c3_logs/{name}_{time.strftime('%H%M%S')}")
    log_dir.mkdir(parents=True, exist_ok=True)
    recorder = c1.StackRecorder(cams, out_dir / "motion.mp4")
    recorder_start = time.monotonic()
    sampler = Sampler()

    def judge():
        return hold_analysis(sampler.rows)["hold_s"] >= hold_min_s

    started = time.monotonic()
    result = c1.run_cli(out_dir, cli_argv(instruction, log_dir), judge)
    seconds = time.monotonic() - started
    time.sleep(camera_lag_margin_s)
    rows = sampler.stop()
    cleanup = release_and_clear()
    if "skipped" in cleanup:
        print(f"  cleanup skipped: {cleanup['skipped']}")
    time.sleep(camera_lag_margin_s)
    cams.grab("after")
    video_frames = recorder.stop()
    after_cube = cube_position(sam3, out_dir, "after")
    print(f"  cube after: {after_cube}")
    with open(out_dir / "rtde.csv", "w") as csv:
        csv.write(
            "t_s,x_m,y_m,z_m,"
            + ",".join(f"j{i}_deg" for i in range(1, 7))
            + "\n"
        )
        for r in rows:
            values = [r[0] - rows[0][0], *r[3], *r[1]]
            csv.write(",".join(f"{v:.4f}" for v in values) + "\n")
    hold = hold_analysis(rows)
    hold["frame_saved"] = hold_frame(
        out_dir / "motion.mp4",
        recorder_start,
        hold.pop("hold_mid_t"),
        out_dir / "hold_frame.jpg",
    )
    plain = c1.ansi.sub(
        "", (out_dir / "cli_log.txt").read_text(errors="replace")
    )
    outcome = re.findall(r"outcome: ([^\r\n]*)", plain)
    logs = sorted(log_dir.glob("*.json"))
    usage, turns, events = {}, 0, {}
    if logs:
        shutil.copy(logs[-1], out_dir / "inspect_log.json")
        redact_gpu_host(out_dir / "inspect_log.json")
        usage = log_summary(logs[-1])
        turns, _ = c1.write_turns(out_dir, logs[-1])
        events = c1.guard_events(logs[-1])
    (out_dir / "usage.json").write_text(json.dumps(usage, indent=2))
    seen = c1.save_seen_realsense(log_dir, out_dir)
    moved = None
    if after_cube.get("found"):
        d = (
            np.array(after_cube["centre_m"]) - np.array(before_cube["centre_m"])
        ) * 1000
        moved = {
            "dx_mm": round(float(d[0]), 1),
            "dy_mm": round(float(d[1]), 1),
            "norm_mm": round(float(np.linalg.norm(d)), 1),
        }
    cube_left = bool(moved) and moved["norm_mm"] >= cube_moved_min_mm
    lift_hold = (
        hold["hold_s"] >= hold_min_s
        and hold["lift_m"] is not None
        and hold["lift_m"] >= lift_min_m
        and cube_left
    )
    move_ok = (
        bool(moved)
        and abs(sign * moved["dy_mm"] - move_mm) <= move_tolerance_mm
        and abs(moved["dx_mm"]) <= across_tolerance_mm
    )
    summary = {
        "trial": name,
        "instruction": instruction,
        "direction": "+y" if sign > 0 else "-y",
        "model": model,
        "cube_before": before_cube,
        "cube_after": after_cube,
        "cube_moved": moved,
        "hold": hold,
        "lift_hold": lift_hold,
        "move_ok": move_ok,
        "outcome": outcome[-1] if outcome else None,
        "llm_turns": turns,
        "usage": usage,
        "cost_usd_estimate": round(c1.cost_usd(usage), 4),
        "guard_events": events,
        "policy_errors": [
            e.get("message")
            for e in events.get("errors", [])
            if e.get("type") != "SafetyAbort"
        ],
        "model_failures": c1.model_failures(out_dir),
        "cleanup": cleanup,
        "seconds": round(seconds, 1),
        "cli": result,
        "realsense_seen_frames": seen,
        "motion_video_frames": video_frames,
        "safety_mode": receive.getSafetyMode(),
    }
    (out_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False)
    )
    print(
        f"  {name}: lift_hold {lift_hold} (hold {hold['hold_s']} s, lift {hold['lift_m']} m), "
        f"move {move_ok} {moved}, outcome {summary['outcome']}, turns {turns}, "
        f"~${summary['cost_usd_estimate']}, {summary['seconds']} s, cleanup {cleanup}"
    )
    return summary


def c1_box_ok(x, y):
    from inspect_robots_ur7e_capx.embodiment import capx_x_m, capx_y_m

    return capx_x_m[0] <= x <= capx_x_m[1] and capx_y_m[0] <= y <= capx_y_m[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--trials", type=int, default=10)
    parser.add_argument("--first", type=int, default=1)
    parser.add_argument(
        "--stop-on-stop",
        action="store_true",
        help="end the series on a protective stop instead of releasing it",
    )
    args = parser.parse_args()
    if not os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit("ANTHROPIC_API_KEY is not set (load .env)")
    if os.environ.get("IP"):
        os.environ.setdefault(
            "CAPX_SAM3_URL", f"http://{os.environ['IP']}:17042"
        )
        # GraspNet off (see ur7e_capx policy.py):
        # os.environ.setdefault(
        #     "CAPX_GRASPNET_URL", f"http://{os.environ['IP']}:17044"
        # )
    from inspect_robots_capx._servers import Sam3Client

    sam3 = Sam3Client(os.environ["CAPX_SAM3_URL"])
    out_root.mkdir(parents=True, exist_ok=True)
    ik = start_ik_server(out_root / "ik_server.log")
    receive = RTDEReceiveInterface(robot_ip, 125.0)
    cams = Cameras(out_root)
    results_path = out_root / "results.json"
    results = (
        json.loads(results_path.read_text()) if results_path.exists() else []
    )
    try:
        for number in range(args.first, args.first + args.trials):
            summary = one_trial(receive, cams, sam3, number)
            results = [r for r in results if r["trial"] != summary["trial"]] + [
                summary
            ]
            results_path.write_text(
                json.dumps(results, indent=2, ensure_ascii=False)
            )
            if "skipped" in summary:
                print(f"  stopping: {summary['skipped']}")
                break
            if summary["safety_mode"] != safety_normal:
                if args.stop_on_stop:
                    print("robot not in normal safety mode; stopping")
                    break
                # User decision 2026-12-18: release a protective stop
                # without asking, go home and carry on.
                print("  protective stop: releasing it and going home")
                try:
                    summary["recovery"] = recover_from_stop.recover()
                except recover_from_stop.RecoveryError as error:
                    summary["recovery"] = {"error": str(error)}
                    print(f"  recovery failed: {error}; stopping")
                    break
                finally:
                    results_path.write_text(
                        json.dumps(results, indent=2, ensure_ascii=False)
                    )
                print("  recovered:", summary["recovery"])
    finally:
        cams.close()
        receive.disconnect()
        ik.terminate()
        ik.wait(timeout=10)
    done = [r for r in results if "skipped" not in r]
    print(
        f"\nC3 trials recorded: {len(done)}, lift_hold {sum(r['lift_hold'] for r in done)}, "
        f"move {sum(r['move_ok'] for r in done)}"
    )
    return True


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
