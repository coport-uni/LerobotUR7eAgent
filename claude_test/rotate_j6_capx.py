# Turn joint6 between the bench home (2.84 deg) and the CaP-X home
# orientation (-179.976 deg) with the other joints at the bench home,
# and save the three HikVision frames before and after (user request
# 2026-12-17, issue #60). Usage: rotate_j6_capx.py <target_deg> <label>
import math
import sys
import time

import cv2

sys.path.insert(0, "claude_test")
import verify_follower as vf  # noqa: E402

bench_home_deg = [27.30, -92.27, -72.03, -81.83, 91.21, 2.84]
speed_rad_s = 0.3
accel_rad_s2 = 0.5
target_j6 = float(sys.argv[1])
label = sys.argv[2]

robot = vf.make_robot_from_config(vf.make_config())
robot.connect()
ev = vf.Evidence("J6_capx_orientation")
try:
    driver = robot.driver
    start = [math.degrees(q) for q in driver.joints()]
    print("start", [round(a, 3) for a in start])
    others = max(abs(a - b) for a, b in zip(start[:5], bench_home_deg[:5]))
    if others > 0.05:
        raise SystemExit(f"joints 1-5 are {others:.3f} deg off the home")
    time.sleep(vf.settle_s)
    ev.save(f"{label}_before", robot.get_observation())
    target = bench_home_deg[:5] + [target_j6]
    result = driver.move_j(
        [math.radians(a) for a in target], speed_rad_s, accel_rad_s2
    )
    print(result)
    time.sleep(vf.settle_s)
    obs = robot.get_observation()
    ev.save(f"{label}_after", obs)
    end = [math.degrees(q) for q in driver.joints()]
    print("end", [round(a, 3) for a in end])
    print("tcp", [round(v, 4) for v in driver.tcp_pose()])
    print("j6 error", round(abs(end[5] - target_j6), 4), "deg")
    for name in vf.camera_devices:
        print(name, cv2.imread(str(ev.dir / f"{label}_after_{name}.jpg")).shape)
finally:
    robot.disconnect()
