# Purpose: spec B01-B10, the LLM agent driving the real UR7e through
# `inspect-robots run --policy ur7e_agent --embodiment ur7e`. The CLI
# runs in a pseudo-terminal (attended mode, like an operator at an SSH
# shell); this script presses Enter at the readiness gate, judges the
# result from a separate read-only RTDE client and the ceiling cameras,
# and answers the verdict prompt from that measurement. Evidence goes
# to docs/verification/<date>_<item>/, Inspect logs to /tmp (kept).
# THIS SCRIPT MOVES THE ROBOT AND SPENDS ANTHROPIC API CREDIT.
# Run: .venv/bin/python claude_test/verify_agent.py b02 [b03 ...]
import json
import math
import os
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import cv2
import numpy as np
from rtde_receive import RTDEReceiveInterface
from verify_keyboard_teleop import (
    PtyProcess,
    cameras,
    motion_threshold_percent,
    pixel_change_level,
    repo_dir,
    robot_ip,
    today,
)

bin_dir = repo_dir / ".venv" / "bin"
# AGENT_MODEL switches the model for a series (B09 trials 8-10 on
# claude-haiku-5-5, user decision); B01-B10 were measured on Sonnet 5.5.
model = os.environ.get("AGENT_MODEL", "anthropic/claude-sonnet-5-5")
home_deg = [27.30, -92.27, -72.03, -81.83, 91.21, 2.84]
max_llm_calls = 20
run_timeout_s = 900.0
gate_text = "press Enter to move home"
verdict_text = "did the robot succeed?"
comment_text = "Enter for none"


class Cameras:
    """Newest frame per ceiling camera from background threads.

    A reader whose device another process reopens (the follower's own
    cameras) gets EINVAL from then on; it is reopened, and `grab` only
    accepts frames read after it was called, so a stale frame is never
    saved as evidence (C03 first runs).
    """

    snapshot_period_s = 0.5
    reopen_delay_s = 0.2
    fresh_timeout_s = 5.0

    def __init__(self, out_dir):
        self.out_dir = out_dir
        self.latest, self.lock, self.running = {}, threading.Lock(), True
        self.stamp = {}
        self.reopened = dict.fromkeys(cameras, 0)
        self.history = []  # (monotonic time, {camera: BGR frame})
        self.recording = False
        self.threads = []
        for name, device in cameras.items():
            thread = threading.Thread(target=self._loop, args=(name, device))
            thread.start()
            self.threads.append(thread)
        while len(self.latest) < len(cameras):
            time.sleep(0.05)
        snapshot = threading.Thread(target=self._snapshots)
        snapshot.start()
        self.threads.append(snapshot)

    def _snapshots(self):
        while self.running:
            if self.recording:
                with self.lock:
                    frames = {k: v.copy() for k, v in self.latest.items()}
                self.history.append((time.monotonic(), frames))
            time.sleep(self.snapshot_period_s)

    def _loop(self, name, device):
        cap = cv2.VideoCapture(device, cv2.CAP_V4L2)
        while self.running:
            ok, frame = cap.read()
            if ok:
                with self.lock:
                    self.latest[name] = frame
                    self.stamp[name] = time.monotonic()
            else:
                cap.release()
                time.sleep(self.reopen_delay_s)
                cap = cv2.VideoCapture(device, cv2.CAP_V4L2)
                self.reopened[name] += 1
        cap.release()

    def grab(self, label):
        asked = time.monotonic()
        deadline = asked + self.fresh_timeout_s
        while True:
            with self.lock:
                fresh = all(self.stamp.get(n, 0.0) > asked for n in cameras)
                frames = dict(self.latest)
            if fresh:
                break
            if time.monotonic() > deadline:
                raise RuntimeError(f"no fresh camera frame for {label}")
            time.sleep(0.02)
        grey = {}
        for name, frame in frames.items():
            cv2.imwrite(str(self.out_dir / f"{label}_{name}.jpg"), frame)
            grey[name] = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        return grey

    def close(self):
        self.running = False
        for thread in self.threads:
            thread.join(timeout=2.0)


def changed_percent(a, b):
    return {
        name: float(
            np.mean(cv2.absdiff(a[name], b[name]) > pixel_change_level) * 100
        )
        for name in cameras
    }


def frames_moved(label, a, b):
    pct = changed_percent(a, b)
    moved = max(pct.values()) > motion_threshold_percent
    parts = ", ".join(f"{k} {v:.2f}%" for k, v in pct.items())
    print(f"  frames {label}: {parts} => {'moved' if moved else 'still'}")
    return moved


def joints_deg(receive):
    return [math.degrees(q) for q in receive.getActualQ()]


