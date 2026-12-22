# Purpose: Task 32 (issue #68, user decisions 2026-12-21): `capx` moves
# the brown glass bottle (BT1040-100, no lid: 55 mm across, about 94 mm
# tall, neck about 38-40 mm) from the orange mount it stands in to the
# empty one (docs/objects/reagent_bottle_tile_L1_v1_tile.step: 90 x 90 x
# 29 mm, pocket 25 mm deep, 57 mm at its narrowest, funnel to 67 mm). The
# mounts stay where the operator put them (touching, A at y -0.065, B
# at -0.155); the instruction states the goal only and is the same in both directions. 10 trials per model
# (C1_MODEL), at most 30 LLM calls and 900 s each, as in C3.
# Per trial: the bottle and the mounts are measured with the arm moved
# aside (at CaP-X home the fingers hide the neck), the CLI runs with the
# gate answered while RTDE and three ceiling cameras record, the arm is
# cleared, and the scene is measured aside again.
# Success, two stages:
#   pick: after the first low point the TCP rose at least 40 mm (the
#     pocket is 25 mm deep), and the bottle is no longer in its mount;
#   place: the bottle stands in the other mount: that mount is the
#     nearest reference within 25 mm of the bottle's top centre (the loose
#     mounts drift about 1 cm; first 10 mm), and its top is within 10 mm
#     of the seated height (resting on the rim reads about 25 mm higher).
# Glass: the cleanup opens the gripper on a held bottle only when the TCP
# is at most 20 mm above that trial's grasp point (the bottle drops at
# most 2 cm); otherwise the arm keeps holding it and the series stops for
# the operator. A protective stop is unlocked (user decision 2026-12-18)
# and then the same rule applies, instead of recover_from_stop.recover(),
# which always opens.
# Records into docs/verification/<date>_capx_bottle<series>/trialNN/.
#   --measure [--aside]: perception only (with --aside, one slow move).
# THE DEFAULT MODE MOVES THE ROBOT AND SPENDS ANTHROPIC API CREDIT.
#   (set -a; . ./.env; set +a; C1_MODEL=anthropic/claude-sonnet-5-5 \
#    .venv/bin/python claude_test/verify_capx_bottle.py --series _pilot --trials 2)
# ruff: noqa: E501 (claude_test waiver)
import argparse
import json
import os
import re
import shutil
import sys
import time
from pathlib import Path

os.environ.setdefault("C1_MODEL", "anthropic/claude-opus-5-5")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import cv2  # noqa: E402
import numpy as np  # noqa: E402
import recover_from_stop  # noqa: E402
import verify_capx_c3 as c3  # noqa: E402
from rtde_receive import RTDEReceiveInterface  # noqa: E402
from verify_agent import (  # noqa: E402
    Cameras,
    Sampler,
    camera_lag_margin_s,
    log_summary,
)
from verify_keyboard_teleop import repo_dir, robot_ip, today  # noqa: E402

c1 = c3.c1
model = c3.model

