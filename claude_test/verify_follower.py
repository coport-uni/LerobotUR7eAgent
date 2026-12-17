# Purpose: real-robot verification of the ur7e_follower Robot class,
# spec section 2.7 items A01-A09. Drives the robot only through the
# LeRobot path (make_robot_from_config -> get_observation ->
# send_action at 20 Hz). Evidence frames come from the observation's
# camera images and go to docs/verification/<date>_<item>/.
# THIS SCRIPT MOVES THE ROBOT (all items except a01 and a06).
#
# Usage: .venv/bin/python claude_test/verify_follower.py a01 [a02 ...]
import datetime
import math
import statistics
import sys
import time
from pathlib import Path

import cv2
import numpy as np
from lerobot.cameras.opencv import OpenCVCameraConfig
from lerobot.robots.utils import make_robot_from_config
from lerobot.utils.import_utils import register_third_party_plugins

register_third_party_plugins()
from lerobot_robot_ur7e import StartPoseError, Ur7eFollowerConfig  # noqa: E402

robot_ip = "192.168.1.238"
control_hz = 20.0
period = 1.0 / control_hz
joints = [f"joint{i}" for i in range(1, 7)]
camera_devices = {
    "top_left": "/dev/video18",
    "top_right": "/dev/video19",
    "top_mid": "/dev/video20",
}
# V6 A02 baseline: a still robot changes 0.00-0.08 % of pixels and a
# 10 deg base rotation 2.4-6.1 %. 0.5 % separates the two.
motion_threshold_percent = 0.5
# J6 spins the gripper about its own axis, ~1 % of the frame, so it is
# judged inside a gripper ROI. The ROI is the box of pixels that changed
# when J5 swung the gripper (independent of the J6 frames). Still-frame
# noise inside it was 0.02-0.07 %; 1.0 % is ~10x that, fixed before
# the 20 deg J6 run it judges.
roi_motion_threshold_percent = 1.0
pixel_change_level = 25
# Hold long enough at each end for the ~0.5 s camera pipeline lag.
settle_s = 1.5
repo_dir = Path(__file__).resolve().parents[1]
today = datetime.date.today().isoformat()


def make_config(**overrides):
    cameras = {
        name: OpenCVCameraConfig(
            index_or_path=Path(device),
            width=1280,
            height=720,
            fps=20,
            backend=cv2.CAP_V4L2,
        )
        for name, device in camera_devices.items()
    }
    return Ur7eFollowerConfig(
        ip_address=robot_ip, cameras=cameras, id="bench", **overrides
    )


class Evidence:
    """Saves observation frames for one item and compares them."""

    def __init__(self, item):
        self.dir = repo_dir / "docs" / "verification" / f"{today}_{item}"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.frames = {}

    def save(self, label, obs):
        grey = {}
        for name in camera_devices:
            bgr = cv2.cvtColor(obs[name], cv2.COLOR_RGB2BGR)
            cv2.imwrite(str(self.dir / f"{label}_{name}.jpg"), bgr)
            grey[name] = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        self.frames[label] = grey

    def change(self, a, b, rois=None):
        """Return (max changed %, per-camera text, moved?).

        With ``rois`` ({camera: (x0, y0, x1, y1)}) only that region is
        compared, against ``roi_motion_threshold_percent``.
        """
        parts, worst = [], 0.0
        for name in camera_devices:
            diff = cv2.absdiff(self.frames[a][name], self.frames[b][name])
            if rois is not None:
                x0, y0, x1, y1 = rois[name]
                diff = diff[y0:y1, x0:x1]
            pct = float(np.mean(diff > pixel_change_level) * 100.0)
            worst = max(worst, pct)
            parts.append(f"{name} {pct:.2f}%")
        threshold = (
            motion_threshold_percent
            if rois is None
            else roi_motion_threshold_percent
        )
        return worst, ", ".join(parts), worst > threshold

    def report(self, a, b, expect_motion, rois=None):
        worst, text, moved = self.change(a, b, rois)
        ok = moved == expect_motion
        verdict = "moved" if moved else "still"
        scope = "gripper ROI" if rois is not None else "frames"
        print(f"  {scope} {a}->{b}: {text} => {verdict} ({_pf(ok)})")
        return ok

    def motion_rois(self, a, b, pad=20):
        """Bounding box per camera of the largest region changed a->b."""
        rois = {}
        for name in camera_devices:
            diff = cv2.absdiff(self.frames[a][name], self.frames[b][name])
            mask = (diff > pixel_change_level).astype(np.uint8)
            mask = cv2.morphologyEx(
                mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)
            )
            _, _, stats, _ = cv2.connectedComponentsWithStats(mask)
            if len(stats) < 2:
                raise RuntimeError(f"{name}: no motion found {a}->{b}")
            x, y, w, h, _ = stats[1 + int(np.argmax(stats[1:, 4]))]
            height, width = mask.shape
            rois[name] = (
                max(0, x - pad),
                max(0, y - pad),
                min(width, x + w + pad),
                min(height, y + h + pad),
            )
        return rois


