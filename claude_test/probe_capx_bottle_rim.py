# Purpose: issue #68, robot (operator present): where does the open Hand-E
# clear the seated glass bottle? With the bottle measured (arm aside, SAM3
# + depth, top-band midpoint as in verify_capx_bottle.py), lower the open
# gripper slowly at y offsets from the measured top centre and stop at the
# first force rise; the gripper never closes. From the guess the sweep
# walks out in 2 mm steps and ends each side at its first contact, so the
# clear window and its centre come out against the measurement. Lifetime:
# until the rim-stop cause of Task 32 is settled.
#   .venv/bin/python claude_test/probe_capx_bottle_rim.py --setup b_as_left --guess-mm -5
# ruff: noqa: E501 (claude_test waiver)
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import recover_from_stop  # noqa: E402
import verify_capx_bottle as bottle  # noqa: E402
from rtde_receive import RTDEReceiveInterface  # noqa: E402

c3 = bottle.c3
c1 = bottle.c1
out_root = (
    bottle.repo_dir
    / "docs"
    / "verification"
    / f"{bottle.today}_capx_bottle_rim_probe"
)
step_mm = 2.0
max_steps = 7
# A side that has not cleared yet gives up after this many contacts in a row.
max_contacts_before_clear = 3
fingertip_above_tcp_m = 0.020
start_above_top_m = 0.015  # fingertips above the measured top at the start
end_below_top_m = 0.015  # fingertips below it at the end (neck, not body)
transit_z_m = 0.15
probe_speed_m_s = 0.010
probe_accel_m_s2 = 0.10
transit_speed_m_s = 0.05
transit_accel_m_s2 = 0.25
# The contact threshold: twice the peak of the open-air descent, at least
# this; a firmer push on the lip could tilt the bottle in its pocket.
min_contact_force_n = 6.0
baseline_samples = 25
poll_s = 0.004
probe_timeout_s = 12.0
reach_tol_m = 0.0006


class ProtectiveStopSeenError(Exception):
    """A descent ended in a protective stop; the sweep ends there."""


def force_now(driver):
    return np.array(driver.tcp_force()[:3])


def baseline(driver):
    samples = []
    for _ in range(baseline_samples):
        samples.append(force_now(driver))
        time.sleep(0.01)
    samples = np.array(samples)
    return samples.mean(axis=0), float(samples.std(axis=0).max())


def unlock(receive):
    mode = receive.getSafetyMode()
    if mode == c3.safety_normal:
        return None
    reply = recover_from_stop.dashboard("unlock protective stop")
    deadline = time.monotonic() + recover_from_stop.unlock_wait_s
    while receive.getSafetyMode() != c3.safety_normal:
        if time.monotonic() > deadline:
            raise SystemExit(f"still stopped after unlock: {reply}")
        time.sleep(0.2)
    return {"safety_mode": mode, "unlocked": reply}