bottle_prompt = "brown glass bottle"
mount_prompt = "orange square block"
min_score = 0.5
# The top of an object is the 95th percentile of its point heights and
# the band below it, as in C3 (`top_face_band_m`).
top_band_m = c3.top_face_band_m
profile_step_m = 0.005
mount_size_m = 0.090
mount_height_m = 0.029
pocket_floor_m = 0.004
bottle_diameter_m = 0.055
bottle_height_m = 0.112
gripper_stroke_m = 0.050
extrinsics = c3.extrinsics
# The operator moved the mounts on 2026-12-21 after the first pre-check
# had mount B 2 mm past the box edge y -0.25; they now touch along y.
# Measured with the arm aside (`2026-12-21_capx_bottle_precheck_moved/`):
# mount A from the bottle's top centre while it stands there, mount B
# from its empty top face (90.9 mm apart for the 90 mm tiles), and the
# seated top height in A. B's face reads 5 mm lower than the A+B face,
# within the height tolerance.
# After the Opus pilot: the closed fingers centre the bottle along base y
# (C3), and the TCP there put B at y -0.1612 (grasp, trial 2) and -0.1623
# (place, trial 1); the empty-face value -0.1554 sat 6-7 mm toward +y.
# B now comes from those TCPs; A's TCPs (-0.0641, -0.0620) agree with the
# bottle-top value kept for it.
mount_centres_m = {"A": (0.4843, -0.0645), "B": (0.4880, -0.1617)}
seated_top_z_m = 0.0907
# Opus series trial 3 (2026-12-21) was skipped with the bottle seated in
# A: lifting the bottle out of the tight pocket (1 mm play) drags the
# loose mounts, and after four moves A read 10 mm toward +y and B 8-10 mm
# toward -y. The mount is now the nearest reference within 25 mm (the
# mounts stand about 100 mm apart), and seated means the top height
# within 10 mm (resting on the rim reads about 25 mm higher).
seated_xy_tolerance_m = 0.025
seated_z_tolerance_m = 0.010
lift_min_m = 0.040
low_band_m = c3.low_band_m
release_above_grasp_m = 0.020
# Opus series trial 4 (2026-12-21): after a protective stop the Hand-E
# read raw 45 (about 41 mm, the neck) without its object flag, and the
# cleanup lifted the arm and went home with the bottle held by friction.
# A finger position between open and closed on nothing now counts as
# holding. Open reads raw 3; the 40 mm neck about 45-51 of 255.
gripper_open_raw_max = 10
gripper_empty_closed_raw_min = 200
instruction = (
    "갈색 유리병을 지금 꽂혀 있는 주황색 마운트에서 집어, "
    "비어 있는 주황색 마운트에 꽂아 넣은 뒤 그리퍼를 열고 "
    "팔을 5 cm 들어 올리고 끝내라."
)


def realsense_frame():
    from inspect_robots_ur7e_capx.realsense import RealSenseCamera

    camera = RealSenseCamera()
    camera.connect()
    try:
        frame = camera.read()
        k = camera.intrinsics.copy()
    finally:
        camera.disconnect()
    return frame.color, frame.depth_m(), k


def base_points(mask, depth, k):
    vs, us = np.nonzero(mask & (depth > 0))
    z = depth[vs, us]
    cam = np.stack(
        [
            (us - k[0, 2]) * z / k[0, 0],
            (vs - k[1, 2]) * z / k[1, 1],
            z,
            np.ones_like(z),
        ]
    )
    return (extrinsics @ cam)[:3].T


def top_of(points):
    """Top height, top-band centre (2nd-98th percentile midpoint) and extent."""
    top_z = float(np.percentile(points[:, 2], 95))
    top = points[points[:, 2] >= top_z - top_band_m]
    low, high = np.percentile(top[:, :2], [2, 98], axis=0)
    return {
        "top_z_m": round(top_z, 4),
        "centre_m": [round(float(v), 4) for v in (low + high) / 2],
        "extent_mm": [round(float(v) * 1000, 1) for v in high - low],
        "top_points": int(len(top)),
    }


def width_profile(points):
    """Width along base x (across the camera's view) in height bins.

    The camera looks along +y, so the silhouette across x spans the full
    diameter of a round object at every height.
    """
    rows = []
    z0, z1 = np.percentile(points[:, 2], [2, 98])
    for z in np.arange(z0, z1, profile_step_m):
        band = points[(points[:, 2] >= z) & (points[:, 2] < z + profile_step_m)]
        if len(band) < 20:
            continue
        x2, x98 = np.percentile(band[:, 0], [2, 98])
        rows.append(
            {
                "z_m": round(float(z + profile_step_m / 2), 4),
                "width_mm": round(float(x98 - x2) * 1000, 1),
                "points": int(len(band)),
            }
        )
    return rows


