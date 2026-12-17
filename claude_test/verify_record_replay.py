# Purpose: spec A11. Records one episode with the real `lerobot-record`
# (ur7e_follower + ur7e_keyboard, three cameras), run exactly as an
# operator would over SSH: `ur7e-keys | lerobot-record ...` in a
# pseudo-terminal, keys typed into the terminal, moving joint 1
# +10 deg; returns to the start pose with lerobot-teleoperate; replays
# the episode with `lerobot-replay`; then compares the dataset's last
# camera frame and state with the robot
# after replay. Evidence goes to docs/verification/<date>_A11_record/.
# THIS SCRIPT MOVES THE ROBOT.
import math
import shlex
import subprocess
import time
from pathlib import Path

import cv2
import numpy as np
from rtde_receive import RTDEReceiveInterface
from verify_keyboard_teleop import (
    PtyProcess,
    arrival_tolerance_deg,
    cameras,
    command,
    motion_threshold_percent,
    pixel_change_level,
    presses_per_10_deg,
    repo_dir,
    robot_ip,
    today,
)

out_dir = repo_dir / "docs" / "verification" / f"{today}_A11_record"
# A fresh folder per run: files are never deleted (handoff principle 11).
dataset_root = Path(f"/tmp/ur7e_a11_dataset_{time.strftime('%Y%m%d_%H%M%S')}")
repo_id = "local/ur7e_a11"
episode_s = 12
bin_dir = repo_dir / ".venv" / "bin"
camera_arg = (
    "{"
    + ", ".join(
        f"{name}: {{type: opencv, index_or_path: {device}, width: 1280, "
        f"height: 720, fps: 20, backend: 200}}"
        for name, device in cameras.items()
    )
    + "}"
)
robot_args = [
    "--robot.type=ur7e_follower",
    f"--robot.ip_address={robot_ip}",
    "--robot.id=bench",
]
record_command = [
    str(bin_dir / "lerobot-record"),
    *robot_args,
    f"--robot.cameras={camera_arg}",
    "--teleop.type=ur7e_keyboard",
    f"--teleop.ip_address={robot_ip}",
    f"--dataset.repo_id={repo_id}",
    f"--dataset.root={dataset_root}",
    "--dataset.fps=20",
    "--dataset.num_episodes=1",
    f"--dataset.episode_time_s={episode_s}",
    "--dataset.reset_time_s=0",
    "--dataset.push_to_hub=false",
    "--dataset.single_task=joint 1 +10 deg by keyboard",
    "--play_sounds=false",
    "--display_data=false",
]
# lerobot-record reads n/r/q from a TTY stdin itself, which would steal
# keys from ur7e_keyboard; piping keys in through ur7e-keys disables
# that listener (see lerobot_teleoperator_ur7e_keyboard/keys.py).
record_pipeline = [
    "bash",
    "-c",
    f"{shlex.quote(str(bin_dir / 'ur7e-keys'))} | {shlex.join(record_command)}",
]
replay_command = [
    str(bin_dir / "lerobot-replay"),
    *robot_args,
    f"--dataset.repo_id={repo_id}",
    f"--dataset.root={dataset_root}",
    "--dataset.episode=0",
    "--dataset.fps=20",
    "--play_sounds=false",
]
flush_frames = 10


def grab(label):
    """Open each camera briefly, keep the newest frame, save it."""
    grey = {}
    for name, device in cameras.items():
        cap = cv2.VideoCapture(device, cv2.CAP_V4L2)
        frame = None
        for _ in range(flush_frames):
            ok, candidate = cap.read()
            if ok:
                frame = candidate
        cap.release()
        if frame is None:
            raise RuntimeError(f"{name}: no frame")
        cv2.imwrite(str(out_dir / f"{label}_{name}.jpg"), frame)
        grey[name] = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    return grey


def compare(a_label, a, b_label, b, expect_motion):
    parts, worst = [], 0.0
    for name in cameras:
        pct = float(
            np.mean(cv2.absdiff(a[name], b[name]) > pixel_change_level) * 100
        )
        worst = max(worst, pct)
        parts.append(f"{name} {pct:.2f}%")
    moved = worst > motion_threshold_percent
    ok = moved == expect_motion
    print(
        f"  frames {a_label}->{b_label}: {', '.join(parts)} => "
        f"{'moved' if moved else 'still'} ({'PASS' if ok else 'FAIL'})"
    )
    return ok


