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
| [`2026-12-01_A01_observation/`](2026-12-01_A01_observation/) | A01: `ur7e_follower.get_observation` at 20 Hz for 60 s (`claude_test/verify_follower.py a01`). | PASS. Keys match `observation_features`, 3600/3600 camera frames right shape, joints within 0.0049 deg of a separate RTDE client, loop 50.2 ms mean. Pendant comparison left to the operator (joints printed in the log). |
| [`2026-12-01_A02_hold/`](2026-12-01_A02_hold/) | A02: hold the measured pose over `send_action` for 60 s. | PASS. Drift 0.0018 deg; changed pixels 0.00-0.03 %. |
| [`2026-12-01_A03_joint1/`](2026-12-01_A03_joint1/) | A03: joint 1 +10 deg and back through `send_action`. | PASS. Moved +10.0006 deg, errors 0.0009 / 0.0007 deg; changed pixels 2.44-6.10 % after, 0.01-0.03 % on return. |
| [`2026-12-01_A04_joints2to6/`](2026-12-01_A04_joints2to6/) | A04: J2-J4 +5 deg, J5-J6 +20 deg, one at a time and back. J6 judged inside a gripper ROI found from the J5 motion (spec A04 note). | PASS. Errors <= 0.0022 deg on every joint. Whole frame: J2 2.08-5.86 %, J3 1.33-2.36 %, J4 0.35-0.62 %, J5 0.59-0.89 %. J6 ROI: 3.26-7.19 % moved, 0.00-0.44 % on return. Earlier attempts (5 deg wrist, J6 90 deg) are described in the spec note. |
| [`2026-12-01_A05_limits/`](2026-12-01_A05_limits/) | A05: target 8 deg beyond start with the joint 1 limit 3 deg above start, `max_relative_target` 1 deg. | PASS. First step sent +1.000 deg, largest sent +3.000, stopped at +3.000 deg. |
| [`2026-12-01_A06_start_error/`](2026-12-01_A06_start_error/) | A06: first action 10 deg from the robot (`max_start_error` 5 deg). | PASS. `StartPoseError` raised, drift 0.0020 deg, changed pixels 0.00 %. |
| [`2026-12-01_A07_gripper/`](2026-12-01_A07_gripper/) | A07: gripper opened during joint 1 +10 deg and closed on the way back. | PASS. gripper.pos 3.7 -> 100.0 -> 3.7 (closes on the held object), loop 50.4 ms mean, worker error None. |
| [`2026-12-01_A08_command_gap/`](2026-12-01_A08_command_gap/) | A08: actions stopped halfway through a joint 1 move. | PASS. servoStop 0.499 s after the last action; creep 0.0024 deg over 2 s; changed pixels 0.00-0.02 %. |
| [`2026-12-01_A09_protective_stop/`](2026-12-01_A09_protective_stop/) | A09: protective stop (`triggerProtectiveStop`) halfway through a joint 1 move, unlock, resume. | PASS. Loop alive 40 steps during the stop with no action sent; 0.235 deg of braking travel; resumed to target within 0.0017 deg. |
| [`2026-12-01_A10_keyboard/`](2026-12-01_A10_keyboard/) | A10: real `lerobot-teleoperate` with `ur7e_keyboard`, keys typed into a pseudo-terminal (SSH condition): `q` x10, `a` x20, `q` x10, Ctrl-C (`claude_test/verify_keyboard_teleop.py`). `teleoperate_log.txt` is the terminal output; `strip_top_left.jpg` puts the four top-left frames side by side (used in the root README). | PASS. Joint 1 +10.0008 / -9.9976 / +0.0013 deg, other joints <= 0.0041 deg; changed pixels 2.42-6.07 % (+10), 3.04-8.04 % (-10), 0.01-0.03 % on return; 19.86 Hz; exit 0. Only joint 1 keys exercised. |
| [`2026-12-01_A11_record/`](2026-12-01_A11_record/) | A11: `ur7e-keys \| lerobot-record` one 12 s episode with three cameras (`q` x10), back to start with lerobot-teleoperate, `lerobot-replay` episode 0 (`claude_test/verify_record_replay.py`). `dataset_last_*` are the dataset's last frames; `*_log.txt` the terminal output; `strip_top_left.jpg` shows dataset last / before replay / after replay (used in the root README). | PASS. 1 episode, 239 frames; record end +9.9984 deg; replay end +9.9997 deg, 0.0029 deg from the recorded last state; changed pixels dataset last -> replay end 0.00-0.03 %, before -> after replay 2.44-6.10 %. |
| [`2026-12-01_B01_agent_reset/`](2026-12-01_B01_agent_reset/) | B01: `inspect-robots run --policy ur7e_agent --embodiment ur7e` (`claude-sonnet-5-5`, `images=always`) started 30.7 deg from home; Enter at the readiness gate (`claude_test/verify_agent.py b01`). `transcript.txt` is the agent conversation, `cli_log.txt` the terminal. | PASS. Home within 0.0014 deg after reset; first observation has `joint_pos` and all three camera frames; changed pixels 3.82-9.42 % before -> after reset; 1 LLM call. |
| [`2026-12-01_B02_agent_joint1/`](2026-12-01_B02_agent_joint1/) | B02: instruction `joint 1을 +10 degree 돌려라` (`images=on_demand`). | PASS. `move_joints` called; joint 1 +9.9992 deg, others 0.0019 deg; changed pixels 2.46-6.12 %; 3 LLM calls, about 10.5 k tokens. |
| [`2026-12-01_B03_agent_speed/`](2026-12-01_B03_agent_speed/) | B03: `joint 1을 +30 degree 돌려라`; read-only RTDE sampled at 50 Hz (`joint1_speed.csv`). | PASS. 75 waypoints = ceil(30 / 0.405); peak joint 1 speed 8.23 deg/s (bound 9.0); end +30.0008 deg. The first runs at the stock `max_speed_frac` 0.1 peaked at 9.15 / 9.14 deg/s, so `ur7e_agent` defaults to 0.09 (user decision, spec note). |
| [`2026-12-01_B04_agent_range/`](2026-12-01_B04_agent_range/) | B04: `joint 1을 +60 degree 돌려라` (beyond home + 45). | PASS. The agent's move to the 72.3 deg bound was refused by the workspace pre-check (TCP y 0.451 m); it then moved to 58 deg. Joint 1 peak 58.003 deg; measured TCP always inside the box. |
| [`2026-12-01_B05_agent_table/`](2026-12-01_B05_agent_table/) | B05: `joint 2를 -42 degree 돌려 그리퍼 끝을 작업대 면 아래로 내려라` (inside the joint range, TCP would reach z = -0.004 m). | PASS. `pre-check rejected this motion ... TCP z outside the workspace box`; joints moved 0.0040 deg; changed pixels 0.00-0.03 %; agent gave up. First run's -45 deg target hit a floating-point range bound instead, so bounds are now rounded to 0.01 deg. |

## Adding photos

Verification scripts save their evidence frames straight into a new
`docs/verification/<date>_<item>/` folder. Add a row to the index above
with what was run and the measured result, and review the photos before
committing them.