def overlay(color_bgr, mask, colour):
    color_bgr[mask] = (0.55 * color_bgr[mask] + 0.45 * np.array(colour)).astype(
        np.uint8
    )


def measure_scene(sam3, out_dir, label):
    """Bottle and mount positions from one RealSense frame (no motion)."""
    color, depth, k = realsense_frame()
    shown = cv2.cvtColor(color, cv2.COLOR_RGB2BGR)
    cv2.imwrite(str(out_dir / f"{label}_realsense.jpg"), shown)
    np.savez_compressed(out_dir / f"depth_{label}.npz", depth=depth, K=k)
    scene = {"bottle": {"found": False}, "mounts": []}
    bottles = [
        r for r in sam3.segment(color, bottle_prompt) if r["score"] >= min_score
    ]
    if bottles:
        best = max(bottles, key=lambda r: r["score"])
        mask = np.asarray(best["mask"], dtype=bool)
        points = base_points(mask, depth, k)
        if len(points):
            overlay(shown, mask, (0, 255, 0))
            scene["bottle"] = {
                "found": True,
                "score": round(float(best["score"]), 3),
                **top_of(points),
                "profile": width_profile(points),
            }
    for result in sam3.segment(color, mount_prompt):
        if result["score"] < min_score:
            continue
        mask = np.asarray(result["mask"], dtype=bool)
        points = base_points(mask, depth, k)
        if not len(points):
            continue
        overlay(shown, mask, (255, 0, 255))
        scene["mounts"].append(
            {"score": round(float(result["score"]), 3), **top_of(points)}
        )
    cv2.imwrite(str(out_dir / f"{label}_masks.jpg"), shown)
    return scene


def make_sam3():
    if os.environ.get("IP"):
        os.environ.setdefault(
            "CAPX_SAM3_URL", f"http://{os.environ['IP']}:17042"
        )
    from inspect_robots_capx._servers import Sam3Client

    return Sam3Client(os.environ["CAPX_SAM3_URL"])


def move_tcp(xyz):
    """Slow straight move of the TCP, orientation kept (operator present)."""
    robot = c3.vf.make_robot_from_config(c3.vf.make_config())
    robot.connect()
    try:
        tcp = list(robot.driver.tcp_pose())
        robot.driver.move_l(
            list(xyz) + tcp[3:], c3.lift_speed_m_s, c3.lift_accel_m_s2
        )
        return [round(v, 4) for v in robot.driver.tcp_pose()[:3]]
    finally:
        robot.disconnect()


# At CaP-X home the TCP stands over the first mount and the fingers hide
# the bottle neck from the RealSense; this pose clears the view.
aside_tcp_m = (0.60, -0.02, 0.20)


def where_is(bottle, refs=None):
    """The mount the bottle is seated in, or None.

    The mount is the nearest reference within the xy tolerance; seated
    means the top within the height tolerance of the seated height.
    """
    refs = refs or mount_centres_m
    if not bottle.get("found"):
        return None
    xy = np.array(bottle["centre_m"])
    name, off = min(
        (
            (name, float(np.linalg.norm(xy - np.array(centre))))
            for name, centre in refs.items()
        ),
        key=lambda item: item[1],
    )
    seated = abs(bottle["top_z_m"] - seated_top_z_m) <= seated_z_tolerance_m
    return name if off <= seated_xy_tolerance_m and seated else None


def offsets(bottle, refs=None):
    """Bottle top offsets from each mount centre and the seated height."""
    refs = refs or mount_centres_m
    if not bottle.get("found"):
        return None
    xy = np.array(bottle["centre_m"])
    return {
        name: {
            "xy_mm": round(float(np.linalg.norm(xy - np.array(c))) * 1000, 1),
            "dz_mm": round((bottle["top_z_m"] - seated_top_z_m) * 1000, 1),
        }
        for name, c in refs.items()
    }