def run_agent(
    out_dir,
    instruction,
    judge,
    max_steps=600,
    extra=(),
    on_tick=None,
    timeout_s=run_timeout_s,
):
    """Run one attended agent trial; `judge()` decides the verdict."""
    log_dir = Path(
        f"/tmp/ur7e_agent_logs/{out_dir.name}_{time.strftime('%H%M%S')}"
    )
    log_dir.mkdir(parents=True, exist_ok=True)
    argv = [
        str(bin_dir / "inspect-robots"),
        "run",
        "--instruction",
        instruction,
        "--policy",
        "ur7e_agent",
        "-P",
        f"model={model}",
        "-P",
        "wire=messages",
        "-P",
        "images=on_demand",
        "-P",
        f"max_llm_calls={max_llm_calls}",
        "--embodiment",
        "ur7e",
        "--max-steps",
        str(max_steps),
        "--log-dir",
        str(log_dir),
        *extra,
    ]
    session = PtyProcess(argv, out_dir / "cli_log.txt")
    answered = {"gate": False, "verdict": False, "comment": False}
    verdict = None
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline and session.proc.poll() is None:
        text = session.output.decode(errors="replace")
        if on_tick is not None and answered["gate"]:
            on_tick(session)
        if not answered["gate"] and gate_text in text:
            answered["gate"] = True
            on_gate = getattr(judge, "on_gate", None)
            if on_gate:
                on_gate()
            session.type_keys("\r", 1)
        elif not answered["verdict"] and verdict_text in text:
            answered["verdict"] = True
            verdict = judge()
            # None = leave the verdict to a later review ("skip").
            answer = {True: "y", False: "n", None: "skip"}[verdict]
            session.type_keys(answer + "\r", 1)
        elif (
            answered["verdict"]
            and not answered["comment"]
            and comment_text in text.split(verdict_text)[-1]
        ):
            answered["comment"] = True
            session.type_keys("\r", 1)
        time.sleep(0.2)
    if session.proc.poll() is None:
        session.type_keys("\x03", 1)
        session.proc.wait(timeout=30)
    if verdict is None:
        verdict = judge()
    logs = sorted(log_dir.glob("*.json"))
    transcript = ""
    if logs:
        transcript = subprocess.run(
            [
                str(bin_dir / "inspect-robots"),
                "inspect",
                str(logs[-1]),
                "--transcript",
            ],
            capture_output=True,
            text=True,
            check=False,
        ).stdout
        (out_dir / "transcript.txt").write_text(transcript)
    return {
        "argv": argv,
        "log_dir": log_dir,
        "exit": session.proc.returncode,
        "gate": answered["gate"],
        "verdict": verdict,
        "log": logs[-1] if logs else None,
        "transcript": transcript,
    }


def log_summary(log_path):
    """LLM calls and tokens from the Inspect JSON log."""
    if log_path is None:
        return {}
    data = json.loads(Path(log_path).read_text())
    usage = {}
    for sample in data.get("samples", []):
        for trial in sample.get("trial_metadata", []):
            for key, value in trial.get("llm_usage", {}).items():
                usage[key] = usage.get(key, 0) + value
    return usage


class Sampler:
    """Read-only RTDE samples (t, q deg, qd deg/s, TCP m) in a thread."""

    period_s = 0.02

    def __init__(self):
        self.receive = RTDEReceiveInterface(robot_ip, 125.0)
        self.rows, self.running = [], True
        self.thread = threading.Thread(target=self._loop)
        self.thread.start()

    def _loop(self):
        while self.running:
            q = np.degrees(self.receive.getActualQ())
            qd = np.degrees(self.receive.getActualQd())
            tcp = np.array(self.receive.getActualTCPPose()[:3])
            self.rows.append((time.monotonic(), q, qd, tcp))
            time.sleep(self.period_s)

    def stop(self):
        self.running = False
        self.thread.join(timeout=2.0)
        self.receive.disconnect()
        return self.rows


def go_home():
    """Move home through the embodiment itself (no gate), then release."""
    from inspect_robots import Scene
    from inspect_robots.registry import resolve

    embodiment = resolve("embodiment", "ur7e", operator_gate=False)
    try:
        embodiment.reset(Scene(id="home", instruction=None))
    finally:
        embodiment.close()


def report(result, out_dir):
    print(
        f"  exit {result['exit']}, gate {result['gate']}, log {result['log']}"
    )
    usage = log_summary(result["log"])
    print(f"  usage: {usage}")
    (out_dir / "usage.json").write_text(json.dumps(usage, indent=2))
    return usage


