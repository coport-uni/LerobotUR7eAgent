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
import re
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
model = "anthropic/claude-sonnet-5-5"
home_deg = [27.30, -92.27, -72.03, -81.83, 91.21, 2.84]
max_llm_calls = 20
run_timeout_s = 900.0
gate_text = "press Enter to move home"
verdict_text = "did the robot succeed?"
comment_text = "Enter for none"


class Cameras:
    """Newest frame per ceiling camera from background threads."""

    def __init__(self, out_dir):
        self.out_dir = out_dir
        self.latest, self.lock, self.running = {}, threading.Lock(), True
        self.threads = []
        for name, device in cameras.items():
            cap = cv2.VideoCapture(device, cv2.CAP_V4L2)
            thread = threading.Thread(target=self._loop, args=(name, cap))
            thread.start()
            self.threads.append(thread)
        while len(self.latest) < len(cameras):
            time.sleep(0.05)

    def _loop(self, name, cap):
        while self.running:
            ok, frame = cap.read()
            if ok:
                with self.lock:
                    self.latest[name] = frame
        cap.release()

    def grab(self, label):
        with self.lock:
            frames = dict(self.latest)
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


def run_agent(out_dir, instruction, judge, max_steps=600, extra=()):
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
    deadline = time.monotonic() + run_timeout_s
    while time.monotonic() < deadline and session.proc.poll() is None:
        text = session.output.decode(errors="replace")
        if not answered["gate"] and gate_text in text:
            answered["gate"] = True
            on_gate = getattr(judge, "on_gate", None)
            if on_gate:
                on_gate()
            session.type_keys("\r", 1)
        elif not answered["verdict"] and verdict_text in text:
            answered["verdict"] = True
            verdict = judge()
            session.type_keys("y\r" if verdict else "n\r", 1)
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


items = {
    "b01": ("B01_agent_reset", b01),
    "b02": ("B02_agent_joint1", b02),
    "b03": ("B03_agent_speed", b03),
    "b04": ("B04_agent_range", b04),
    "b05": ("B05_agent_table", b05),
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