def joints_deg():
    receive = RTDEReceiveInterface(robot_ip, 125.0)
    try:
        return [math.degrees(q) for q in receive.getActualQ()]
    finally:
        receive.disconnect()


def run_keyboard_session(argv, log_name, ready_text, key, count, exit_text):
    session = PtyProcess(argv, out_dir / log_name)
    if not (
        session.wait_for("ur7e_keyboard:", 60.0)
        and session.wait_for(ready_text, 60.0)
    ):
        session.proc.kill()
        raise SystemExit(f"{argv[0]} did not start; see {log_name}")
    time.sleep(1.0)
    session.type_keys(key, count)
    if exit_text is not None:
        # The episode ends on its own and ur7e-keys exits once
        # lerobot-record closes the pipe, so the pipeline finishes
        # without Ctrl-C. bash reports lerobot-record's exit status.
        if not session.wait_for(exit_text, episode_s + 120):
            raise SystemExit(f"no {exit_text!r} in {log_name}")
        return session.proc.wait(timeout=60)
    time.sleep(2.0)
    session.type_keys("\x03", 1)
    return session.proc.wait(timeout=30)


def last_dataset_frames():
    from lerobot.datasets import LeRobotDataset

    dataset = LeRobotDataset(repo_id, root=dataset_root)
    last = dataset[len(dataset) - 1]
    grey = {}
    for name in cameras:
        chw = last[f"observation.images.{name}"].numpy()
        rgb = (np.transpose(chw, (1, 2, 0)) * 255.0).round().astype(np.uint8)
        bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
        cv2.imwrite(str(out_dir / f"dataset_last_{name}.jpg"), bgr)
        grey[name] = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    state = [float(v) for v in last["observation.state"][:6]]
    return dataset, grey, state


def main():
    out_dir.mkdir(parents=True, exist_ok=True)
    results = []
    start = joints_deg()
    frames = {"start": grab("start")}
    print(f"start [deg]: {[round(v, 3) for v in start]}")

    print("\n--- lerobot-record: one episode, 'q' x10 ---")
    code = run_keyboard_session(
        record_pipeline,
        "record_log.txt",
        "Recording episode 0",
        "q",
        presses_per_10_deg,
        exit_text="Exiting",
    )
    recorded_end = joints_deg()
    frames["recorded_end"] = grab("recorded_end")
    print(f"  exit {code}; joint 1 now {recorded_end[0] - start[0]:+.4f} deg")
    results.append(code == 0)

    dataset, dataset_frames, last_state = last_dataset_frames()
    print(
        f"  dataset: {dataset.num_episodes} episode, {len(dataset)} frames, "
        f"features {sorted(k for k in dataset.features if '.' in k)}"
    )
    results.append(dataset.num_episodes == 1 and len(dataset) > 0)

    print("\n--- back to the start with lerobot-teleoperate, 'a' x10 ---")
    code = run_keyboard_session(
        command,
        "return_log.txt",
        "Ur7eFollower connected",
        "a",
        presses_per_10_deg,
        exit_text=None,
    )
    back = joints_deg()
    frames["before_replay"] = grab("before_replay")
    back_err = max(abs(a - b) for a, b in zip(back, start, strict=True))
    print(f"  exit {code}; error to start {back_err:.4f} deg")
    results.append(back_err < arrival_tolerance_deg)

    print("\n--- lerobot-replay episode 0 ---")
    with open(out_dir / "replay_log.txt", "wb") as log:
        code = subprocess.run(
            replay_command, stdout=log, stderr=subprocess.STDOUT, check=False
        ).returncode
    replayed = joints_deg()
    frames["replay_end"] = grab("replay_end")
    state_err = max(
        abs(a - b) for a, b in zip(replayed, last_state, strict=True)
    )
    print(f"  exit {code}; joint 1 {replayed[0] - start[0]:+.4f} deg")
    print(f"  replay end vs recorded last state: {state_err:.4f} deg")
    results.append(code == 0 and state_err < arrival_tolerance_deg)

    results.append(
        compare(
            "before_replay",
            frames["before_replay"],
            "replay_end",
            frames["replay_end"],
            True,
        )
    )
    results.append(
        compare(
            "dataset_last",
            dataset_frames,
            "replay_end",
            frames["replay_end"],
            False,
        )
    )
    results.append(
        compare(
            "recorded_end",
            frames["recorded_end"],
            "replay_end",
            frames["replay_end"],
            False,
        )
    )
    print(f"\nA11 {'PASS' if all(results) else 'FAIL'} {results}")
    return all(results)


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
