# Purpose: find the yellow lamp's position in the robot base frame for the
# B09 proximity metric. Moves the TCP (home orientation) with moveL to a
# given x y z, saves the top_mid / top_right views with the TCP printed,
# so the operator (or Claude reading the images) can align the gripper
# over the lamp. Short-lived helper; THIS SCRIPT MOVES THE ROBOT.
# `unstick` clears a protective stop left in contact with the lamp: unlock,
# lift straight up, then home.
# Run: .venv/bin/python claude_test/locate_lamp.py home | unstick | X Y Z
import math
import sys
import time
from pathlib import Path

import cv2
import numpy as np
from URRobotController import URRobotController

robot_ip = "192.168.1.238"
home_deg = [27.30, -92.27, -72.03, -81.83, 91.21, 2.84]
home_rotvec = [-2.3223, 1.488, -0.2684]
out_dir = Path(
    "/tmp/claude-0/-workspace-LerobotUR7eAgent/"
    "05bc1cef-c414-44bc-a27d-552e00c26a0e/scratchpad/review"
)
speed_m_s = 0.05
unstick_lift_m = 0.10
unstick_speed_m_s = 0.02
cameras = {"top_mid": "/dev/video20", "top_right": "/dev/video19"}
camera_settle_s = 3.0


def grab():
    frames = []
    for device in cameras.values():
        cap = cv2.VideoCapture(device, cv2.CAP_V4L2)
        frame = None
        for _ in range(10):
            ok, candidate = cap.read()
            if ok:
                frame = candidate
        cap.release()
        frames.append(frame)
    return np.hstack(frames)


def main():
    driver = URRobotController(
        robot_ip,
        rtde_frequency=125.0,
        use_ext_urcap=False,
        polyscope_x=False,
        gripper_enabled=False,
        camera_enabled=False,
    )
    driver.connect()
    try:
        rot = cv2.Rodrigues(np.array(home_rotvec))[0]
        print("tool z axis in base frame:", np.round(rot[:, 2], 3))
        if sys.argv[1] == "unstick":
            status = driver.safety_status()
            print("safety:", status)
            if "PROTECTIVE_STOP" in status.upper():
                driver.unlock_protective_stop()
                print("unlocked:", driver.safety_status())
            pose = driver.tcp_pose()
            lifted = [pose[0], pose[1], pose[2] + unstick_lift_m, *pose[3:]]
            driver.move_l(lifted, speed=unstick_speed_m_s)
            print("lifted to", [round(v, 3) for v in driver.tcp_pose()[:3]])
            driver.move_j([math.radians(v) for v in home_deg], speed=0.2)
            label = "unstick_home"
        elif sys.argv[1] == "home":
            driver.move_j([math.radians(v) for v in home_deg], speed=0.2)
            label = "home"
        else:
            x, y, z = (float(v) for v in sys.argv[1:4])
            driver.move_l([x, y, z, *home_rotvec], speed=speed_m_s)
            label = f"{x:.3f}_{y:.3f}_{z:.3f}"
        tcp = driver.tcp_pose()
        print("tcp:", [round(v, 4) for v in tcp])
        time.sleep(camera_settle_s)
        image = grab()
        path = out_dir / f"locate_{label}.jpg"
        cv2.imwrite(str(path), image)
        print("saved", path)
    finally:
        driver.disconnect()


if __name__ == "__main__":
    main()