# User decision 2026-12-21: the mounts stay loose ("zero-shot") and the
# series stops once a mount leaves the safe space. Each aside measurement
# moves the references to where the mounts read now (the seated bottle's
# top centre for its mount, the empty mount's top face for the other),
# and a mount centre outside the TCP box stops the series. An empty
# mount whose face is not found keeps its last reference: with the
# bottle in B, nearer the camera, A's face lies behind it. A square face is 80-95 x 80-100 mm across (86-91 mm
# read so far); masks of both mounts together read about 150 mm in y.
face_extent_mm = ((80.0, 95.0), (80.0, 100.0))


def empty_face(scene, centre):
    """Top-face centre of the empty mount nearest ``centre``, or None."""
    best = None
    for mount in scene.get("mounts", []):
        (x_low, x_high), (y_low, y_high) = face_extent_mm
        width, depth = mount["extent_mm"]
        if not (x_low <= width <= x_high and y_low <= depth <= y_high):
            continue
        off = float(np.linalg.norm(np.array(mount["centre_m"]) - centre))
        if off <= seated_xy_tolerance_m and (best is None or off < best[1]):
            best = (mount["centre_m"], off)
    return None if best is None else best[0]


def update_refs(refs, scene):
    """Move the mount references to this scene; report what is unsafe."""
    occupied = where_is(scene["bottle"], refs)
    note = {"occupied": occupied}
    if occupied:
        refs[occupied] = tuple(scene["bottle"]["centre_m"])
    missing = []
    for name in refs:
        if name == occupied:
            continue
        face = empty_face(scene, np.array(refs[name]))
        if face is None:
            missing.append(name)
        else:
            refs[name] = tuple(face)
    note["refs"] = {name: list(centre) for name, centre in refs.items()}
    note["outside"] = [
        name for name, (x, y) in refs.items() if not c3.c1_box_ok(x, y)
    ]
    note["face_not_found"] = missing
    stop = []
    if note["outside"]:
        stop.append(f"mount {', '.join(note['outside'])} left the TCP box")
    note["stop"] = "; ".join(stop)
    return note


def load_refs(out_root, seed):
    """References saved by this series, else ``seed``, else the constants."""
    for path in (out_root / "mounts.json", seed):
        if path and Path(path).exists():
            saved = json.loads(Path(path).read_text())
            return (
                {k: tuple(v) for k, v in saved["refs"].items()},
                saved.get("history", [])
                if path == out_root / "mounts.json"
                else [],
            )
    return dict(mount_centres_m), []


def measure_aside(sam3, out_dir, label):
    """Arm aside, one scene measurement, home again."""
    tcp = move_tcp(aside_tcp_m)
    try:
        scene = measure_scene(sam3, out_dir, label)
    finally:
        c1.go_home()
    scene["aside_tcp_m"] = tcp
    return scene


def lift_analysis(rows):
    """Grasp point and the rise after it, from the RTDE TCP samples.

    The grasp is the lowest point of the first stay within 10 mm of the
    lowest TCP height;
    the rise is the highest point before the TCP comes back down to that
    height (the place, both mounts being the same height).
    """
    if len(rows) < 2:
        return {"lift_m": None, "grasp_low_z_m": None}
    t = np.array([r[0] for r in rows])
    z = np.array([r[3][2] for r in rows])
    first_in_band = int(np.argmax(z <= z.min() + low_band_m))
    # The grasp is the lowest point of that first stay in the low band.
    left = np.nonzero(z[first_in_band:] > z.min() + low_band_m)[0]
    band_end = first_in_band + (int(left[0]) if len(left) else len(z))
    first_low = first_in_band + int(np.argmin(z[first_in_band:band_end]))
    end = len(z)
    risen = False
    for i in range(first_low, len(z)):
        if z[i] >= z[first_low] + lift_min_m:
            risen = True
        elif risen and z[i] <= z[first_low] + low_band_m:
            end = i
            break
    peak = first_low + int(np.argmax(z[first_low:end]))
    return {
        "grasp_low_z_m": round(float(z[first_low]), 4),
        "grasp_low_t_s": round(float(t[first_low] - t[0]), 2),
        "grasp_tcp_m": [round(float(v), 4) for v in rows[first_low][3]],
        "lift_m": round(float(z[peak] - z[first_low]), 4),
        "lift_peak_t": float(t[peak]),
        "place_low_t_s": round(float(t[end] - t[0]), 2)
        if end < len(z)
        else None,
        "place_tcp_m": [round(float(v), 4) for v in rows[end][3]]
        if end < len(z)
        else None,
    }