def _pf(ok):
    return "PASS" if ok else "FAIL"


def joint_list(obs):
    return [obs[f"{name}.pos"] for name in joints]


def action_from(values, gripper=None):
    action = {f"{name}.pos": v for name, v in zip(joints, values, strict=True)}
    if gripper is not None:
        action["gripper.pos"] = gripper
    return action


class Loop:
    """Runs get_observation + send_action at control_hz, like lerobot."""

    def __init__(self, robot):
        self.robot = robot
        self.periods = []
        self.obs = robot.get_observation()
        self.sent = []
        self._last = None

    def step(self, action):
        start = time.perf_counter()
        if self._last is not None:
            self.periods.append(start - self._last)
        self._last = start
        self.obs = self.robot.get_observation()
        sent = self.robot.send_action(action) if action is not None else None
        self.sent.append(sent)
        time.sleep(max(0.0, period - (time.perf_counter() - start)))
        return sent

    def run(self, actions):
        for action in actions:
            self.step(action)

    def hold(self, values, seconds, gripper=None):
        self.run([action_from(values, gripper)] * round(seconds * control_hz))

    def idle(self, seconds):
        """Observe only, sending nothing."""
        for _ in range(round(seconds * control_hz)):
            self.step(None)

    def timing(self, label="loop"):
        if not self.periods:
            return True
        mean = statistics.mean(self.periods) * 1e3
        worst = max(self.periods) * 1e3
        print(f"  {label} period: mean {mean:.1f} ms, max {worst:.1f} ms")
        self.periods.clear()
        self._last = None
        return abs(mean - period * 1e3) < 2.0


def ramp(start, end, seconds):
    steps = max(1, round(seconds * control_hz))
    out = []
    for i in range(1, steps + 1):
        s = 0.5 - 0.5 * math.cos(math.pi * i / steps)
        out.append([a + (b - a) * s for a, b in zip(start, end, strict=True)])
    return out


def moved_by(values, index, delta):
    out = list(values)
    out[index] += delta
    return out


def error_deg(a, b):
    return max(abs(x - y) for x, y in zip(a, b, strict=True))


# Arrival tolerance for servo tracking, from V6: errors were <= 0.0016
# deg; 0.05 deg leaves margin for gravity on the shoulder joints.
arrival_tolerance_deg = 0.05


def a01(robot):
    print("\n=== A01: 60 s of get_observation at 20 Hz ===")
    ev = Evidence("A01_observation")
    from rtde_receive import RTDEReceiveInterface

    independent = RTDEReceiveInterface(robot_ip, 125.0)
    features = robot.observation_features
    loop = Loop(robot)
    shape_ok, frames_ok, worst_diff = True, 0, 0.0
    for _ in range(round(60 * control_hz)):
        loop.step(None)
        obs = loop.obs
        if set(obs) != set(features):
            shape_ok = False
        for name in camera_devices:
            if obs[name].shape == features[name]:
                frames_ok += 1
        rtde_deg = [math.degrees(v) for v in independent.getActualQ()]
        worst_diff = max(worst_diff, error_deg(joint_list(obs), rtde_deg))
    ev.save("observation", loop.obs)
    independent.disconnect()
    expected_frames = round(60 * control_hz) * len(camera_devices)
    timing_ok = loop.timing()
    print(f"  keys match observation_features: {shape_ok}")
    print(f"  camera frames with right shape: {frames_ok}/{expected_frames}")
    print(f"  joints vs separate RTDE client: max {worst_diff:.4f} deg")
    print(f"  joints [deg]: {[round(v, 3) for v in joint_list(loop.obs)]}")
    print(f"  gripper.pos: {loop.obs['gripper.pos']:.1f}")
    ok = (
        shape_ok
        and frames_ok == expected_frames
        and worst_diff < 0.01
        and timing_ok
    )
    print(f"A01 {_pf(ok)} (pendant comparison: see joints above)")
    return ok


