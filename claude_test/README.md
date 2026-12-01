# claude_test

Debug, exploratory, and diagnostic scripts. Not part of CI/CD.

Production-quality tests live in `tests/` (if present).

## Index

| File | Purpose | Findings |
|------|---------|----------|
| `check_lerobot_cameras.py` | Read `top_left` (`/dev/video18`), `top_right` (`/dev/video19`) and `top_mid` (`/dev/video20`) through LeRobot 0.7.0's `OpenCVCamera`, report shape and fps, save one frame each to `docs/verification/<date>_camera_check/`. | 2026-12-01: PASS — all three cameras `(480, 640, 3)` at ~24 fps after loading v4l2loopback on the host. Requires `backend=cv2.CAP_V4L2`: the default ANY backend picks FFMPEG for a `/dev` path and every property set fails (`width_success=False`). |
| `verify_follower.py` | Spec A01-A09 on the real UR7e through the LeRobot path (`make_robot_from_config` -> `get_observation` -> `send_action` at 20 Hz), with evidence frames from the observation cameras saved to `docs/verification/<date>_<item>/`. **Moves the robot** (all but a01, a06). Run: `.venv/bin/python claude_test/verify_follower.py a01 a02 ...` | 2026-12-01: all nine PASS (results in `docs/verification/README.md`). Found: the wrist joints are below the whole-frame camera threshold at 5 deg, so A04 uses 20 deg for J5/J6 and a gripper ROI for J6 (user decision, spec note); A05 must open the session at the measured pose first, or the start-pose check (A06) fires. |