def unlock_if_stopped():
    receive = RTDEReceiveInterface(robot_ip)
    try:
        mode = receive.getSafetyMode()
        if mode == c3.safety_normal:
            return {"safety_mode": mode}
        if mode != recover_from_stop.safety_protective_stop:
            return {"safety_mode": mode, "error": "not a protective stop"}
        reply = recover_from_stop.dashboard("unlock protective stop")
        deadline = time.monotonic() + recover_from_stop.unlock_wait_s
        while receive.getSafetyMode() != c3.safety_normal:
            if time.monotonic() > deadline:
                return {
                    "safety_mode": receive.getSafetyMode(),
                    "error": "still stopped",
                }
            time.sleep(0.2)
        return {"safety_mode": mode, "unlocked": reply}
    finally:
        receive.disconnect()


def clear_arm(grasp_low_z):
    """After the CLI: unlock a stop, release the bottle if it is low, home.

    Returns a note; ``held_in_air`` means the arm still holds the bottle
    where opening would drop it, and nothing else was moved.
    """
    note = {"stop": unlock_if_stopped()}
    if "error" in note["stop"]:
        note["stop_series"] = f"safety: {note['stop']}"
        return note
    robot = c3.vf.make_robot_from_config(c3.vf.make_config())
    robot.connect()
    try:
        driver = robot.driver
        tcp = list(driver.tcp_pose())
        note["tcp_after_run_m"] = [round(v, 4) for v in tcp[:3]]
        note["gripper_raw"] = driver.gripper_position()
        note["object_detected"] = bool(driver.gripper_object_detected())
        note["fingers_on_something"] = (
            gripper_open_raw_max
            < note["gripper_raw"]
            < gripper_empty_closed_raw_min
        )
        if note["object_detected"] or note["fingers_on_something"]:
            low_enough = (
                grasp_low_z is not None
                and tcp[2] <= grasp_low_z + release_above_grasp_m
            )
            if not low_enough:
                note["held_in_air"] = True
                note["stop_series"] = (
                    "the bottle is held above its release height; "
                    "the operator takes it"
                )
                return note
            driver.gripper_open()
            note["opened"] = True
        if tcp[2] < c3.clear_z_m:
            driver.move_l(
                tcp[:2] + [c3.lift_z_m] + tcp[3:],
                c3.lift_speed_m_s,
                c3.lift_accel_m_s2,
            )
            note["lifted"] = True
    finally:
        robot.disconnect()
    c1.go_home()
    return note