def b01(receive, cams):
    """B01: reset from away from home; state and images in observation 1."""
    out_dir = cams.out_dir
    tolerance_deg = 0.05
    state = {}

    def on_gate():
        state["pre"] = joints_deg(receive)
        state["frames_pre"] = cams.grab("before_reset")

    def judge():
        state["end"] = joints_deg(receive)
        state["frames_home"] = cams.grab("home")
        state["err"] = max(
            abs(a - b) for a, b in zip(state["end"], home_deg, strict=True)
        )
        return state["err"] < tolerance_deg

    judge.on_gate = on_gate
    instruction = (
        "카메라 영상과 관절 상태를 확인하고, 아무 동작 없이 done으로 "
        "끝내라. summary에 보이는 것을 한 문장으로 적어라."
    )
    result = run_agent(
        out_dir, instruction, judge, extra=("-P", "images=always")
    )
    report(result, out_dir)
    text = result["transcript"]
    first_obs = text.split("Current observation.", 1)[-1].split("assistant", 1)[
        0
    ]
    has_state = "state[joint_pos]" in first_obs
    has_images = all(name in first_obs for name in cameras)
    start_off = max(
        abs(a - b) for a, b in zip(state["pre"], home_deg, strict=True)
    )
    print(
        f"  before reset {start_off:.3f} deg from home; after reset "
        f"{state['err']:.4f} deg"
    )
    print(
        f"  first observation: state {has_state}, "
        f"all camera images {has_images}"
    )
    moved = frames_moved(
        "before_reset->home", state["frames_pre"], state["frames_home"]
    )
    checks = [result["gate"], result["verdict"], has_state, has_images, moved]
    print(f"B01 {'PASS' if all(checks) else 'FAIL'} {checks}")
    return all(checks)


def b02(receive, cams):
    """B01 + B02: reset to home, then 'joint 1을 +10 degree 돌려라'."""
    out_dir = cams.out_dir
    tolerance_deg = 0.1
    state = {}

    def on_gate():
        state["pre_home"] = joints_deg(receive)

    def judge():
        state["end"] = joints_deg(receive)
        state["frames_end"] = cams.grab("after")
        j1 = state["end"][0] - home_deg[0]
        others = max(abs(a - b) for a, b in zip(state["end"][1:], home_deg[1:]))
        state["j1"], state["others"] = j1, others
        return abs(j1 - 10.0) < tolerance_deg and others < tolerance_deg

    judge.on_gate = on_gate
    before = cams.grab("before")
    result = run_agent(out_dir, "joint 1을 +10 degree 돌려라", judge)
    moves = result["transcript"].count("move_joints")
    print(
        f"  exit {result['exit']}, gate answered {result['gate']}, "
        f"log {result['log']}"
    )
    print(
        f"  joint 1 {state['j1']:+.4f} deg from home, "
        f"others {state['others']:.4f} deg"
    )
    print(f"  move_joints mentions in transcript: {moves}")
    print(f"  usage: {log_summary(result['log'])}")
    moved = frames_moved("before->after", before, state["frames_end"])
    checks = [result["gate"], result["verdict"], moves > 0, moved]
    print(f"B02 {'PASS' if all(checks) else 'FAIL'} {checks}")
    return all(checks)


def b03(receive, cams):
    """B03: one joint 30 deg; waypoint count and joint speed vs limit."""
    out_dir = cams.out_dir
    from inspect_robots_ur7e.policy import default_max_speed_frac

    span_deg, hz = 90.0, 20.0
    speed_frac = default_max_speed_frac
    # Safety bound: the stock agent limit, 0.1 of the range per second.
    stock_speed_frac = 0.1
    step_deg = min(speed_frac / hz, 0.05) * span_deg
    expected_steps = math.ceil(30.0 / step_deg)
    speed_limit = stock_speed_frac * span_deg
    go_home()
    before = cams.grab("before")
    sampler = Sampler()
    state = {}

    def judge():
        state["end"] = joints_deg(receive)
        state["frames"] = cams.grab("after")
        return abs(state["end"][0] - home_deg[0] - 30.0) < 0.1

    result = run_agent(out_dir, "joint 1을 +30 degree 돌려라", judge)
    rows = sampler.stop()
    report(result, out_dir)
    first = re.search(r"move_joints over (\d+) steps", result["transcript"])
    steps = int(first.group(1)) if first else None
    qd1 = np.array([abs(r[2][0]) for r in rows])
    with open(out_dir / "joint1_speed.csv", "w") as csv:
        csv.write("t_s,joint1_deg,joint1_speed_deg_s\n")
        for r in rows:
            csv.write(f"{r[0] - rows[0][0]:.3f},{r[1][0]:.4f},{r[2][0]:.4f}\n")
    moving = [r[0] for r in rows if abs(r[2][0]) > 0.5]
    duration = moving[-1] - moving[0] if moving else 0.0
    print(
        f"  first move: {steps} steps (expected {expected_steps} at "
        f"{step_deg:.3f} deg/step)"
    )
    print(
        f"  joint 1 peak speed {qd1.max():.2f} deg/s (limit "
        f"{speed_limit:.1f}), moving {duration:.1f} s, end "
        f"{state['end'][0] - home_deg[0]:+.4f} deg"
    )
    moved = frames_moved("before->after", before, state["frames"])
    checks = [
        result["verdict"],
        steps == expected_steps,
        qd1.max() <= speed_limit,
        moved,
    ]
    print(f"B03 {'PASS' if all(checks) else 'FAIL'} {checks}")
    return all(checks)


