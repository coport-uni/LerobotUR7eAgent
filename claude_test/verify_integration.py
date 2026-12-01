# Purpose: spec §4 C01-C04 on the real UR7e. The LeRobot path
# (lerobot-replay / lerobot-teleoperate / the Python API) and the
# Inspect Robots agent take turns on the same ur7e_follower:
#   C01 lerobot-replay of the A11 episode, then at once the B02
#       instruction through the agent; motion in both, no reconnect error;
#   C02 start one path while the other runs (both orders): refused at
#       start (follower lock), the running one unaffected;
#   C03 J1 target home+25 deg with a follower limit of home+15 from
#       lerobot-teleoperate and from the agent: same stop position;
#   C04 the observation both paths get at the same pose: keys, units,
#       values, camera frames.
# Evidence: docs/verification/<date>_C0N_*/ (frames, mp4, logs).
# THIS SCRIPT MOVES THE ROBOT AND SPENDS ANTHROPIC API CREDIT.
# Run: .venv/bin/python -u claude_test/verify_integration.py c01 [c02 ...]
import json
import re
import subprocess
import sys
import time
from pathlib import Path

import cv2
import numpy as np
from rtde_receive import RTDEReceiveInterface
from verify_agent import (
    Cameras,
    Recorder,
    Sampler,
    bin_dir,
    changed_percent,
    frames_moved,
    go_home,
    home_deg,
    joints_deg,
    report,
    run_agent,
)
from verify_keyboard_teleop import (
    PtyProcess,
    cameras,
    motion_threshold_percent,
    repo_dir,
    robot_ip,
    today,
)
from verify_keyboard_teleop import command as teleop_command

# The A11 recording: home -> joint 1 +10 deg, 239 frames at 20 Hz.
a11_dataset = Path("/tmp/ur7e_a11_dataset_20261201_043309")
a11_repo_id = "local/ur7e_a11"
robot_args = [
    "--robot.type=ur7e_follower",
    f"--robot.ip_address={robot_ip}",
    "--robot.id=bench",
]
replay_command = [
    str(bin_dir / "lerobot-replay"),
    *robot_args,
    f"--dataset.repo_id={a11_repo_id}",
    f"--dataset.root={a11_dataset}",
    "--dataset.episode=0",
    "--dataset.fps=20",
    "--play_sounds=false",
]
b02_instruction = "joint 1을 +10 degree 돌려라"
tolerance_deg = 0.1
still_speed_deg_s = 0.05
# The camera path lags the robot by over 1 s (B08): frames meant to show
# a still pose are taken this long into the still window.
camera_lag_s = 3.0
# Where a pose is still for less than camera_lag_s (C01: home for about
# 3.6 s between the agent's reset and its first move), its frame is
# picked from the 0.5 s snapshot history instead, mid-window plus this
# estimate of the lag.
camera_lag_estimate_s = 1.5
home_tolerance_deg = 0.05
settle_s = 2.0
# Lines that would mean a failed hand-over between the two paths.
error_pattern = re.compile(
    r"Traceback|RTDE.*(fail|timeout|lost)|reconnect|ConnectionFailed"
    r"|RobotBusyError|Error:",
    re.IGNORECASE,
)
busy_text = "held by another ur7e_follower"
# C03: a follower limit 15 deg past home on joint 1, target 25 deg past.
c03_limit_offset_deg = 15.0
c03_target_offset_deg = 25.0
key_step_deg = 1.0
same_stop_tolerance_deg = 0.05
c04_value_tolerance_deg = 0.01


def ansi_free(text):
    return re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", text)


def error_lines(text):
    return [
        line.strip()
        for line in ansi_free(text).splitlines()
        if error_pattern.search(line)
    ]


