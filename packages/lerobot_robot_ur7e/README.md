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

## Safety checks in `send_action`

1. Protective stop: nothing is sent, the measured pose is returned
   (`auto_recover=True` unlocks it first).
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
  --robot.cameras="{top_left: {type: opencv, index_or_path: /dev/video18, width: 640, height: 480, fps: 20, backend: 200}}" \
  --teleop.type=...
```

Cameras must use `backend: 200` (V4L2); see `scripts/camera/README.md`.
Real-robot verification: `claude_test/verify_follower.py`, results in
`docs/verification/README.md`.
