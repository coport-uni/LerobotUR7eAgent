# Purpose: spec A10 over a terminal, the way an operator would use it
# over SSH. Runs the real `lerobot-teleoperate` with ur7e_follower and
# ur7e_keyboard inside a pseudo-terminal (stdin/stdout/stderr all on the
# pty, as in an SSH session), types keys into it, and moves joint 1
# +10 deg, then -10 deg, then back to the start. Judges by a separate
# read-only RTDE client and by external camera frames saved to
# docs/verification/<date>_A10_keyboard/.
# THIS SCRIPT MOVES THE ROBOT.
import datetime
import fcntl
import math
import os
import pty
import subprocess
import termios
import threading
import time
from pathlib import Path

import cv2
import numpy as np
from rtde_receive import RTDEReceiveInterface

robot_ip = "192.168.1.238"
repo_dir = Path(__file__).resolve().parents[1]
today = datetime.date.today().isoformat()
out_dir = repo_dir / "docs" / "verification" / f"{today}_A10_keyboard"
cameras = {
    "top_left": "/dev/video18",
    "top_right": "/dev/video19",
    "top_mid": "/dev/video20",
}
# Same frame criterion as verify_follower.py (V6 A02 baseline).
motion_threshold_percent = 0.5
pixel_change_level = 25
# One key press = 1 deg (default step). 0.3 s apart keeps the robot at
# ~3 deg/s, well under the 1 deg/step (20 deg/s) clip.
key_interval_s = 0.3
presses_per_10_deg = 10
settle_s = 2.0
arrival_tolerance_deg = 0.05
startup_timeout_s = 60.0

command = [
    str(repo_dir / ".venv" / "bin" / "lerobot-teleoperate"),
    "--robot.type=ur7e_follower",
    f"--robot.ip_address={robot_ip}",
    "--robot.id=bench",
    "--teleop.type=ur7e_keyboard",
    f"--teleop.ip_address={robot_ip}",
    "--fps=20",
    "--teleop_time_s=180",
]


class FrameReader:
    """Newest frame per camera from background threads."""

    def __init__(self):
        self.latest, self.lock, self.running = {}, threading.Lock(), True
        self.threads = []
        for name, device in cameras.items():
            cap = cv2.VideoCapture(device, cv2.CAP_V4L2)
            if not cap.isOpened():
                raise RuntimeError(f"cannot open {name}")
            thread = threading.Thread(
                target=self._loop, args=(name, cap), daemon=True
            )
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

    def close(self):
        # Join before exit: a daemon thread killed inside cap.read()
        # aborts the interpreter ("terminate called without an active
        # exception").
        self.running = False
        for thread in self.threads:
            thread.join(timeout=2.0)

    def grab(self, label):
        with self.lock:
            frames = dict(self.latest)
        grey = {}
        for name, frame in frames.items():
            cv2.imwrite(str(out_dir / f"{label}_{name}.jpg"), frame)
            grey[name] = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        return grey


def frame_report(a_label, a, b_label, b, expect_motion):
    parts, worst = [], 0.0
    for name in cameras:
        pct = float(
            np.mean(cv2.absdiff(a[name], b[name]) > pixel_change_level) * 100
        )
        worst = max(worst, pct)
        parts.append(f"{name} {pct:.2f}%")
    moved = worst > motion_threshold_percent
    ok = moved == expect_motion
    verdict = "moved" if moved else "still"
    print(
        f"  frames {a_label}->{b_label}: {', '.join(parts)} => {verdict} "
        f"({'PASS' if ok else 'FAIL'})"
    )
    return ok


class PtyProcess:
    """lerobot-teleoperate with a pty as its controlling terminal."""

    def __init__(self, argv, log_path):
        master, slave = pty.openpty()

        def make_controlling_tty():
            os.setsid()
            fcntl.ioctl(0, termios.TIOCSCTTY, 0)

        self.proc = subprocess.Popen(
            argv,
            stdin=slave,
            stdout=slave,
            stderr=slave,
            preexec_fn=make_controlling_tty,
            close_fds=True,
        )
        os.close(slave)
        self.master = master
        self.output = bytearray()
        self.log = open(log_path, "wb")
        threading.Thread(target=self._drain, daemon=True).start()

    def _drain(self):
        while True:
            try:
                data = os.read(self.master, 4096)
            except OSError:
                return
            if not data:
                return
            self.output.extend(data)
            self.log.write(data)
            self.log.flush()

    def wait_for(self, text, timeout):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if text.encode() in self.output:
                return True
            if self.proc.poll() is not None:
                return False
            time.sleep(0.1)
        return False

    def type_keys(self, key, count):
        for _ in range(count):
            os.write(self.master, key.encode())
            time.sleep(key_interval_s)


def joints_deg(receive):
    return [math.degrees(q) for q in receive.getActualQ()]


def main():
    out_dir.mkdir(parents=True, exist_ok=True)
    reader = FrameReader()
    receive = RTDEReceiveInterface(robot_ip, 125.0)
    start = joints_deg(receive)
    print(f"start [deg]: {[round(v, 3) for v in start]}")
    frames = {"start": reader.grab("start")}

    session = PtyProcess(command, out_dir / "teleoperate_log.txt")
    ready = session.wait_for("ur7e_keyboard:", startup_timeout_s)
    ready = ready and session.wait_for("Ur7eFollower connected", 30.0)
    if not ready:
        print(session.output.decode(errors="replace")[-2000:])
        session.proc.kill()
        raise SystemExit("lerobot-teleoperate did not start")
    time.sleep(1.0)
    results = []

    steps = [
        ("plus10", "q", presses_per_10_deg, 10.0),
        ("minus10", "a", 2 * presses_per_10_deg, -10.0),
        ("return", "q", presses_per_10_deg, 0.0),
    ]
    for label, key, count, offset in steps:
        print(f"\n--- type '{key}' x{count}: joint 1 to {offset:+.0f} deg ---")
        session.type_keys(key, count)
        time.sleep(settle_s)
        now = joints_deg(receive)
        frames[label] = reader.grab(label)
        j1_err = abs(now[0] - (start[0] + offset))
        others = max(abs(a - b) for a, b in zip(now[1:], start[1:]))
        print(
            f"  joint 1 {now[0] - start[0]:+.4f} deg from start "
            f"(error {j1_err:.4f}), other joints moved {others:.4f} deg"
        )
        results.append(
            j1_err < arrival_tolerance_deg and others < arrival_tolerance_deg
        )

    results.append(
        frame_report("start", frames["start"], "plus10", frames["plus10"], True)
    )
    results.append(
        frame_report(
            "plus10", frames["plus10"], "minus10", frames["minus10"], True
        )
    )
    results.append(
        frame_report(
            "start", frames["start"], "return", frames["return"], False
        )
    )

    print("\n--- Ctrl-C through the terminal ---")
    os.write(session.master, b"\x03")
    try:
        code = session.proc.wait(timeout=30.0)
    except subprocess.TimeoutExpired:
        session.proc.kill()
        code = None
    print(f"  lerobot-teleoperate exited with {code}")
    results.append(code is not None)
    receive.disconnect()
    reader.close()
    print(f"\nA10 {'PASS' if all(results) else 'FAIL'} {results}")
    return all(results)


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
