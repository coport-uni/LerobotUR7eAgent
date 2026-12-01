# claude_test

Debug, exploratory, and diagnostic scripts. Not part of CI/CD.

Production-quality tests live in `tests/` (if present).

## Index

| File | Purpose | Findings |
|------|---------|----------|
| `check_lerobot_cameras.py` | Read `top_left` (`/dev/video18`), `top_right` (`/dev/video19`) and `top_mid` (`/dev/video20`) through LeRobot 0.7.0's `OpenCVCamera`, report shape and fps, save one frame each to `docs/verification/<date>_camera_check/`. | 2026-12-01: PASS — all three cameras `(480, 640, 3)` at ~24 fps after loading v4l2loopback on the host. Requires `backend=cv2.CAP_V4L2`: the default ANY backend picks FFMPEG for a `/dev` path and every property set fails (`width_success=False`). |
| `verify_follower.py` | Spec A01-A09 on the real UR7e through the LeRobot path (`make_robot_from_config` -> `get_observation` -> `send_action` at 20 Hz), with evidence frames from the observation cameras saved to `docs/verification/<date>_<item>/`. **Moves the robot** (all but a01, a06). Run: `.venv/bin/python claude_test/verify_follower.py a01 a02 ...` | 2026-12-01: all nine PASS (results in `docs/verification/README.md`). Found: the wrist joints are below the whole-frame camera threshold at 5 deg, so A04 uses 20 deg for J5/J6 and a gripper ROI for J6 (user decision, spec note); A05 must open the session at the measured pose first, or the start-pose check (A06) fires. |
| `verify_keyboard_teleop.py` | Spec A10 over a terminal as an SSH operator would: runs the real `lerobot-teleoperate` (`ur7e_follower` + `ur7e_keyboard`) with a pseudo-terminal as its controlling tty, types `q`/`a` into it to move joint 1 +10 / -10 deg and back, then Ctrl-C. Judged by a read-only RTDE client and camera frames in `docs/verification/<date>_A10_keyboard/`. **Moves the robot.** | 2026-12-01: PASS (J1 +10.0008 / -9.9976 / +0.0013 deg, 19.86 Hz, exit 0). lerobot-teleoperate sends no feedback in 0.7.0, so the keyboard reads its start pose over read-only RTDE. Camera reader threads must be joined before exit or the interpreter aborts. |
| `verify_record_replay.py` | Spec A11: `ur7e-keys \| lerobot-record` (three cameras) in a pseudo-terminal, `q` x10 = joint 1 +10 deg in one 12 s episode; back to start with lerobot-teleoperate; `lerobot-replay` episode 0; compares the dataset's last frame and state with the robot after replay. Dataset in a new `/tmp/ur7e_a11_dataset_<time>` per run. **Moves the robot.** | 2026-12-01: PASS (239 frames, replay end 0.0029 deg from the recorded last state, frames 0.00-0.03 %). lerobot-record needs `lerobot[dataset]`; its own TTY key listener steals keys and quits on `q`, hence the `ur7e-keys` pipe, which must exit when the pipe closes or the pipeline hangs. |