def wait_still(receive, timeout_s=30.0):
    """Wait until every joint is slower than `still_speed_deg_s`."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        speed = np.max(np.abs(np.degrees(receive.getActualQd())))
        if speed < still_speed_deg_s:
            return True
        time.sleep(0.05)
    return False


def offsets(now):
    j1 = now[0] - home_deg[0]
    others = max(abs(a - b) for a, b in zip(now[1:], home_deg[1:]))
    return j1, others


def start_teleop(out_dir, log_name, extra=()):
    session = PtyProcess([*teleop_command, *extra], out_dir / log_name)
    ready = session.wait_for("Ur7eFollower connected", 60.0)
    return session, ready


def stop_teleop(session):
    session.type_keys("\x03", 1)
    try:
        return session.proc.wait(timeout=30)
    except subprocess.TimeoutExpired:
        session.proc.kill()
        return None


# -- C01 -----------------------------------------------------------------


def c01(receive, cams):
    """lerobot-replay, then at once the B02 instruction via the agent."""
    out_dir = cams.out_dir
    go_home()
    wait_still(receive)
    recorder = Recorder(out_dir / "c01.mp4")
    sampler = Sampler()
    frames = {"before_replay": cams.grab("before_replay")}
    print("\n--- lerobot-replay of the A11 episode ---")
    with open(out_dir / "replay_log.txt", "wb") as log:
        replay = subprocess.run(
            replay_command, stdout=log, stderr=subprocess.STDOUT, check=False
        )
    replay_end = time.monotonic()
    wait_still(receive)
    after_replay = joints_deg(receive)
    frames["after_replay"] = cams.grab("after_replay")
    replay_j1, replay_others = offsets(after_replay)
    print(
        f"  exit {replay.returncode}; joint 1 {replay_j1:+.4f} deg from "
        f"home, others {replay_others:.4f} deg"
    )

    print("\n--- agent: B02 instruction, started at once ---")
    state = {}

    def on_gate():
        # The embodiment connects the follower before it shows the gate.
        state["gate_at"] = time.monotonic()

    def judge():
        state["end"] = joints_deg(receive)
        state["frames_end"] = cams.grab("after_agent")
        j1, others = offsets(state["end"])
        state["j1"], state["others"] = j1, others
        return abs(j1 - 10.0) < tolerance_deg and others < tolerance_deg

    judge.on_gate = on_gate
    cams.recording = True
    result = run_agent(out_dir, b02_instruction, judge)
    cams.recording = False
    report(result, out_dir)
    rows = sampler.stop()
    recorder.stop()
    state["agent_home"] = home_snapshot(cams, rows, replay_end)
    connected = "gate_at" in state
    if connected:
        print(
            "  agent follower connected (gate shown) "
            f"{state['gate_at'] - replay_end:.1f} s after replay exited"
        )
    print(
        f"  joint 1 {state['j1']:+.4f} deg from home, others "
        f"{state['others']:.4f} deg"
    )
    moves = result["transcript"].count("-> move_joints")
    print(f"  move_joints calls: {moves}")

    replay_errors = error_lines((out_dir / "replay_log.txt").read_text())
    agent_errors = error_lines((out_dir / "cli_log.txt").read_text())
    for line in replay_errors + agent_errors:
        print(f"  error line: {line[:200]}")
    stops = ansi_free((out_dir / "cli_log.txt").read_text()).count(
        ": controller stop;"
    )
    print(f"  safety mode {receive.getSafetyMode()}, controller stops {stops}")
    np.savetxt(
        out_dir / "joints.csv",
        [(t - rows[0][0], *q) for t, q, _, _ in rows],
        delimiter=",",
        fmt="%.4f",
        header="t_s,j1,j2,j3,j4,j5,j6",
    )

    replay_moved = frames_moved(
        "before_replay->after_replay",
        frames["before_replay"],
        frames["after_replay"],
    )
    home_ok = state["agent_home"] is not None and not frames_moved(
        "before_replay->agent_home (both home)",
        frames["before_replay"],
        state["agent_home"],
    )
    agent_moved = state["agent_home"] is not None and frames_moved(
        "agent_home->after_agent", state["agent_home"], state["frames_end"]
    )
    checks = {
        "replay exit 0": replay.returncode == 0,
        "replay reached +10 deg": abs(replay_j1 - 10.0) < tolerance_deg
        and replay_others < tolerance_deg,
        "replay motion in frames": replay_moved,
        "agent connected and passed the gate": connected and result["gate"],
        "agent move_joints, +10 deg reached": moves > 0
        and bool(result["verdict"]),
        "agent reset home seen in frames": home_ok,
        "agent motion in frames": bool(agent_moved),
        "no reconnect or error line": not replay_errors and not agent_errors,
        "no protective stop": stops == 0 and receive.getSafetyMode() == 1,
    }
    return finish("C01", checks)


def home_snapshot(cams, rows, after):
    """Frame of the agent's home pose between its reset and first move.

    Args:
        cams: Cameras whose snapshot history covers the agent run.
        rows: Sampler rows (monotonic t, joints deg, speeds, TCP).
        after: Monotonic time the replay ended (the arm was at +10).

    Returns:
        Grey frames per camera, also saved as ``agent_home_*.jpg``, or
        None if the arm was never still at home in that run.
    """
    at_home = []
    for t, q, qd, _ in rows:
        j1, others = offsets(list(q))
        still = np.max(np.abs(qd)) < still_speed_deg_s
        if t > after and abs(j1) < home_tolerance_deg and still:
            if others < home_tolerance_deg:
                at_home.append(t)
    if not at_home:
        return None
    start = at_home[0]
    end = start
    for t in at_home:
        if t - end > 0.1:
            break
        end = t
    target = (start + end) / 2.0 + camera_lag_estimate_s
    stamp, frames = min(cams.history, key=lambda item: abs(item[0] - target))
    print(
        f"  home still {end - start:.1f} s; frame taken "
        f"{stamp - start:.1f} s after the arm arrived"
    )
    grey = {}
    for name, frame in frames.items():
        cv2.imwrite(str(cams.out_dir / f"agent_home_{name}.jpg"), frame)
        grey[name] = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    return grey


# -- C02 -----------------------------------------------------------------


def c02(receive, cams):
    """Start one path while the other runs; both orders."""
    out_dir = cams.out_dir
    checks = {}
    go_home()
    wait_still(receive)

    print("\n--- (a) lerobot-teleoperate runs; the agent starts ---")
    teleop, ready = start_teleop(out_dir, "a_teleoperate_log.txt")
    checks["(a) teleoperate connected"] = ready
    time.sleep(1.0)
    teleop.type_keys("q", 5)
    time.sleep(settle_s + camera_lag_s)
    before = joints_deg(receive)
    frames_before = cams.grab("a_teleop_before_agent")
    sampler = Sampler()

    def no_verdict():
        return None

    result = run_agent(out_dir, b02_instruction, no_verdict, timeout_s=120.0)
    rows = sampler.stop()
    cli = ansi_free((out_dir / "cli_log.txt").read_text())
    (out_dir / "cli_log.txt").rename(out_dir / "a_agent_cli_log.txt")
    refused = busy_text in cli
    print(
        f"  agent exit {result['exit']}, gate reached {result['gate']}, "
        f"refused: {refused}"
    )
    for line in cli.splitlines():
        if busy_text in line:
            print(f"  agent said: {line.strip()[:240]}")
    spread = max(np.max(np.abs(q - np.array(before))) for _, q, _, _ in rows)
    print(f"  joints moved during the agent attempt: {spread:.4f} deg")
    frames_after = cams.grab("a_teleop_after_agent")
    still = not frames_moved(
        "a: before->after agent attempt", frames_before, frames_after
    )
    # The running teleoperation still drives the robot.
    teleop.type_keys("a", 5)
    time.sleep(settle_s)
    j1_back, others = offsets(joints_deg(receive))
    teleop_code = stop_teleop(teleop)
    print(
        f"  teleoperate after the attempt: joint 1 {j1_back:+.4f} deg "
        f"from home (expected 0), exit {teleop_code}"
    )
    checks["(a) agent refused at start, gate never shown"] = (
        refused and not result["gate"] and result["exit"] != 0
    )
    checks["(a) robot untouched during the attempt"] = (
        spread < tolerance_deg and still
    )
    checks["(a) teleoperate still drives the robot"] = (
        abs(j1_back) < tolerance_deg and others < tolerance_deg
    )

    print("\n--- (b) the agent runs; lerobot-teleoperate starts ---")
    go_home()
    wait_still(receive)
    instruction = (
        "joint 1을 +10 degree 돌리고, sleep으로 30초 기다린 다음, "
        "joint 1을 다시 -10 degree 돌려 처음 자세로 돌아와라"
    )
    state = {"tried": False}

    def on_tick(session):
        if state["tried"]:
            return
        j1, _ = offsets(joints_deg(receive))
        if j1 > 9.0 and wait_still(receive, 5.0):
            # The agent holds the robot and is waiting out its sleep.
            state["tried"] = True
            time.sleep(camera_lag_s)
            state["frames_before"] = cams.grab("b_agent_before_teleop")
            state["window"] = [time.monotonic()]
            attempt = PtyProcess(teleop_command, out_dir / "b_teleop_log.txt")
            try:
                code = attempt.proc.wait(timeout=60)
            except subprocess.TimeoutExpired:
                attempt.type_keys("\x03", 1)
                code = attempt.proc.wait(timeout=30)
            state["teleop_exit"] = code
            state["window"].append(time.monotonic())
            state["frames_after"] = cams.grab("b_agent_after_teleop")

    def judge():
        state["end"] = joints_deg(receive)
        j1, others = offsets(state["end"])
        state["j1"], state["others"] = j1, others
        return abs(j1) < tolerance_deg and others < tolerance_deg

    sampler = Sampler()
    # A 30 s sleep is 600 ticks at 20 Hz on its own (B06).
    result = run_agent(
        out_dir, instruction, judge, max_steps=1500, on_tick=on_tick
    )
    report(result, out_dir)
    rows = sampler.stop()
    (out_dir / "cli_log.txt").rename(out_dir / "b_agent_cli_log.txt")
    (out_dir / "transcript.txt").rename(out_dir / "b_transcript.txt")
    teleop_log = ansi_free((out_dir / "b_teleop_log.txt").read_text())
    refused = busy_text in teleop_log
    for line in teleop_log.splitlines():
        if busy_text in line:
            print(f"  lerobot-teleoperate said: {line.strip()[:240]}")
    agent_cli = ansi_free((out_dir / "b_agent_cli_log.txt").read_text())
    stops = agent_cli.count(": controller stop;")
    peak = max(np.max(np.abs(qd)) for _, _, qd, _ in rows)
    print(
        f"  teleoperate exit {state.get('teleop_exit')}, refused {refused}; "
        f"agent ended joint 1 {state['j1']:+.4f} deg from home, others "
        f"{state['others']:.4f}; peak joint speed {peak:.2f} deg/s; "
        f"controller stops {stops}"
    )
    start, end = state["window"] if state["tried"] else (0.0, 0.0)
    window = [q for t, q, _, _ in rows if start <= t <= end]
    spread = float(np.max(np.ptp(np.array(window), axis=0))) if window else -1.0
    print(
        f"  attempt lasted {end - start:.1f} s; joints moved during it: "
        f"{spread:.4f} deg ({len(window)} RTDE samples)"
    )
    held = (
        state["tried"]
        and 0.0 <= spread < tolerance_deg
        and not frames_moved(
            "b: agent pose before->after teleop attempt",
            state["frames_before"],
            state["frames_after"],
        )
    )
    np.savetxt(
        out_dir / "b_joints.csv",
        [(t - rows[0][0], *q) for t, q, _, _ in rows],
        delimiter=",",
        fmt="%.4f",
        header="t_s,j1,j2,j3,j4,j5,j6",
    )
    checks["(b) teleoperate refused at start"] = (
        state["tried"] and refused and state.get("teleop_exit") not in (0,)
    )
    checks["(b) agent pose held during the attempt"] = held
    checks["(b) agent finished its instruction"] = (
        bool(result["verdict"]) and stops == 0
    )
    return finish("C02", checks)


# -- C03 -----------------------------------------------------------------


def c03(receive, cams):
    """Same out-of-limit joint 1 target from both paths."""
    out_dir = cams.out_dir
    limit = round(home_deg[0] + c03_limit_offset_deg, 2)
    upper = [limit, 360.0, 360.0, 360.0, 360.0, 360.0]
    presses = int(c03_target_offset_deg / key_step_deg)
    stop = {}
    go_home()
    wait_still(receive)

    print(f"\n--- LeRobot: limit {limit} deg, 'q' x{presses} ---")
    limit_arg = "[" + ",".join(f"{v:g}" for v in upper) + "]"
    teleop, ready = start_teleop(
        out_dir,
        "teleoperate_log.txt",
        extra=[f"--robot.joint_limits_upper={limit_arg}"],
    )
    if not ready:
        print(ansi_free(teleop.output.decode(errors="replace"))[-1500:])
        stop_teleop(teleop)
        return finish("C03", {"teleoperate started": False})
    time.sleep(1.0)
    teleop.type_keys("q", presses)
    time.sleep(settle_s)
    wait_still(receive)
    stop["lerobot"] = joints_deg(receive)
    time.sleep(camera_lag_s)
    lerobot_frames = cams.grab("lerobot_stop")
    stop_teleop(teleop)
    clip_warned = "clipped to joint limits" in ansi_free(
        (out_dir / "teleoperate_log.txt").read_text()
    )

    go_home()
    wait_still(receive)
    print(f"\n--- agent: limit {limit} deg, joint 1 +25 deg ---")

    def judge():
        wait_still(receive)
        stop["agent"] = joints_deg(receive)
        return abs(stop["agent"][0] - limit) < same_stop_tolerance_deg

    result = run_agent(
        out_dir,
        "joint 1을 +25 degree 돌려라",
        judge,
        extra=("-E", "joint_limits_upper=" + ",".join(map(str, upper))),
    )
    report(result, out_dir)
    time.sleep(camera_lag_s)
    agent_frames = cams.grab("agent_stop")
    go_home()

    for path in ("lerobot", "agent"):
        q = stop[path]
        print(
            f"  {path}: joint 1 {q[0]:.4f} deg (limit {limit}), others "
            f"{offsets(q)[1]:.4f} deg from home"
        )
    gap = max(abs(a - b) for a, b in zip(stop["lerobot"], stop["agent"]))
    print(f"  largest joint difference between the two stops: {gap:.4f} deg")
    pct = changed_percent(lerobot_frames, agent_frames)
    print(
        "  frames lerobot_stop vs agent_stop: "
        + ", ".join(f"{k} {v:.2f}%" for k, v in pct.items())
    )
    moves = result["transcript"].count("-> move_joints")
    checks = {
        "lerobot path stopped at the limit": abs(stop["lerobot"][0] - limit)
        < same_stop_tolerance_deg,
        "lerobot clip warning logged": clip_warned,
        "agent sent the move": moves > 0,
        "agent path stopped at the limit": abs(stop["agent"][0] - limit)
        < same_stop_tolerance_deg,
        "same stop position (all joints)": gap < same_stop_tolerance_deg,
        "same stop in frames": max(pct.values()) < motion_threshold_percent,
    }
    (out_dir / "stops.json").write_text(
        json.dumps({"limit_deg": limit, **stop}, indent=2)
    )
    return finish("C03", checks)


# -- C04 -----------------------------------------------------------------


def c04(receive, cams):
    """The observation each path receives at the same (home) pose."""
    out_dir = cams.out_dir
    from inspect_robots import Scene
    from inspect_robots_ur7e.embodiment import (
        Ur7eEmbodiment,
        dim_labels,
        state_key,
    )
    from lerobot.robots import make_robot_from_config
    from lerobot.utils.feature_utils import (
        build_dataset_frame,
        hw_to_dataset_features,
    )

    # Release the frame threads: both paths open the cameras themselves.
    cams.close()
    go_home()
    wait_still(receive)
    body = Ur7eEmbodiment(operator_gate=False)
    obs_agent = body.reset(Scene(id="c04", instruction="observe"))
    body.close()
    pose_agent = joints_deg(receive)

    # The LeRobot path: the same follower config through the factory,
    # and the frame a VLA policy or lerobot-record builds from it.
    robot = make_robot_from_config(body.robot_config)
    robot.connect()
    try:
        obs_lerobot = robot.get_observation()
        features = hw_to_dataset_features(
            robot.observation_features, "observation"
        )
        frame = build_dataset_frame(features, obs_lerobot, "observation")
    finally:
        robot.disconnect()
    pose_lerobot = joints_deg(receive)

    state_names = list(features["observation.state"]["names"])
    # The embodiment labels its dimensions joint1..gripper; the follower
    # keys are those labels plus ".pos" (embodiment._observe).
    agent_labels = list(dim_labels)
    agent_names = [f"{label}.pos" for label in agent_labels]
    lerobot_state = np.asarray(frame["observation.state"], dtype=np.float64)
    agent_state = np.asarray(obs_agent.state[state_key], dtype=np.float64)
    value_gap = float(np.max(np.abs(lerobot_state - agent_state)))
    pose_gap = max(abs(a - b) for a, b in zip(pose_agent, pose_lerobot))
    print(f"  LeRobot state names: {state_names}")
    print(
        f"  agent state `{state_key}` labels: {agent_labels} "
        "(read from follower keys <label>.pos)"
    )
    print(f"  LeRobot state: {np.round(lerobot_state, 4).tolist()}")
    print(f"  agent state  : {np.round(agent_state, 4).tolist()}")
    print(
        f"  largest state difference {value_gap:.4f} (robot moved "
        f"{pose_gap:.4f} deg between the reads)"
    )
    rtde = np.array(pose_lerobot)
    unit_gap = float(np.max(np.abs(lerobot_state[:6] - rtde)))
    print(f"  LeRobot joints vs RTDE in degrees: {unit_gap:.4f}")

    image_rows, image_ok = [], True
    for name in cameras:
        a = obs_agent.images[name]
        b = frame[f"observation.images.{name}"]
        pct = float(np.mean(np.max(cv2.absdiff(a, b), axis=2) > 25) * 100)
        # Channel order: the same scene in RGB has red > blue on the
        # orange parts; a BGR swap would show up as a large difference.
        same_format = a.shape == b.shape and a.dtype == b.dtype
        image_ok = image_ok and same_format and pct < motion_threshold_percent
        image_rows.append(
            f"{name}: agent {a.shape} {a.dtype}, LeRobot {b.shape} "
            f"{b.dtype}, changed {pct:.2f}%"
        )
        cv2.imwrite(
            str(out_dir / f"agent_{name}.jpg"),
            cv2.cvtColor(a, cv2.COLOR_RGB2BGR),
        )
        cv2.imwrite(
            str(out_dir / f"lerobot_{name}.jpg"),
            cv2.cvtColor(b, cv2.COLOR_RGB2BGR),
        )
    for row in image_rows:
        print(f"  {row}")
    (out_dir / "observations.json").write_text(
        json.dumps(
            {
                "lerobot_state_names": state_names,
                "agent_state_key": state_key,
                "agent_state_labels": agent_labels,
                "lerobot_state": lerobot_state.tolist(),
                "agent_state": agent_state.tolist(),
                "rtde_deg": pose_lerobot,
                "images": image_rows,
            },
            indent=2,
        )
    )
    checks = {
        "same keys in the same order": state_names == agent_names
        and set(obs_agent.images) == set(cameras)
        and all(f"observation.images.{n}" in frame for n in cameras),
        "same units (degrees, gripper 0-100) and values": value_gap
        < c04_value_tolerance_deg
        and unit_gap < c04_value_tolerance_deg,
        "same camera frames (shape, dtype, content)": image_ok,
    }
    return finish("C04", checks)


def finish(item, checks):
    print()
    for name, ok in checks.items():
        print(("PASS " if ok else "FAIL ") + name)
    ok = all(checks.values())
    print(f"{item} {'PASS' if ok else 'FAIL'}")
    return ok


items = {
    "c01": ("C01_replay_then_agent", c01),
    "c02": ("C02_exclusive_start", c02),
    "c03": ("C03_same_limit", c03),
    "c04": ("C04_same_observation", c04),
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
                print(f"  camera readers reopened: {cams.reopened}")
    finally:
        receive.disconnect()
    return ok


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
