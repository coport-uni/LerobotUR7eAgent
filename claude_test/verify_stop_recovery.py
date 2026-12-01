# Purpose: issue #21 on the real UR7e. Triggers controller protective stops
# (ur_rtde triggerProtectiveStop, as URRobotController V8 does) while the
# follower streams a slow joint-1 sweep at home, and checks:
#   S1 follower auto_recover=True, no limit (default): every stop unlocked
#      and counted, motion resumes, no jump;
#   S2 an explicit max_recoveries cap leaves the next stop for the operator;
#   S3 auto_recover=False: not unlocked; a release from elsewhere is
#      detected and motion resumes;
#   S4 embodiment: the agent-facing `controller:` line in
#      extra["motion_report"] while stopped and after the unlock.
# THIS SCRIPT MOVES THE ROBOT (J1 +/-3 deg at home) and stops it on purpose.
# Run: .venv/bin/python -u claude_test/verify_stop_recovery.py
import math
import sys
import time
from pathlib import Path

import numpy as np
from inspect_robots import Action, Scene
from inspect_robots_ur7e.embodiment import Ur7eEmbodiment, dim_labels
from lerobot_robot_ur7e import Ur7eFollower, Ur7eFollowerConfig
from URRobotController import URRobotController

robot_ip = "192.168.1.238"
home_deg = [27.30, -92.27, -72.03, -81.83, 91.21, 2.84]
lift_z_m = 0.40
control_hz = 20.0
sweep_amplitude_deg = 3.0
sweep_period_s = 6.0
stop_at_s = 2.0
run_s = 10.0
# The follower may catch up at its 1 deg/tick clip (20 deg/s) after an
# unlock; a 50 ms loop that runs a few ms late reads up to ~1.1 deg, so
# 1.25 separates that from a real jump (a stale clip base).
jump_limit_deg = 1.25
# Embodiment after a stop: hold (near-zero travel), then slew at the
# agent speed, 2 * 45 * 0.09 / 20 = 0.405 deg/tick, plus jitter.
hold_travel_limit_deg = 0.1
slew_tick_limit_deg = 0.5
slew_offset_deg = 3.0
reach_tolerance_deg = 0.2
out_dir = Path("docs/verification/2026-12-01_stop_recovery")


def trigger_stop(driver):
    if driver._control is None:
        driver.acquire_motion()
    with driver._servo_lock:
        driver._control.triggerProtectiveStop()


def lift_and_home():
    driver = URRobotController(
        robot_ip,
        rtde_frequency=125.0,
        use_ext_urcap=False,
        polyscope_x=False,
        gripper_enabled=False,
        camera_enabled=False,
    )
    driver.connect()
    try:
        status = driver.safety_status()
        if "PROTECTIVE_STOP" in status.upper():
            # Left by an earlier run of this script.
            print("releasing a leftover protective stop:", status)
            driver.unlock_protective_stop()
        pose = driver.tcp_pose()
        if pose[2] < lift_z_m:
            driver.move_l([pose[0], pose[1], lift_z_m, *pose[3:]], speed=0.05)
        driver.move_j([math.radians(v) for v in home_deg], speed=0.2)
        print("at home, safety:", driver.safety_status())
    finally:
        driver.disconnect()


def sweep(robot, label, stops_at, duration_s=run_s):
    """Stream J1 = home + A sin(wt); trigger a stop at each listed time."""
    period = 1.0 / control_hz
    start = time.monotonic()
    pending = list(stops_at)
    events, last_j1, max_jump = [], None, 0.0
    was_active, last_note = False, ""
    # J1 travel while running after the first stop: proves resumption.
    travel_after_stop = 0.0
    while (t := time.monotonic() - start) < duration_s:
        if pending and t >= pending[0]:
            pending.pop(0)
            trigger_stop(robot.driver)
            events.append((round(t, 2), "triggered"))
        target = list(home_deg)
        target[0] += sweep_amplitude_deg * math.sin(
            2 * math.pi * t / sweep_period_s
        )
        action = {f"{n}.pos": v for n, v in zip(dim_labels[:6], target)}
        sent = robot.send_action(action)
        report = robot.stop_report
        if report.active != was_active or report.note != last_note:
            note = f"active={report.active}: {report.note}"
            events.append((round(t, 2), note))
            was_active, last_note = report.active, report.note
        # Measured, not the returned action: the arm's real motion.
        j1 = math.degrees(robot.driver.joints()[0])
        if last_j1 is not None:
            max_jump = max(max_jump, abs(j1 - last_j1))
            if report.stops and not report.active:
                travel_after_stop += abs(j1 - last_j1)
        last_j1 = j1
        del sent
        next_tick = start + (round(t / period) + 1) * period
        time.sleep(max(0.0, next_tick - time.monotonic()))
    robot.hold()
    print(f"[{label}] events:")
    for e in events:
        print("   ", e)
    r = robot.stop_report
    print(
        f"[{label}] report: active={r.active} stops={r.stops} "
        f"recoveries={r.recoveries} status={r.status!r} note={r.note!r}"
    )
    print(
        f"[{label}] largest measured J1 change per tick: {max_jump:.3f} "
        f"deg; J1 travel while running after a stop: "
        f"{travel_after_stop:.2f} deg"
    )
    return r, max_jump, travel_after_stop


def follower(auto_recover, **overrides):
    # Only explicit overrides: S1 must exercise the library default.
    cfg = Ur7eFollowerConfig(
        ip_address=robot_ip,
        id="bench",
        gripper_enabled=False,
        auto_recover=auto_recover,
        **overrides,
    )
    robot = Ur7eFollower(cfg)
    robot.connect()
    return robot


