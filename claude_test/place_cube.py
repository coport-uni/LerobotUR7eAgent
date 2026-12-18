# Purpose: issue #63 (C3 on Haiku 5.5): put the orange cube back at a fixed
# start position with the robot, without an LLM, so every model's series
# starts alike (each -y / +y pair drifts the cube a few mm toward the
# camera). Finds the cube like verify_capx_c3.py, grasps it straight down
# with the home orientation, carries it at TCP z 0.05 m and 0.05 m/s, sets
# it down, goes home and measures again. Refuses when the robot is not in
# normal mode, the cube is not found, is turned more than 10 deg from the
# base axes, or lies outside the CaP-X box.
#   .venv/bin/python claude_test/place_cube.py [--x 0.528] [--y -0.186]
# ruff: noqa: E501 (claude_test waiver)
import argparse
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, "claude_test")
import verify_capx_c3 as c3  # noqa: E402
from inspect_robots_capx._servers import Sam3Client  # noqa: E402
from inspect_robots_ur7e_capx.embodiment import (  # noqa: E402
    capx_x_m,
    capx_y_m,
)

grasp_z_m = -0.008
carry_z_m = 0.05
edge_margin_m = 0.01
outside_max_m = 0.004
yaw_max_deg = 10.0


def check_inside(x, y):
    for value, (low, high) in ((x, capx_x_m), (y, capx_y_m)):
        if not low + edge_margin_m <= value <= high - edge_margin_m:
            raise SystemExit(f"({x}, {y}) is too close to the box edge")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--x", type=float, default=0.528)
    parser.add_argument("--y", type=float, default=-0.186)
    args = parser.parse_args()
    receive = c3.RTDEReceiveInterface(c3.robot_ip)
    mode = receive.getSafetyMode()
    receive.disconnect()
    if mode != c3.safety_normal:
        raise SystemExit(f"safety mode {mode}; nothing done")
    if os.environ.get("IP"):
        os.environ.setdefault(
            "CAPX_SAM3_URL", f"http://{os.environ['IP']}:17042"
        )
    sam3 = Sam3Client(os.environ["CAPX_SAM3_URL"])
    out = Path(tempfile.mkdtemp())
    c3.c1.go_home()
    cube = c3.cube_position(sam3, out, "before")
    print("before", cube)
    if not cube["found"]:
        raise SystemExit("cube not found; nothing done")
    turn = cube["yaw_deg"] % 90
    if min(turn, 90 - turn) > yaw_max_deg:
        raise SystemExit("cube is turned; place it by hand")
    # A cube set down at the very edge can read a few mm outside the box
    # (the camera reads y up to 3.7 mm too far toward itself): grasp it at
    # the box edge, never outside.
    x, y = (
        min(max(value, low), high)
        for value, (low, high) in zip(cube["centre_m"], (capx_x_m, capx_y_m))
    )
    if max(abs(x - cube["centre_m"][0]), abs(y - cube["centre_m"][1])) > (
        outside_max_m
    ):
        raise SystemExit("cube is outside the box; place it by hand")
    check_inside(args.x, args.y)
    robot = c3.vf.make_robot_from_config(c3.vf.make_config())
    robot.connect()
    try:
        driver = robot.driver
        rotation = list(driver.tcp_pose())[3:]

        def go(px, py, pz):
            result = driver.move_l(
                [px, py, pz] + rotation, c3.lift_speed_m_s, c3.lift_accel_m_s2
            )
            if not result.motion_ok:
                raise SystemExit(f"move failed: {result}")

        driver.gripper_open()
        go(x, y, carry_z_m + 0.03)
        go(x, y, grasp_z_m)
        driver.gripper_close()
        if not driver.gripper_object_detected():
            driver.gripper_open()
            go(x, y, c3.lift_z_m)
            raise SystemExit("nothing in the gripper")
        go(x, y, carry_z_m)
        go(args.x, args.y, carry_z_m)
        go(args.x, args.y, grasp_z_m)
        driver.gripper_open()
        go(args.x, args.y, c3.lift_z_m)
    finally:
        robot.disconnect()
    c3.c1.go_home()
    print("after", c3.cube_position(sam3, out, "after"))


if __name__ == "__main__":
    main()