def a02(robot):
    print("\n=== A02: hold the current pose over send_action for 60 s ===")
    ev = Evidence("A02_hold")
    loop = Loop(robot)
    home = joint_list(loop.obs)
    ev.save("start", loop.obs)
    loop.hold(home, 60.0)
    ev.save("end", loop.obs)
    drift = error_deg(joint_list(loop.obs), home)
    timing_ok = loop.timing()
    active = robot.driver.servo_active()
    print(f"  drift {drift:.4f} deg, servo active {active}")
    still = ev.report("start", "end", expect_motion=False)
    ok = drift < arrival_tolerance_deg and timing_ok and still
    print(f"A02 {_pf(ok)}")
    return ok


def joint_round_trip(robot, ev, loop, index, delta, seconds, tag, rois=None):
    home = joint_list(loop.obs)
    target = moved_by(home, index, delta)
    ev.save(f"{tag}_before", loop.obs)
    loop.run([action_from(q) for q in ramp(home, target, seconds)])
    loop.hold(target, settle_s)
    reached = joint_list(loop.obs)
    ev.save(f"{tag}_after", loop.obs)
    loop.run([action_from(q) for q in ramp(target, home, seconds)])
    loop.hold(home, settle_s)
    back = joint_list(loop.obs)
    ev.save(f"{tag}_return", loop.obs)
    out_err, back_err = error_deg(reached, target), error_deg(back, home)
    travelled = reached[index] - home[index]
    print(
        f"  {joints[index]} {delta:+.0f} deg: moved {travelled:+.4f}, "
        f"errors {out_err:.4f} / {back_err:.4f} deg"
    )
    moved = ev.report(
        f"{tag}_before", f"{tag}_after", expect_motion=True, rois=rois
    )
    back_ok = ev.report(
        f"{tag}_before", f"{tag}_return", expect_motion=False, rois=rois
    )
    return (
        out_err < arrival_tolerance_deg
        and back_err < arrival_tolerance_deg
        and moved
        and back_ok
    )


def a03(robot):
    print("\n=== A03: joint 1 +10 deg and back ===")
    ev = Evidence("A03_joint1")
    loop = Loop(robot)
    ok = joint_round_trip(robot, ev, loop, 0, 10.0, 5.0, "a03")
    ok = loop.timing() and ok
    print(f"A03 {_pf(ok)}")
    return ok


# A04 (travel deg, seconds each way) per joint index. J2-J4 use the
# spec's 5 deg. At 5 deg the top-down cameras cannot resolve the wrist
# in the whole frame (J5 0.25-0.36 %, J6 0.08-0.09 %), so with the
# user's approval J5 uses 20 deg (0.56-0.88 % whole frame). J6 stayed
# under the whole-frame threshold even at 90 deg (0.14-0.30 %) and a
# 90 deg twist left the gripper cable hanging differently on return,
# so J6 uses 20 deg judged inside the gripper ROI found from J5.
a04_moves = {
    1: (5.0, 2.5),
    2: (5.0, 2.5),
    3: (5.0, 2.5),
    4: (20.0, 10.0),
    5: (20.0, 10.0),
}
roi_joint_index = 5


def a04(robot):
    print("\n=== A04: J2-J4 +5, J5-J6 +20 deg, and back ===")
    ev = Evidence("A04_joints2to6")
    loop = Loop(robot)
    results = []
    rois = None
    for index, (travel, seconds) in a04_moves.items():
        if index == roi_joint_index:
            rois = ev.motion_rois("joint5_before", "joint5_after")
            print(f"  gripper ROI from J5 motion: {rois}")
        results.append(
            joint_round_trip(
                robot, ev, loop, index, travel, seconds, joints[index], rois
            )
        )
    ok = loop.timing() and all(results)
    print(f"A04 {_pf(ok)} {results}")
    return ok