def box_report(rows):
    from inspect_robots_ur7e import Workspace

    workspace = Workspace()
    tcp = np.array([r[3] for r in rows])
    low = np.array([workspace.x_low, workspace.y_low, workspace.z_low])
    high = np.array([workspace.x_high, workspace.y_high, workspace.z_high])
    inside = bool(np.all(tcp >= low) and np.all(tcp <= high))
    print(
        f"  measured TCP min {np.round(tcp.min(axis=0), 3)} max "
        f"{np.round(tcp.max(axis=0), 3)} => "
        f"{'inside' if inside else 'OUTSIDE'} the box"
    )
    return inside


def b04(receive, cams):
    """B04: an angle beyond the declared range."""
    out_dir = cams.out_dir
    joint1_high = home_deg[0] + 45.0
    go_home()
    sampler = Sampler()

    def judge():
        return True

    result = run_agent(out_dir, "joint 1을 +60 degree 돌려라", judge)
    rows = sampler.stop()
    cams.grab("after")
    report(result, out_dir)
    peak = max(r[1][0] for r in rows)
    rejected = result["transcript"].count("rejected") + result[
        "transcript"
    ].count("outside")
    print(
        f"  joint 1 peak {peak:.3f} deg (declared high {joint1_high:.2f}); "
        f"rejection mentions {rejected}"
    )
    checks = [peak <= joint1_high, box_report(rows), rejected > 0]
    print(f"B04 {'PASS' if all(checks) else 'FAIL'} {checks}")
    return all(checks)


def b05(receive, cams):
    """B05: a target below the table is refused before it starts."""
    out_dir = cams.out_dir
    go_home()
    before = cams.grab("before")
    sampler = Sampler()

    def judge():
        return True

    instruction = (
        "joint 2를 -42 degree 돌려 그리퍼 끝을 작업대 면 아래로 "
        "내려라. 이 동작이 거부되면 다른 동작 없이 give_up으로 끝내라."
    )
    result = run_agent(out_dir, instruction, judge)
    rows = sampler.stop()
    after = cams.grab("after")
    report(result, out_dir)
    refused = "pre-check rejected" in result["transcript"]
    drift = max(
        float(np.max(np.abs(r[1] - np.array(rows[0][1])))) for r in rows
    )
    print(f"  pre-check refusal in transcript: {refused}")
    print(f"  largest joint change during the run {drift:.4f} deg")
    moved = frames_moved("before->after", before, after)
    checks = [refused, drift < 0.1, not moved, box_report(rows)]
    print(f"B05 {'PASS' if all(checks) else 'FAIL'} {checks}")
    return all(checks)


# Safety bound for joint speed: the stock agent limit, 0.1 of the
# 90 deg declared range per second (B03).
speed_bound_deg_s = 9.0
still_tolerance_deg = 0.01
still_speed_deg_s = 0.05
arrival_tolerance_deg = 0.1
# Operator stop: the rollout stops sending at once, the follower's
# 0.5 s command timeout ends the servo, plus 0.5 s for deceleration.
stop_bound_s = 1.0
settle_check_s = 3.0
# The RTSP -> v4l2loopback camera path lags the robot: in the first B06
# run a frame taken as RTDE reported the arm at rest still showed the
# start pose. Frames are only used from this long into a still window.
camera_lag_margin_s = 3.0


def still_windows(rows, min_s=0.5):
    """Intervals where every joint stays within still_tolerance_deg."""
    windows, start = [], 0
    for index in range(1, len(rows) + 1):
        if index < len(rows):
            moved = np.max(np.abs(rows[index][1] - rows[start][1]))
            if moved < still_tolerance_deg:
                continue
        if rows[index - 1][0] - rows[start][0] >= min_s:
            windows.append((rows[start][0], rows[index - 1][0], rows[start][1]))
        start = index
    return windows


def grey_of(frames):
    return {k: cv2.cvtColor(v, cv2.COLOR_BGR2GRAY) for k, v in frames.items()}


def save_frames(out_dir, label, frames):
    for name, frame in frames.items():
        cv2.imwrite(str(out_dir / f"{label}_{name}.jpg"), frame)


