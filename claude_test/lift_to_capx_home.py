# Purpose: issue #51 (user decision 2026-12-17): bring the robot from the
# floor point the operator jogged it to (next to the cube on the mat) to
# the CaP-X home. First a straight moveL up to TCP z 0.15 m at 0.05 m/s
# with the orientation kept, so the long joint6 turn to -180 deg happens
# well above the mat and the cube; then a slow moveJ to the home. Refuses
# to start unless the TCP is within 5 mm of the recorded floor point.
# Saves the ceiling cameras before, after the lift and at home.
#   .venv/bin/python claude_test/lift_to_capx_home.py
# ruff: noqa: E501 (claude_test waiver)
import json
import math
import sys
import time

sys.path.insert(0, "claude_test")
import verify_follower as vf  # noqa: E402
from inspect_robots_ur7e_capx.embodiment import (
    default_capx_home_deg,  # noqa: E402
)

lift_z_m = 0.15
lift_speed_m_s = 0.05
lift_accel_m_s2 = 0.1
joint_speed_rad_s = 0.3
joint_accel_rad_s2 = 0.5
start_tolerance_m = 0.005
floor_dir = vf.repo_dir / "docs/verification" / f"{vf.today}_capx_floor_point"


def main():
    recorded = json.loads((floor_dir / "pose.json").read_text())["tcp_m"]
    home_deg = [float(v) for v in default_capx_home_deg.split(",")]
    robot = vf.make_robot_from_config(vf.make_config())
    robot.connect()
    ev = vf.Evidence("capx_floor_point")
    try:
        driver = robot.driver
        tcp = list(driver.tcp_pose())
        off = max(abs(a - b) for a, b in zip(tcp[:3], recorded))
        print(
            "start tcp",
            [round(v, 4) for v in tcp],
            "off the record",
            round(off * 1000, 1),
            "mm",
        )
        if off > start_tolerance_m:
            raise SystemExit("not at the recorded floor point; nothing moved")
        time.sleep(vf.settle_s)
        ev.save("lift_before", robot.get_observation())
        target = tcp[:2] + [lift_z_m] + tcp[3:]
        print(driver.move_l(target, lift_speed_m_s, lift_accel_m_s2))
        lifted = list(driver.tcp_pose())
        print("lifted tcp", [round(v, 4) for v in lifted])
        time.sleep(vf.settle_s)
        ev.save("lift_after", robot.get_observation())
        print(
            driver.move_j(
                [math.radians(a) for a in home_deg],
                joint_speed_rad_s,
                joint_accel_rad_s2,
            )
        )
        time.sleep(vf.settle_s)
        ev.save("lift_home", robot.get_observation())
        end = [math.degrees(q) for q in driver.joints()]
        print("home joints", [round(a, 3) for a in end])
        print(
            "home error",
            round(max(abs(a - b) for a, b in zip(end, home_deg)), 4),
            "deg",
        )
        print("home tcp", [round(v, 4) for v in driver.tcp_pose()])
    finally:
        robot.disconnect()


if __name__ == "__main__":
    main()