def one_trial(cams, sam3, out_root, number, refs, history):
    name = f"trial{number:02d}"
    out_dir = out_root / name
    out_dir.mkdir(parents=True, exist_ok=True)
    cams.out_dir = out_dir
    print(f"\n--- {name}: {instruction}")
    c1.go_home()
    before = measure_aside(sam3, out_dir, "before")
    source = where_is(before["bottle"], refs)
    mounts_before = update_refs(refs, before)
    history.append({"trial": name, "when": "before", **mounts_before})
    print(f"  mounts before: {mounts_before}")
    if mounts_before["stop"]:
        return {
            "trial": name,
            "skipped": mounts_before["stop"],
            "before": before,
            "mounts": mounts_before,
        }
    print(
        f"  bottle before: {before['bottle'].get('centre_m')} top {before['bottle'].get('top_z_m')} in {source}"
    )
    if source is None:
        return {
            "trial": name,
            "skipped": "the bottle does not stand in a mount; the operator resets it",
            "before": before,
        }
    target = "B" if source == "A" else "A"
    cams.grab("before")
    log_dir = Path(
        f"/tmp/ur7e_capx_bottle_logs/{name}_{time.strftime('%H%M%S')}"
    )
    log_dir.mkdir(parents=True, exist_ok=True)
    recorder = c1.StackRecorder(cams, out_dir / "motion.mp4")
    recorder_start = time.monotonic()
    sampler = Sampler()

    def judge():
        lift = lift_analysis(sampler.rows)["lift_m"]
        return lift is not None and lift >= lift_min_m

    started = time.monotonic()
    result = c1.run_cli(out_dir, c3.cli_argv(instruction, log_dir), judge)
    seconds = time.monotonic() - started
    time.sleep(camera_lag_margin_s)
    rows = sampler.stop()
    lift = lift_analysis(rows)
    cleanup = clear_arm(lift["grasp_low_z_m"])
    print(f"  cleanup: {cleanup}")
    time.sleep(camera_lag_margin_s)
    cams.grab("after")
    video_frames = recorder.stop()
    after = (
        measure_aside(sam3, out_dir, "after")
        if "stop_series" not in cleanup
        else {
            "bottle": {"found": False},
            "not_measured": cleanup["stop_series"],
        }
    )
    now_in = where_is(after["bottle"], refs)
    placed_offsets = offsets(after["bottle"], refs)
    mounts_after = (
        update_refs(refs, after) if after["bottle"].get("found") else None
    )
    if mounts_after:
        history.append({"trial": name, "when": "after", **mounts_after})
        print(f"  mounts after: {mounts_after}")
        if mounts_after["stop"]:
            cleanup.setdefault("stop_series", mounts_after["stop"])
    print(
        f"  bottle after: {after['bottle'].get('centre_m')} top {after['bottle'].get('top_z_m')} in {now_in}"
    )
    with open(out_dir / "rtde.csv", "w") as csv:
        csv.write(
            "t_s,x_m,y_m,z_m,"
            + ",".join(f"j{i}_deg" for i in range(1, 7))
            + "\n"
        )
        for r in rows:
            values = [r[0] - rows[0][0], *r[3], *r[1]]
            csv.write(",".join(f"{v:.4f}" for v in values) + "\n")
    lift["frame_saved"] = c3.hold_frame(
        out_dir / "motion.mp4",
        recorder_start,
        lift.pop("lift_peak_t", None),
        out_dir / "lift_frame.jpg",
    )
    plain = c1.ansi.sub(
        "", (out_dir / "cli_log.txt").read_text(errors="replace")
    )
    outcome = re.findall(r"outcome: ([^\r\n]*)", plain)
    logs = sorted(log_dir.glob("*.json"))
    usage, turns, events = {}, 0, {}
    if logs:
        shutil.copy(logs[-1], out_dir / "inspect_log.json")
        c3.redact_gpu_host(out_dir / "inspect_log.json")
        usage = log_summary(logs[-1])
        turns, _ = c1.write_turns(out_dir, logs[-1])
        events = c1.guard_events(logs[-1])
    (out_dir / "usage.json").write_text(json.dumps(usage, indent=2))
    seen = c1.save_seen_realsense(log_dir, out_dir)
    pick_ok = (
        lift["lift_m"] is not None
        and lift["lift_m"] >= lift_min_m
        and ("held_in_air" in cleanup or now_in != source)
    )
    place_ok = now_in == target
    receive = RTDEReceiveInterface(robot_ip)
    safety = receive.getSafetyMode()
    receive.disconnect()
    summary = {
        "trial": name,
        "instruction": instruction,
        "model": model,
        "source": source,
        "target": target,
        "bottle_before": {
            k: v for k, v in before["bottle"].items() if k != "profile"
        },
        "bottle_after": {
            k: v for k, v in after["bottle"].items() if k != "profile"
        },
        "after_offsets": placed_offsets,
        "mounts_before": mounts_before,
        "mounts_after": mounts_after,
        "bottle_now_in": now_in,
        "lift": lift,
        "pick_ok": pick_ok,
        "place_ok": place_ok,
        "released_by_model": "object_detected" in cleanup
        and not cleanup["object_detected"]
        and not cleanup["fingers_on_something"],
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
        "safety_mode": safety,
    }
    (out_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False)
    )
    (out_dir / "scenes.json").write_text(
        json.dumps({"before": before, "after": after}, indent=2)
    )
    print(
        f"  {name}: {source}->{target} pick {pick_ok} (lift {lift['lift_m']} m), "
        f"place {place_ok} (now in {now_in}, offsets {summary['after_offsets']}), "
        f"outcome {summary['outcome']}, turns {turns}, ~${summary['cost_usd_estimate']}, "
        f"{summary['seconds']} s"
    )
    return summary