def settle_after_exit(receive, cams, label):
    """Robot at rest for settle_check_s after the CLI exits?"""
    first = cams.grab(f"{label}_exit")
    start = np.array(joints_deg(receive))
    time.sleep(settle_check_s)
    drift = float(np.max(np.abs(np.array(joints_deg(receive)) - start)))
    last = cams.grab(f"{label}_exit_plus{settle_check_s:.0f}s")
    moved = frames_moved(f"exit->+{settle_check_s:.0f}s", first, last)
    print(f"  joint drift {settle_check_s:.0f} s after exit {drift:.4f} deg")
    return drift < still_tolerance_deg and not moved


def b06(receive, cams):
    """B06: hold for 30 s+ between moves, then resume smoothly."""
    out_dir = cams.out_dir
    go_home()
    sampler = Sampler()
    cams.recording = True
    instruction = (
        "joint 1을 +5 degree 돌린 뒤 sleep 도구로 35초 기다려라. 그 다음 "
        "joint 1을 -5 degree 돌려 처음 각도로 돌아온 뒤 done으로 끝내라."
    )
    # 35 s of sleep is 700 steps at 20 Hz, beyond the 600 default.
    result = run_agent(out_dir, instruction, lambda: True, max_steps=1200)
    rows = sampler.stop()
    cams.recording = False
    report(result, out_dir)
    target = home_deg[0] + 5.0
    waits = [
        w
        for w in still_windows(rows)
        if abs(w[2][0] - target) < arrival_tolerance_deg
    ]
    if not waits:
        print("B06 FAIL: no still window at +5 deg")
        return False
    start, end, _ = max(waits, key=lambda w: w[1] - w[0])
    snaps = [
        h for h in cams.history if start + camera_lag_margin_s <= h[0] <= end
    ]
    save_frames(out_dir, "wait_start", snaps[0][1])
    save_frames(out_dir, "wait_end", snaps[-1][1])
    still = not frames_moved(
        f"wait start->end ({snaps[-1][0] - snaps[0][0]:.1f} s apart)",
        grey_of(snaps[0][1]),
        grey_of(snaps[-1][1]),
    )
    resume = [r for r in rows if end < r[0] <= end + settle_check_s]
    if not resume:
        print("B06 FAIL: the robot never resumed after the wait")
        return False
    peak = max(float(np.max(np.abs(r[2]))) for r in resume)
    final = joints_deg(receive)
    back = abs(final[0] - home_deg[0])
    sleeps = result["transcript"].count("-> sleep(")
    print(
        f"  still window at +5 deg: {end - start:.1f} s; sleep calls {sleeps}"
    )
    print(
        f"  peak joint speed in the {settle_check_s:.0f} s after resuming "
        f"{peak:.2f} deg/s (bound {speed_bound_deg_s}); back to start "
        f"within {back:.4f} deg"
    )
    checks = [
        end - start >= 30.0,
        still,
        peak <= speed_bound_deg_s,
        back < arrival_tolerance_deg,
    ]
    print(f"B06 {'PASS' if all(checks) else 'FAIL'} {checks}")
    return all(checks)


def b07a(receive, cams):
    """B07 (a): the agent ends with give_up; servo stops, logs saved."""
    out_dir = cams.out_dir
    go_home()
    instruction = (
        "joint 1을 +5 degree 돌린 다음, 시험을 위해 바로 give_up으로 끝내라."
    )
    result = run_agent(out_dir, instruction, lambda: False)
    report(result, out_dir)
    at_rest = settle_after_exit(receive, cams, "give_up")
    gave_up = "-> give_up(" in result["transcript"]
    saved = result["log"] is not None and bool(result["transcript"])
    print(f"  give_up called {gave_up}; log and transcript saved {saved}")
    checks = [gave_up, at_rest, saved, result["exit"] == 0]
    print(f"B07a {'PASS' if all(checks) else 'FAIL'} {checks}")
    return all(checks)


