# lerobot_teleoperator_ur7e_keyboard

LeRobot 0.7.0 plugin that registers the terminal keyboard teleoperator
`ur7e_keyboard` for `ur7e_follower`. Keys are read from the terminal
(stdin), so it works over SSH; evdev and pynput do not.

## Install

```bash
uv pip install --python .venv/bin/python -e packages/lerobot_teleoperator_ur7e_keyboard
```

LeRobot imports the plugin automatically because the distribution name
starts with `lerobot_teleoperator_`. The package also installs the
`ur7e-keys` command (see Record below).

## Keys

| Key | Action |
|---|---|
| `q` / `a` | joint 1 + / - one step |
| `w` / `s` | joint 2 |
| `e` / `d` | joint 3 |
| `r` / `f` | joint 4 |
| `t` / `g` | joint 5 |
| `y` / `h` | joint 6 |
| `u` / `j` | gripper open / close by `gripper_step` (5) |
| `[` / `]` | step size down / up: 0.1, 0.2, 0.5, 1, 2, 5, 10 deg (default 1) |
| Ctrl-C | quit |

The output is an absolute joint target, the same keys as the
`ur7e_follower` action. The start values come from the robot itself in
`connect()`: a read-only RTDE client for the joints and the Hand-E
socket (63352) for the gripper, because `lerobot-teleoperate` sends no
feedback in 0.7.0. `ur7e_follower` still clips every step to
`max_relative_target` (1 deg per tick at 20 Hz).

## Teleoperate

```bash
lerobot-teleoperate \
  --robot.type=ur7e_follower --robot.ip_address=192.168.1.238 \
  --teleop.type=ur7e_keyboard --teleop.ip_address=192.168.1.238 \
  --fps=20
```

## Record

`lerobot-record` runs its own key listener (n / r / q, arrows) when
stdin is a terminal; it takes part of the key presses and `q` ends the
recording. Pipe the keys in through `ur7e-keys`, which turns that
listener off; episodes then end after `--dataset.episode_time_s`:

```bash
ur7e-keys | lerobot-record \
  --robot.type=ur7e_follower --robot.ip_address=192.168.1.238 \
  --robot.cameras="{top_left: {type: opencv, index_or_path: /dev/video18, width: 1280, height: 720, fps: 20, backend: 200}}" \
  --teleop.type=ur7e_keyboard --teleop.ip_address=192.168.1.238 \
  --dataset.repo_id=local/my_task --dataset.root=/path/to/new_folder \
  --dataset.fps=20 --dataset.num_episodes=1 --dataset.episode_time_s=30 \
  --dataset.push_to_hub=false --dataset.single_task="my task"
```

`ur7e-keys` exits by itself when `lerobot-record` finishes.

## Verification

Real-robot checks A10 (`claude_test/verify_keyboard_teleop.py`) and A11
(`claude_test/verify_record_replay.py`) type keys into a
pseudo-terminal, the same condition as an SSH session. Results are in
`docs/verification/README.md`. Only the joint 1 keys were exercised on
the robot.