def a05(robot_factory):
    print("\n=== A05: target beyond a joint limit and an oversized step ===")
    probe = robot_factory()
    probe.connect()
    home = joint_list(probe.get_observation())
    probe.disconnect()
    limit_margin = 3.0
    upper = [360.0] * 6
    upper[0] = home[0] + limit_margin
    robot = robot_factory(joint_limits_upper=upper)
    robot.connect()
    try:
        ev = Evidence("A05_limits")
        loop = Loop(robot)
        ev.save("before", loop.obs)
        # The first action must pass the start-pose check (A06), so
        # open the session at the measured pose before the far target.
        loop.step(action_from(home))
        far = moved_by(home, 0, 8.0)
        first = loop.step(action_from(far))
        step = first["joint1.pos"] - home[0]
        print(
            f"  one step toward +8 deg sent {step:+.3f} deg "
            f"(max_relative_target {robot.config.max_relative_target})"
        )
        loop.hold(far, 3.0)
        stopped = joint_list(loop.obs)[0] - home[0]
        sent_max = max(s["joint1.pos"] for s in loop.sent) - home[0]
        ev.save("at_limit", loop.obs)
        print(f"  largest sent {sent_max:+.3f}, stopped at {stopped:+.3f} deg")
        print(f"  (limit +{limit_margin:.1f} deg above start)")
        moved = ev.report("before", "at_limit", expect_motion=True)
        back = ramp(joint_list(loop.obs), home, 2.0)
        loop.run([action_from(q) for q in back])
        loop.hold(home, settle_s)
        ev.save("return", loop.obs)
        ok = (
            step <= robot.config.max_relative_target + 1e-9
            and sent_max <= limit_margin + 1e-9
            and abs(stopped - limit_margin) < arrival_tolerance_deg
            and moved
        )
        ok = loop.timing() and ok
    finally:
        robot.disconnect()
    print(f"A05 {_pf(ok)}")
    return ok


def a06(robot_factory):
    print("\n=== A06: first action beyond max_start_error ===")
    robot = robot_factory()
    robot.connect()
    try:
        ev = Evidence("A06_start_error")
        obs = robot.get_observation()
        ev.save("before", obs)
        home = joint_list(obs)
        raised = False
        try:
            robot.send_action(action_from(moved_by(home, 0, 10.0)))
        except StartPoseError as exc:
            raised = True
            print(f"  StartPoseError: {exc}")
        time.sleep(settle_s)
        obs = robot.get_observation()
        ev.save("after", obs)
        drift = error_deg(joint_list(obs), home)
        active = robot.driver.servo_active()
        print(f"  drift {drift:.4f} deg, servo active {active}")
        still = ev.report("before", "after", expect_motion=False)
        ok = raised and drift < arrival_tolerance_deg and still
    finally:
        robot.disconnect()
    print(f"A06 {_pf(ok)}")
    return ok


def a07(robot):
    print("\n=== A07: gripper open/close while the arm moves ===")
    ev = Evidence("A07_gripper")
    loop = Loop(robot)
    home = joint_list(loop.obs)
    start_grip = loop.obs["gripper.pos"]
    target = moved_by(home, 0, 10.0)
    ev.save("before", loop.obs)
    out = ramp(home, target, 5.0)
    loop.run([action_from(q, gripper=100.0) for q in out])
    loop.hold(target, settle_s, gripper=100.0)
    opened = loop.obs["gripper.pos"]
    ev.save("opened", loop.obs)
    back = ramp(target, home, 5.0)
    loop.run([action_from(q, gripper=0.0) for q in back])
    loop.hold(home, settle_s, gripper=0.0)
    closed = loop.obs["gripper.pos"]
    ev.save("closed", loop.obs)
    timing_ok = loop.timing()
    err = robot.driver.gripper_worker_error
    print(f"  gripper.pos start {start_grip:.1f} -> open {opened:.1f}")
    print(f"  -> close {closed:.1f}, worker error {err}")
    # Fully open reads 100; closing on the held object stops short of 0.
    ok = opened > 95.0 and closed < 10.0 and timing_ok and err is None
    print(f"A07 {_pf(ok)}")
    return ok