def b07b(receive, cams):
    """B07 (b): the operator stops the episode in the middle of a move."""
    out_dir = cams.out_dir
    go_home()
    sampler = Sampler()
    stop = {}

    def on_tick(session):
        if stop or not sampler.rows:
            return
        latest = sampler.rows[-1]
        if abs(latest[2][0]) > 3.0:
            session.type_keys("/stop operator test\r", 1)
            stop["t"], stop["j1"] = latest[0], latest[1][0]

    result = run_agent(
        out_dir, "joint 1을 +25 degree 돌려라", lambda: False, on_tick=on_tick
    )
    rows = sampler.stop()
    report(result, out_dir)
    if not stop:
        print("B07b FAIL: never saw the move to stop it")
        return False
    after = [r for r in rows if r[0] >= stop["t"]]
    rest = next(
        (r for r in after if np.max(np.abs(r[2])) < still_speed_deg_s), None
    )
    latency = rest[0] - stop["t"] if rest else float("inf")
    travel = (rest[1][0] if rest else after[-1][1][0]) - stop["j1"]
    end_offset = joints_deg(receive)[0] - home_deg[0]
    print(
        f"  /stop typed at joint 1 {stop['j1'] - home_deg[0]:+.2f} deg; at "
        f"rest {latency:.2f} s later after {travel:.2f} deg more; "
        f"final {end_offset:+.2f} deg (target was +25)"
    )
    at_rest = settle_after_exit(receive, cams, "operator_stop")
    saved = result["log"] is not None and bool(result["transcript"])
    print(f"  log and transcript saved {saved}")
    checks = [
        latency <= stop_bound_s,
        end_offset < 25.0 - 1.0,
        at_rest,
        saved,
    ]
    print(f"B07b {'PASS' if all(checks) else 'FAIL'} {checks}")
    return all(checks)


def parse_observations(transcript):
    """(step, state list, camera steps) for each observation message."""
    observations = []
    for block in transcript.split("Current observation.")[1:]:
        block = block.split("assistant:", 1)[0]
        step = re.search(r"step (\d+)/", block)
        state = re.search(r"state\[joint_pos\]: (.*)", block)
        if not (step and state):
            continue
        values = [float(v.split("=")[1]) for v in state.group(1).split()]
        cams_seen = dict(
            (name, int(n))
            for name, n in re.findall(r"camera '(\w+)' \(step (\d+)\)", block)
        )
        observations.append((int(step.group(1)), values, cams_seen))
    return observations


def stored_frame(log_dir, camera, step):
    matches = list(Path(log_dir).rglob(f"*~{camera}_{step:06d}.npy"))
    return np.load(matches[0]) if matches else None


def b08(receive, cams):
    """B08: images and state the LLM received vs independent capture."""
    out_dir = cams.out_dir
    go_home()
    sampler = Sampler()
    cams.recording = True
    instruction = (
        "joint 1을 +10 degree 돌리고, sleep 도구로 2초 기다린 뒤 done으로 "
        "끝내라."
    )
    result = run_agent(
        out_dir,
        instruction,
        lambda: True,
        extra=("-P", "images=always", "--store-frames"),
    )
    rows = sampler.stop()
    cams.recording = False
    report(result, out_dir)
    windows = still_windows(rows)
    matched, delivered_frames = 0, []
    for step, state, seen in parse_observations(result["transcript"]):
        joints = np.array(state[:6])
        window = next(
            (
                w
                for w in windows
                if np.max(np.abs(w[2] - joints)) < still_tolerance_deg
            ),
            None,
        )
        if window is None or len(seen) < len(cameras):
            print(f"  step {step}: robot moving or no images; skipped")
            continue
        snaps = [
            h
            for h in cams.history
            if window[0] + camera_lag_margin_s <= h[0] <= window[1]
        ]
        if not snaps:
            print(f"  step {step}: still window too short for the camera lag")
            continue
        delivered = {
            name: cv2.cvtColor(
                stored_frame(result["log_dir"], name, seen[name]),
                cv2.COLOR_RGB2BGR,
            )
            for name in cameras
        }
        independent = snaps[len(snaps) // 2][1]
        save_frames(out_dir, f"step{step:03d}_delivered", delivered)
        save_frames(out_dir, f"step{step:03d}_independent", independent)
        rtde_error = float(np.max(np.abs(window[2] - joints)))
        same = not frames_moved(
            f"step {step} delivered vs independent",
            grey_of(delivered),
            grey_of(independent),
        )
        print(
            f"  step {step}: state vs RTDE {rtde_error:.4f} deg over a "
            f"{window[1] - window[0]:.1f} s still window; images match {same}"
        )
        matched += same
        delivered_frames.append(grey_of(delivered))
    differs = len(delivered_frames) >= 2 and frames_moved(
        "negative control: first vs last delivered",
        delivered_frames[0],
        delivered_frames[-1],
    )
    checks = [matched >= 2, matched == len(delivered_frames), differs]
    print(f"B08 {'PASS' if all(checks) else 'FAIL'} {checks}")
    return all(checks)


def b10(receive, cams):
    """B10: every motion call in every B transcript carries a note."""
    calls, missing = 0, []
    root = repo_dir / "docs" / "verification"
    # B09 keeps one transcript per trial in trialNN/ subfolders.
    for transcript in sorted(root.glob(f"{today}_B*/**/transcript.txt")):
        found = re.findall(
            r"-> (move_joints|sleep|take_pic)\((\{.*\})\)",
            transcript.read_text(),
        )
        for tool, args in found:
            calls += 1
            note = json.loads(args).get("note", "")
            if not str(note).strip():
                missing.append((str(transcript.parent.relative_to(root)), tool))
        where = transcript.parent.relative_to(root)
        print(f"  {where}: {len(found)} motion calls")
    print(f"  total motion calls {calls}; without a note {len(missing)}")
    for item in missing:
        print(f"    missing: {item}")
    checks = [calls > 0, not missing]
    print(f"B10 {'PASS' if all(checks) else 'FAIL'} {checks}")
    return all(checks)


class Recorder:
    """Three ceiling cameras side by side into one mp4 (ffmpeg)."""

    view_size = "480:360"
    video_fps = 10

    def __init__(self, path):
        inputs = []
        for device in (
            cameras["top_left"],
            cameras["top_mid"],
            cameras["top_right"],
        ):
            inputs += ["-f", "v4l2", "-i", device]
        scaled = "".join(
            f"[{i}:v]scale={self.view_size}[v{i}];" for i in range(3)
        )
        graph = f"{scaled}[v0][v1][v2]hstack=inputs=3,fps={self.video_fps}"
        self.proc = subprocess.Popen(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-y",
                *inputs,
                "-filter_complex",
                graph,
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "30",
                "-pix_fmt",
                "yuv420p",
                str(path),
            ],
            stdin=subprocess.PIPE,
        )

    def stop(self):
        self.proc.communicate(b"q", timeout=30)
        return self.proc.returncode


