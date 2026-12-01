# Verification photos

Photos taken while developing and verifying the UR7e integration. Each
folder is one verification run, named `<date>_<item>`, where the item is
a spec test number (A01-A11, B01-B10, C01-C04) or a short description.

Camera keys: `top_left` = 192.168.1.218, `top_right` = 192.168.1.219,
`top_mid` = 192.168.1.220 (see `scripts/camera/README.md`).

The repository is public. Every photo is reviewed before it is
committed: no people, no readable credentials or screens.

## Index

| Folder | What was run | Result |
|---|---|---|
| [`2026-12-01_camera_pipeline/`](2026-12-01_camera_pipeline/) | Camera bring-up. `rtsp_*.jpg`: one frame per camera grabbed straight from RTSP with ffmpeg. `lerobot_*.jpg`: the same cameras read through the v4l2loopback devices by LeRobot 0.7.0 `OpenCVCamera` (`claude_test/check_lerobot_cameras.py`). | All three cameras 640 x 480. LeRobot read ~24 fps each, but only with `backend=cv2.CAP_V4L2` (PR #5). |
| [`2026-12-01_camera_check/`](2026-12-01_camera_check/) | `claude_test/check_lerobot_cameras.py` after it was changed to save into `docs/verification/`. One LeRobot `OpenCVCamera` frame per camera. | All three `(480, 640, 3)` at 24.1-24.6 fps; the first frames written by a script straight into this folder. |
| [`2026-12-01_V6_servo_A02_A03/`](2026-12-01_V6_servo_A02_A03/) | Servo path in URRobotController (coport-uni/URRobotController#4, script `claude_test/verify_servo_joint1.py`). `a02_start/end_*`: 60 s `servo_j` hold of the current pose at 20 Hz (spec A02). `a03_before/after/return_*`: joint 1 +10 deg and back (spec A03). `a03_strip_*`: before / after / return side by side per camera. | A02 drift 0.0016 deg, changed pixels 0.00-0.02 % (stationary baseline). A03 joint 1 moved +9.9992 deg, errors 0.0009 / 0.0016 deg; changed pixels 2.46-6.10 % after the move and 0.02-0.05 % on return. |

## Adding photos

Verification scripts save their evidence frames straight into a new
`docs/verification/<date>_<item>/` folder. Add a row to the index above
with what was run and the measured result, and review the photos before
committing them.