def main():
    results = {}
    lift_and_home()

    # S1: default (no limit, user decision): four stops, four unlocks.
    robot = follower(True)
    try:
        stops = [stop_at_s, 5.0, 8.0, 11.0]
        r, jump, travel = sweep(robot, "S1 auto, no limit", stops, 14.0)
        results["S1 every stop unlocked and counted, no jump"] = (
            r.stops == 4
            and r.recoveries == 4
            and not r.active
            and jump <= jump_limit_deg
            and travel > 1.0
        )
    finally:
        robot.disconnect()

    # S2: an explicit cap of 1 leaves the second stop for the operator.
    robot = follower(True, max_recoveries=1)
    try:
        r, _, _ = sweep(robot, "S2 cap 1", [1.0, 4.0], duration_s=6.0)
        results["S2 optional cap keeps the stop after it"] = (
            r.stops == 2 and r.recoveries == 1 and r.active
        )
        # Clean up the capped stop the way the operator would.
        time.sleep(1.0)
        robot.driver.unlock_protective_stop()
    finally:
        robot.disconnect()

    # S3: auto_recover off; release from outside after 3 s.
    robot = follower(False)
    try:
        trigger_stop(robot.driver)
        r, _, _ = sweep(robot, "S3 off (stopped)", [], duration_s=3.0)
        stayed = r.active and r.recoveries == 0
        outside = URRobotController(
            robot_ip,
            rtde_frequency=125.0,
            use_ext_urcap=False,
            polyscope_x=False,
            gripper_enabled=False,
            camera_enabled=False,
        )
        outside.connect()
        try:
            outside.unlock_protective_stop()
        finally:
            outside.disconnect()
        r, jump, travel = sweep(
            robot, "S3 off (released outside)", [], duration_s=4.0
        )
        results["S3 not unlocked; outside release resumes motion"] = (
            stayed and not r.active and jump <= jump_limit_deg and travel > 1.0
        )
    finally:
        robot.disconnect()

    # S4: embodiment report lines, hold after the unlock, slew after.
    body = Ur7eEmbodiment(operator_gate=False, auto_recover="true")
    try:
        obs = body.reset(Scene(id="stop", instruction="stop recovery check"))
        print("[S4] extra before any stop:", dict(obs.extra))
        base = np.asarray(obs.state["joint_pos"], dtype=np.float64)
        lines_seen = []
        j1_trace = []  # (t, measured J1, stop active)
        start = time.monotonic()
        stopped = False
        while (t := time.monotonic() - start) < 5.0:
            if t >= 1.0 and not stopped:
                trigger_stop(body.robot.driver)
                stopped = True
            target = base.copy()
            target[0] += sweep_amplitude_deg * math.sin(
                2 * math.pi * t / sweep_period_s
            )
            step = body.step(Action(data=target))
            report = step.observation.extra.get("motion_report", {})
            lines = report.get("lines", [])
            if lines and (not lines_seen or lines_seen[-1] != lines[0]):
                lines_seen.append(lines[0])
            j1_trace.append(
                (
                    t,
                    float(step.observation.state["joint_pos"][0]),
                    body.robot.stop_report.active,
                )
            )
        for line in lines_seen:
            print("[S4] agent sees:", line)
        unlocked_at = next(
            (
                i
                for i in range(1, len(j1_trace))
                if j1_trace[i - 1][2] and not j1_trace[i][2]
            ),
            None,
        )
        after = [j for _, j, _ in j1_trace[unlocked_at:]] if unlocked_at else []
        hold_travel = max(after) - min(after) if after else float("nan")
        print(
            f"[S4] unlocked at t={j1_trace[unlocked_at][0]:.2f} s; J1 range "
            f"while targets kept moving: {hold_travel:.3f} deg"
            if unlocked_at
            else "[S4] no unlock seen"
        )
        # Next call: a pause, then a target 3 deg away on J1 only.
        time.sleep(1.5)
        here = np.degrees(body.robot.driver.joints())
        target = np.array([*here, base[-1]])
        target[0] += slew_offset_deg
        measured, ticks = [], 0
        while ticks < 3 * control_hz:
            step = body.step(Action(data=target))
            measured.append(float(np.degrees(body.robot.driver.joints()[0])))
            ticks += 1
        per_tick = max(abs(b - a) for a, b in zip(measured, measured[1:]))
        reached = abs(measured[-1] - target[0])
        print(
            f"[S4] slew: largest measured J1 change per tick "
            f"{per_tick:.3f} deg (limit {body.resume_step_deg:.3f} + "
            f"jitter), final error {reached:.3f} deg"
        )
        results["S4 agent told: stopped, then unlocked"] = any(
            "STOPPED" in x for x in lines_seen
        ) and any("1 unlocked automatically" in x for x in lines_seen)
        results["S4 held after unlock while targets moved"] = (
            unlocked_at is not None and hold_travel <= hold_travel_limit_deg
        )
        results["S4 next call slews at agent speed and arrives"] = (
            per_tick <= slew_tick_limit_deg and reached <= reach_tolerance_deg
        )
        # Back to where S4 started.
        body.robot.hold()
        body._move_home()
    finally:
        body.close()

    print()
    for name, ok in results.items():
        print(("PASS " if ok else "FAIL ") + name)
    ok = all(results.values())
    print("STOP RECOVERY", "PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