def a08(robot):
    print("\n=== A08: stop sending actions mid-motion ===")
    ev = Evidence("A08_command_gap")
    loop = Loop(robot)
    home = joint_list(loop.obs)
    path = ramp(home, moved_by(home, 0, 10.0), 5.0)
    loop.run([action_from(q) for q in path[: len(path) // 2]])
    last_sent = time.monotonic()
    loop.idle(0.2)
    ev.save("gap_start", loop.obs)
    loop.idle(robot.config.command_timeout_s + settle_s)
    stop_at = robot.driver.last_servo_stop_time - last_sent
    ev.save("gap_mid", loop.obs)
    held = joint_list(loop.obs)
    loop.idle(2.0)
    ev.save("gap_end", loop.obs)
    creep = error_deg(joint_list(loop.obs), held)
    print(
        f"  servoStop {stop_at:.3f} s after the last action "
        f"(command_timeout_s {robot.config.command_timeout_s})"
    )
    print(f"  creep over the next 2 s: {creep:.4f} deg")
    still = ev.report("gap_mid", "gap_end", expect_motion=False)
    loop.run([action_from(q) for q in ramp(held, home, 3.0)])
    loop.hold(home, settle_s)
    ok = stop_at < robot.config.command_timeout_s + 0.1 and creep < 0.01
    ok = ok and still
    print(f"A08 {_pf(ok)}")
    return ok


def a09(robot):
    print("\n=== A09: protective stop mid-motion, then unlock and resume ===")
    ev = Evidence("A09_protective_stop")
    loop = Loop(robot)
    home = joint_list(loop.obs)
    target = moved_by(home, 0, 10.0)
    path = ramp(home, target, 5.0)
    half = len(path) // 2
    loop.run([action_from(q) for q in path[:half]])
    driver = robot.driver
    # Count the servoJ calls the controller accepted during the stop.
    # Comparing the returned action with loop.obs is not a test of
    # sending: both are measured poses, read at different times while
    # the arm brakes (issue #60, 1280x720 frames widen the gap).
    accepted = []
    servo_j = driver.servo_j

    def counting_servo_j(*args, **kwargs):
        result = servo_j(*args, **kwargs)
        accepted.append(time.monotonic())
        return result

    with driver._servo_lock:
        driver._control.triggerProtectiveStop()
    driver.servo_j = counting_servo_j
    stopped_at = joint_list(loop.obs)
    survived = 0
    try:
        for q in path[half : half + round(2.0 * control_hz)]:
            loop.step(action_from(q))
            survived += 1
    finally:
        driver.servo_j = servo_j
    none_sent = not accepted
    print(
        f"  servoJ accepted during the stop: {len(accepted)} ({_pf(none_sent)})"
    )
    ev.save("stopped_a", loop.obs)
    loop.idle(1.0)
    ev.save("stopped_b", loop.obs)
    drift = error_deg(joint_list(loop.obs), stopped_at)
    print(f"  loop alive for {survived} steps during the stop")
    print(f"  safety {driver.safety_status()}, drift {drift:.3f} deg")
    still = ev.report("stopped_a", "stopped_b", expect_motion=False)
    driver.unlock_protective_stop()
    print(f"  unlocked: {driver.safety_status()}")
    resume_from = joint_list(loop.obs)
    loop.run([action_from(q) for q in ramp(resume_from, target, 3.0)])
    loop.hold(target, settle_s)
    reached = error_deg(joint_list(loop.obs), target)
    ev.save("resumed", loop.obs)
    resumed = ev.report("stopped_b", "resumed", expect_motion=True)
    loop.run([action_from(q) for q in ramp(target, home, 5.0)])
    loop.hold(home, settle_s)
    print(f"  resumed to target, error {reached:.4f} deg; returned home")
    ok = none_sent and still and resumed
    ok = ok and reached < arrival_tolerance_deg
    print(f"A09 {_pf(ok)}")
    return ok


def main(items):
    factory_items = {"a05": a05, "a06": a06}
    robot_items = {
        "a01": a01,
        "a02": a02,
        "a03": a03,
        "a04": a04,
        "a07": a07,
        "a08": a08,
        "a09": a09,
    }

    def factory(**overrides):
        return make_robot_from_config(make_config(**overrides))

    results = {}
    for item in items:
        if item in factory_items:
            results[item] = factory_items[item](factory)
            continue
        robot = factory()
        robot.connect()
        try:
            results[item] = robot_items[item](robot)
        finally:
            robot.disconnect()
    print("\nsummary:", {k: _pf(v) for k, v in results.items()})
    return all(results.values())


if __name__ == "__main__":
    sys.exit(0 if main(sys.argv[1:]) else 1)