def run_series(sam3, series, first, trials, seed=None):
    out_root = (
        repo_dir / "docs" / "verification" / f"{today}_capx_bottle{series}"
    )
    out_root.mkdir(parents=True, exist_ok=True)
    ik = c3.start_ik_server(out_root / "ik_server.log")
    cams = Cameras(out_root)
    results_path = out_root / "results.json"
    results = (
        json.loads(results_path.read_text()) if results_path.exists() else []
    )
    refs, history = load_refs(out_root, seed)
    print(f"mount references at the start: {refs}")
    try:
        for number in range(first, first + trials):
            summary = one_trial(cams, sam3, out_root, number, refs, history)
            (out_root / "mounts.json").write_text(
                json.dumps(
                    {
                        "refs": {k: list(v) for k, v in refs.items()},
                        "history": history,
                    },
                    indent=2,
                )
            )
            results = [r for r in results if r["trial"] != summary["trial"]] + [
                summary
            ]
            results_path.write_text(
                json.dumps(results, indent=2, ensure_ascii=False)
            )
            stop = summary.get("skipped") or summary.get("cleanup", {}).get(
                "stop_series"
            )
            if stop:
                print(f"  stopping the series: {stop}")
                break
    finally:
        cams.close()
        ik.terminate()
        ik.wait(timeout=10)
    done = [r for r in results if "skipped" not in r]
    print(
        f"\nbottle trials recorded: {len(done)}, pick {sum(r['pick_ok'] for r in done)}, "
        f"place {sum(r['place_ok'] for r in done)}"
    )
    return True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--measure", action="store_true")
    parser.add_argument(
        "--aside",
        action="store_true",
        help="with --measure: also measure with the arm moved aside",
    )
    parser.add_argument("--name", default="capx_bottle_precheck")
    parser.add_argument(
        "--series", default="", help="folder suffix, e.g. _opus"
    )
    parser.add_argument("--trials", type=int, default=10)
    parser.add_argument("--first", type=int, default=1)
    parser.add_argument(
        "--mounts-from",
        default=None,
        help="mounts.json of an earlier series to start the references from",
    )
    args = parser.parse_args()
    sam3 = make_sam3()
    if args.measure:
        out_dir = repo_dir / "docs" / "verification" / f"{today}_{args.name}"
        out_dir.mkdir(parents=True, exist_ok=True)
        scenes = {"home": measure_scene(sam3, out_dir, "scene")}
        if args.aside:
            scenes["aside"] = measure_aside(sam3, out_dir, "aside")
        (out_dir / "scene.json").write_text(json.dumps(scenes, indent=2))
        print(json.dumps(scenes, indent=2))
        return True
    if not os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit("ANTHROPIC_API_KEY is not set (load .env)")
    return run_series(
        sam3, args.series, args.first, args.trials, args.mounts_from
    )


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