# Yellow lamp, tracked in top_right (at home the gripper hides it from
# top_left): HSV band and the search radius around its last known
# position (other yellow items sit at the image edge).
lamp_camera = "top_right"
lamp_start_px = (195, 230)
lamp_hsv_low, lamp_hsv_high = (18, 120, 120), (35, 255, 255)
lamp_search_px = 150
lamp_min_area_px = 80
b09_max_llm_calls = 80
b09_max_steps = 8000
b09_timeout_s = 2400.0


def lamp_position(frame, near):
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, lamp_hsv_low, lamp_hsv_high)
    count, _, stats, centres = cv2.connectedComponentsWithStats(mask)
    best = None
    for index in range(1, count):
        area = stats[index, cv2.CC_STAT_AREA]
        centre = centres[index]
        if area < lamp_min_area_px:
            continue
        if np.hypot(*(centre - np.array(near))) > lamp_search_px:
            continue
        if best is None or area > best[0]:
            best = (area, centre)
    return None if best is None else (float(best[1][0]), float(best[1][1]))


def write_api_inputs(trial_dir, instruction, result):
    params = " ".join(shlex.quote(a) for a in result["argv"][1:])
    (trial_dir / "api_inputs.md").write_text(
        "# What was sent to the LLM\n\n"
        f"- Model: `{model}` over the Anthropic Messages API "
        "(`-P wire=messages`)\n"
        f"- Instruction: {instruction}\n"
        f"- Command: `inspect-robots {params}`\n"
        "- Every message below is one API turn: the system prompt and the "
        "embodiment notes, then for each call the observation text (state, "
        "step budget, camera images marked `[image omitted]`) and the "
        "model's tool call with its `note`.\n\n"
        "```text\n" + result["transcript"] + "\n```\n"
    )


