# Purpose: issue #61, spec C3 (user decision 2026-12-18): bring the robot
# back after a protective stop next to the cube. The operator has looked
# at the cell; this script sends the Dashboard's "unlock protective
# stop", waits for the normal safety mode, opens the gripper (the cube
# stays where it is), lifts the TCP straight up to z 0.15 m at 0.05 m/s
# with the orientation kept, and moves to the CaP-X home. It refuses to
# do anything unless the controller is in a protective stop, or, with
# --not-stopped, already in normal mode. `recover()` is also called by
# verify_capx_c3.py between trials (user decision 2026-12-18: release a
# protective stop without asking and go home).
#   .venv/bin/python claude_test/recover_from_stop.py [--not-stopped]
# ruff: noqa: E501 (claude_test waiver)
import argparse
import socket
import sys
import time

sys.path.insert(0, "claude_test")
import verify_capx_c1 as c1  # noqa: E402
import verify_follower as vf  # noqa: E402
from rtde_receive import RTDEReceiveInterface  # noqa: E402

dashboard_port = 29999
safety_normal = 1
safety_protective_stop = 3
unlock_wait_s = 10.0
lift_z_m = 0.15
lift_speed_m_s = 0.05
lift_accel_m_s2 = 0.1


def dashboard(command):
    with socket.create_connection(
        (vf.robot_ip, dashboard_port), timeout=5
    ) as sock:
        sock.recv(1024)  # greeting
        sock.sendall((command + "\n").encode())
        return sock.recv(1024).decode().strip()


class RecoveryError(RuntimeError):
    """The controller was not in the expected mode, or stayed stopped."""


def recover(not_stopped=False):
    """Unlock (unless not_stopped), open the gripper, lift, go home."""
    receive = RTDEReceiveInterface(vf.robot_ip)
    mode = receive.getSafetyMode()
    print(
        "safety mode",
        mode,
        "tcp",
        [round(v, 4) for v in receive.getActualTCPPose()],
    )
    if not_stopped:
        if mode != safety_normal:
            receive.disconnect()
            raise RecoveryError("not in normal mode; nothing done")
    else:
        if mode != safety_protective_stop:
            receive.disconnect()
            raise RecoveryError(
                f"safety mode {mode} is not a protective stop; nothing done"
            )
        print("dashboard:", dashboard("unlock protective stop"))
        deadline = time.monotonic() + unlock_wait_s
        while receive.getSafetyMode() != safety_normal:
            if time.monotonic() > deadline:
                receive.disconnect()
                raise RecoveryError("still stopped after the unlock")
            time.sleep(0.2)
        print("safety mode", receive.getSafetyMode())
    receive.disconnect()
    robot = vf.make_robot_from_config(vf.make_config())
    robot.connect()
    try:
        driver = robot.driver
        print(
            "gripper raw",
            driver.gripper_position(),
            "object",
            driver.gripper_object_detected(),
        )
        driver.gripper_open()
        tcp = list(driver.tcp_pose())
        if tcp[2] < lift_z_m:
            print(
                driver.move_l(
                    tcp[:2] + [lift_z_m] + tcp[3:],
                    lift_speed_m_s,
                    lift_accel_m_s2,
                )
            )
        print("lifted tcp", [round(v, 4) for v in driver.tcp_pose()])
    finally:
        robot.disconnect()
    c1.go_home()
    receive = RTDEReceiveInterface(vf.robot_ip)
    home = [round(v, 4) for v in receive.getActualTCPPose()]
    mode = receive.getSafetyMode()
    receive.disconnect()
    print("home tcp", home, "safety", mode)
    if mode != safety_normal:
        raise RecoveryError(f"safety mode {mode} after going home")
    return {"home_tcp_m": home, "safety_mode": mode}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--not-stopped",
        action="store_true",
        help="skip the unlock; the robot is already in normal mode",
    )
    args = parser.parse_args()
    try:
        recover(args.not_stopped)
    except RecoveryError as error:
        raise SystemExit(str(error)) from error


if __name__ == "__main__":
    main()