def descend(driver, receive, x, y, start_z, end_z, rot, threshold_n):
    """One slow descent; returns what stopped it and the force trace."""
    driver.move_l([x, y, start_z] + rot, transit_speed_m_s, transit_accel_m_s2)
    time.sleep(0.3)
    f0, noise = baseline(driver)
    trace = []
    result = {
        "x_m": round(x, 4),
        "y_m": round(y, 4),
        "noise_n": round(noise, 2),
    }
    t0 = time.monotonic()
    driver.move_l(
        [x, y, end_z] + rot,
        probe_speed_m_s,
        probe_accel_m_s2,
        blocking=False,
    )
    while True:
        t = time.monotonic() - t0
        z = driver.tcp_pose()[2]
        rise = float(np.linalg.norm(force_now(driver) - f0))
        trace.append((round(t, 3), round(z, 5), round(rise, 2)))
        if receive.getSafetyMode() != c3.safety_normal:
            result["stopped_by"] = "protective stop"
            result["unlock"] = unlock(receive)
            break
        if rise > threshold_n:
            driver.stop()
            result["stopped_by"] = "force rise"
            break
        if abs(z - end_z) < reach_tol_m:
            result["stopped_by"] = "reached the end"
            break
        if t > probe_timeout_s:
            driver.stop()
            result["stopped_by"] = "timeout"
            break
        time.sleep(poll_s)
    time.sleep(0.3)
    z_stop = driver.tcp_pose()[2]
    result["stop_tcp_z_m"] = round(z_stop, 4)
    result["stop_fingertip_z_m"] = round(z_stop + fingertip_above_tcp_m, 4)
    result["peak_rise_n"] = max(r[2] for r in trace)
    result["clear"] = result["stopped_by"] == "reached the end"
    if result["stopped_by"] == "protective stop":
        # The control script ended with the stop; the caller reconnects.
        return result, trace
    driver.move_l([x, y, start_z] + rot, transit_speed_m_s, transit_accel_m_s2)
    return result, trace


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--setup", required=True)
    parser.add_argument("--guess-mm", type=float, default=0.0)
    args = parser.parse_args()
    out_dir = out_root / args.setup
    out_dir.mkdir(parents=True, exist_ok=True)
    sam3 = bottle.make_sam3()
    c1.go_home()
    scene = bottle.measure_aside(sam3, out_dir, "before")
    found = scene["bottle"]
    if not found.get("found"):
        raise SystemExit("bottle not found")
    cx, cy = found["centre_m"]
    top_z = found["top_z_m"]
    print(f"bottle top centre ({cx:.4f}, {cy:.4f}), top z {top_z:.4f}")
    start_z = top_z + start_above_top_m - fingertip_above_tcp_m
    end_z = top_z - end_below_top_m - fingertip_above_tcp_m
    receive = RTDEReceiveInterface(bottle.robot_ip)
    robot = c3.vf.make_robot_from_config(c3.vf.make_config())
    robot.connect()
    probes, traces = [], {}
    stopped = False
    try:
        driver = robot.driver
        driver.gripper_open()
        rot = list(driver.tcp_pose()[3:])
        here = driver.tcp_pose()
        driver.move_l(
            [cx, cy + args.guess_mm / 1000, transit_z_m] + rot,
            transit_speed_m_s,
            transit_accel_m_s2,
        )
        # Open air, well above the bottle: the force noise while moving.
        air, trace = descend(
            driver,
            receive,
            cx,
            cy + args.guess_mm / 1000,
            start_z + 0.04,
            start_z,
            rot,
            float("inf"),
        )
        air["offset_mm"] = "air"
        print("air:", air)
        probes.append(air)
        traces["air"] = trace
        if not air["clear"]:
            raise SystemExit(f"open-air descent did not finish: {air}")
        threshold_n = max(min_contact_force_n, 2 * air["peak_rise_n"])
        print(f"contact threshold {threshold_n:.1f} N")
        done = {}

        def probe_at(offset):
            result, trace = descend(
                driver,
                receive,
                cx,
                cy + offset / 1000,
                start_z,
                end_z,
                rot,
                threshold_n,
            )
            result["offset_mm"] = offset
            done[offset] = result
            probes.append(result)
            traces[str(offset)] = trace
            print(
                f"dy {offset:+5.1f} mm: {result['stopped_by']}, "
                f"fingertips {result['stop_fingertip_z_m']}, "
                f"peak {result['peak_rise_n']} N"
            )
            if result["stopped_by"] == "protective stop":
                raise ProtectiveStopSeenError(offset)
            return result["clear"]

        try:
            guess_clear = probe_at(args.guess_mm)
            # Each side: walk out until a clear descent has been seen, then
            # stop at the next contact (both window edges).
            for direction in (+1, -1):
                seen_clear = guess_clear
                contacts = 0
                offset = args.guess_mm
                for _ in range(max_steps):
                    offset = round(offset + direction * step_mm, 1)
                    if probe_at(offset):
                        seen_clear = True
                    elif seen_clear:
                        break
                    else:
                        contacts += 1
                        if contacts >= max_contacts_before_clear:
                            break
        except ProtectiveStopSeenError as stop:
            print(f"protective stop at dy {stop.args[0]} mm; sweep ended")
            stopped = True
        if not stopped:
            driver.move_l(
                [cx, cy, transit_z_m] + rot,
                transit_speed_m_s,
                transit_accel_m_s2,
            )
    finally:
        robot.disconnect()
    if stopped:
        # Fresh connection after the stop: straight up, gripper still open.
        x_now, y_now = receive.getActualTCPPose()[:2]
        bottle.move_tcp([x_now, y_now, transit_z_m])
    receive.disconnect()
    c1.go_home()
    after = bottle.measure_aside(sam3, out_dir, "after")
    clear = sorted(o for o, r in done.items() if r["clear"])
    summary = {
        "setup": args.setup,
        "home_tcp_before": [round(v, 4) for v in here[:3]],
        "measured_top_centre_m": [cx, cy],
        "measured_top_z_m": top_z,
        "start_tcp_z_m": round(start_z, 4),
        "end_tcp_z_m": round(end_z, 4),
        "contact_threshold_n": threshold_n,
        "clear_offsets_mm": clear,
        "window_centre_mm": (clear[0] + clear[-1]) / 2 if clear else None,
        "probes": probes,
        "bottle_after": after["bottle"],
        "scene_before": scene,
    }
    (out_dir / "probe.json").write_text(
        json.dumps(summary, indent=2, default=float)
    )
    (out_dir / "force_traces.json").write_text(json.dumps(traces))
    print(
        f"clear at {clear} mm; window centre {summary['window_centre_mm']} mm from the measured top centre"
    )
    print(
        f"bottle after: {after['bottle'].get('centre_m')} top {after['bottle'].get('top_z_m')}"
    )


if __name__ == "__main__":
    main()
