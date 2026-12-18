# Purpose: issue #51 (user decision 2026-12-17): record the lowest safe
# TCP point the operator jogged the robot to, as the new CaP-X box
# floor. Read-only: no motion. Saves the pose (controller TCP and FK),
# the lowest arm frame, and the three ceiling cameras plus RealSense.
#   .venv/bin/python claude_test/capture_floor_point.py
# ruff: noqa: E501 (claude_test waiver)
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from inspect_robots_ur7e.kinematics import (  # noqa: E402
    default_tcp_offset_m,
    frame_points,
)
from inspect_robots_ur7e.workspace import first_checked_frame  # noqa: E402
from rtde_receive import RTDEReceiveInterface  # noqa: E402
from verify_agent import Cameras  # noqa: E402
from verify_capx_c1 import realsense_snapshot  # noqa: E402
from verify_keyboard_teleop import repo_dir, robot_ip, today  # noqa: E402

out_dir = repo_dir / "docs/verification" / f"{today}_capx_floor_point"


def main():
    out_dir.mkdir(parents=True, exist_ok=True)
    receive = RTDEReceiveInterface(robot_ip)
    tcp = receive.getActualTCPPose()
    joints = [math.degrees(v) for v in receive.getActualQ()]
    safety = receive.getSafetyMode()
    receive.disconnect()
    points = frame_points(joints, default_tcp_offset_m)
    pose = {
        "joints_deg": [round(v, 3) for v in joints],
        "tcp_m": [round(v, 4) for v in tcp[:3]],
        "tcp_rotvec": [round(v, 4) for v in tcp[3:]],
        "fk_tcp_m": [round(float(v), 4) for v in points[-1]],
        "tcp_offset_m": list(default_tcp_offset_m),
        "lowest_arm_frame_z_m": round(
            float(points[first_checked_frame:-1, 2].min()), 4
        ),
        "safety_mode": safety,
    }
    (out_dir / "pose.json").write_text(json.dumps(pose, indent=2) + "\n")
    print(json.dumps(pose))
    cams = Cameras(out_dir)
    try:
        cams.grab("floor")  # writes floor_<camera>.jpg in colour
    finally:
        cams.close()
    realsense_snapshot(out_dir, "floor")
    print(f"saved to {out_dir.relative_to(repo_dir)}")


if __name__ == "__main__":
    main()