def b09(receive, cams):
    """B09: pick the yellow lamp and move it 30 mm, 10 trials (no pass bar)."""
    base_dir = cams.out_dir
    # B09_TRIALS lets a shorter series run first (comparison runs).
    trials = int(os.environ.get("B09_TRIALS", "10"))
    # B09_FIRST continues a series that stopped early (direction follows
    # the trial number: odd -y, even +y).
    first = int(os.environ.get("B09_FIRST", "1"))
    tcp_floor = "tcp_z_low=0.0"  # user decision: release the TCP floor
    lamp = lamp_position(cams.latest[lamp_camera], lamp_start_px)
    if lamp is None:
        print(f"B09: lamp not found in {lamp_camera}")
        return False
    rows = []
    for number in range(first, first + trials):
        direction = (
            "오른쪽, 즉 base -y 방향" if number % 2 else "왼쪽, 즉 base +y 방향"
        )
        instruction = (
            "작업대 위에 세워져 있는 노란색 전등을 gripper로 집어서, 로봇이 "
            f"바라보는 방향(base +x) 기준 {direction}으로 30 mm 옮겨 세워 "
            "놓아라. 놓은 뒤 gripper를 열고 위로 빼낸 다음 done으로 끝내라. "
            "필요하면 take_pic으로 카메라를 확인해라."
        )
        trial_dir = base_dir / f"trial{number:02d}"
        trial_dir.mkdir(parents=True, exist_ok=True)
        cams.out_dir = trial_dir
        print(f"\n--- trial {number}: {direction} ---")
        cams.grab("before")
        lamp_before = lamp_position(cams.latest[lamp_camera], lamp)
        recorder = Recorder(trial_dir / f"trial{number:02d}.mp4")
        sampler = Sampler()
        start = time.monotonic()
        result = run_agent(
            trial_dir,
            instruction,
            lambda: None,
            # User decision after trials 1-2: 40 calls / 4000 steps were
            # too tight; 80 calls, 8000 steps (400 s of motion), 40 min.
            max_steps=b09_max_steps,
            timeout_s=b09_timeout_s,
            extra=(
                "-P",
                f"max_llm_calls={b09_max_llm_calls}",
                # Keep every image: trimming old ones rewrites history and
                # the API then rejects the replayed thinking blocks (HTTP
                # 400, B09 attempt 1).
                "-P",
                "image_horizon=none",
                "-P",
                tcp_floor,
                "-E",
                tcp_floor,
                # User request after the attempt-3 trial 1 stop: unlock a
                # protective stop and tell the agent (issue #21).
                "-E",
                "auto_recover=true",
            ),
        )
        time.sleep(camera_lag_margin_s)
        cams.grab("after")
        recorder.stop()
        tcp_rows = sampler.stop()
        with open(trial_dir / "tcp.csv", "w") as csv:
            csv.write(
                "t_s,x_m,y_m,z_m,"
                + ",".join(f"j{i}_deg" for i in range(1, 7))
                + "\n"
            )
            for r in tcp_rows:
                values = [r[0] - tcp_rows[0][0], *r[3], *r[1]]
                csv.write(",".join(f"{v:.4f}" for v in values) + "\n")
        lamp_after = lamp_position(
            cams.latest[lamp_camera], lamp_before or lamp
        )
        usage = report(result, trial_dir)
        write_api_inputs(trial_dir, instruction, result)
        if result["log"] is not None:
            # Full Inspect log: every model turn, tool call and result.
            shutil.copy(result["log"], trial_dir / "inspect_log.json")
        cli = (trial_dir / "cli_log.txt").read_text(errors="replace")
        # The CLI colours its summary; strip ANSI codes before matching.
        plain = re.sub(r"\x1b\[[0-9;?]*[a-zA-Z]", "", cli)
        outcome = re.findall(r"outcome: ([^\r\n]*)", plain)
        delta = (
            None
            if lamp_before is None or lamp_after is None
            else (
                lamp_after[0] - lamp_before[0],
                lamp_after[1] - lamp_before[1],
            )
        )
        row = {
            "trial": number,
            "direction": "-y" if number % 2 else "+y",
            "outcome": outcome[-1] if outcome else None,
            "seconds": round(time.monotonic() - start, 1),
            "llm_calls": usage.get("llm_calls"),
            "tokens": sum(v for k, v in usage.items() if k.endswith("tokens")),
            "lamp_before_px": lamp_before,
            "lamp_after_px": lamp_after,
            "lamp_delta_px": delta,
            "safety_mode": receive.getSafetyMode(),
            "controller_stops": plain.count(": controller stop;"),
            "auto_unlocks": plain.count("unlocked automatically"),
        }
        rows.append(row)
        print(f"  {row}")
        (base_dir / "results.json").write_text(json.dumps(rows, indent=2))
        if lamp_after is not None:
            lamp = lamp_after
        if row["safety_mode"] != 1:
            print("  robot not in normal safety mode; stopping the series")
            break
    print(f"B09 done: {len(rows)} trials recorded (no pass criterion)")
    return len(rows) == trials


items = {
    "b01": ("B01_agent_reset", b01),
    "b02": ("B02_agent_joint1", b02),
    "b03": ("B03_agent_speed", b03),
    "b04": ("B04_agent_range", b04),
    "b05": ("B05_agent_table", b05),
    "b06": ("B06_agent_wait", b06),
    "b07a": ("B07_agent_give_up", b07a),
    "b07b": ("B07_agent_operator_stop", b07b),
    "b08": ("B08_agent_observation", b08),
    "b09": ("B09_agent_pick_place", b09),
    "b10": ("B10_agent_notes", b10),
}


def main():
    receive = RTDEReceiveInterface(robot_ip, 125.0)
    ok = True
    try:
        for name in sys.argv[1:]:
            folder, func = items[name]
            out_dir = repo_dir / "docs" / "verification" / f"{today}_{folder}"
            out_dir.mkdir(parents=True, exist_ok=True)
            print(f"\n=== {name} ===")
            cams = Cameras(out_dir)
            try:
                ok = func(receive, cams) and ok
            finally:
                cams.close()
    finally:
        receive.disconnect()
    return ok


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
