# lerobot_robot_ur7e

LeRobot 0.7.0 plugin that registers the UR7e as robot type
`ur7e_follower`. It wraps coport-uni/URRobotController and streams
absolute joint targets with servoJ at `control_hz` (20 Hz).

## Install

From the repository root, with the submodule checked out:

```bash
uv pip install --python .venv/bin/python -e external/URRobotController
uv pip install --python .venv/bin/python -e packages/lerobot_robot_ur7e
```

LeRobot imports the plugin automatically because the distribution name
starts with `lerobot_robot_`.

## Features

| Key | Unit |
|---|---|
| `joint1.pos` .. `joint6.pos` | degrees, absolute (observation and action) |
| `gripper.pos` | 0 closed .. 100 open (Hand-E POS 249 .. 3) |
| camera name, e.g. `top_left` | RGB `(height, width, 3)`, observation only |

The TCP pose is not observed; use `robot.get_tcp_pose()`.

## One owner at a time

Only one follower may drive the robot (spec 2.2): a second RTDE
control client would cut the first one off mid-motion. `connect()`
therefore takes an exclusive lock,
`<lock_dir>/ur7e_follower_<ip>.lock` (`lock_dir` defaults to `/tmp`),
before it opens any connection, and `disconnect()` releases it. A
`lerobot-*` tool or the LLM agent started while another holds the
robot fails at once with `RobotBusyError` naming the holder's pid; the
running one is not touched. The kernel drops the lock when a process
exits, so a crashed run never leaves the robot locked. The lock covers
processes on this host only.

## Safety checks in `send_action`

1. Controller stop: nothing is sent, the measured pose is returned.
   The Dashboard safety status is read and kept in
   `robot.stop_report` (`active`, `status`, `stops`, `recoveries`,
   `note`). With `--robot.auto_recover=true` a `PROTECTIVE_STOP` (never
   an emergency or safeguard stop) is unlocked, retried at most once
   per second, without a limit by default (`max_recoveries=0`, each
   unlock counted; a positive value caps them per connection); the
   step clip then restarts from the measured pose.
2. First action after `connect()` must be within `max_start_error`
   (5 deg) of the robot, otherwise `StartPoseError`.
3. Clip to `joint_limits_lower/upper` (defaults are only the +/-360 deg
   hardware range; pass the cell's working range).
4. Clip the change from the previous command to `max_relative_target`
   (1 deg per step = 20 deg/s at 20 Hz).
5. servoJ; without a new action for `command_timeout_s` (0.5 s) the
   servo stops and the robot holds. `hold()` does the same at once.

## Example

```bash
lerobot-teleoperate \
  --robot.type=ur7e_follower --robot.ip_address=192.168.1.238 \
  --robot.cameras="{top_left: {type: opencv, index_or_path: /dev/video18, width: 1280, height: 720, fps: 20, backend: 200}}" \
  --teleop.type=...
```

Cameras must use `backend: 200` (V4L2); see `scripts/camera/README.md`.
`get_observation` accepts camera frames up to `camera_max_age_ms`
(1000 ms) old, not LeRobot's 500 ms: when the servo watchdog stops the
robot, ur_rtde holds the Python GIL for about 500 ms while it drops the
control script, and the camera threads miss frames (issue #60).
Real-robot verification: `claude_test/verify_follower.py`, results in
`docs/verification/README.md`.
