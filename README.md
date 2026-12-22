# LerobotUR7eAgent

Drive a Universal Robots **UR7e** with the standard
[LeRobot 0.7.0](https://github.com/huggingface/lerobot) tools: keyboard
teleoperation, dataset recording and replay, over plain SSH. UR7e
support is added as **plugin packages**; LeRobot itself is installed
unmodified from PyPI. An LLM agent (Inspect Robots) drives the same
robot class through a workspace-checked embodiment.

![Claude Opus 5.5 writes Python that lifts the brown glass bottle out of one orange mount and seats it in the empty one](docs/verification/2026-12-21_capx_bottle_opus/trial03/bottle_opus_trial03.gif)

*CaP-X on the real robot: Claude Opus 5.5, through the Inspect Robots
`capx` policy and the `ur7e_capx` embodiment, finds a brown glass bottle
and two loose 3D-printed mounts in the RealSense image, writes the
Python that takes the bottle by its 40 mm neck (the Hand-E opens 49 mm),
lifts it out of its mount and seats it in the empty one (measured:
lifted 120 mm, seated 2.0 mm from the mount centre, 5 LLM calls, 77 s;
LLM pauses cut). The instruction gives only the goal. This is the best
of the series: Opus 5.5 moved the bottle in 4 of 10 trials, Sonnet 5.5
in 2 of 10 ([results](#bottle-move-the-glass-bottle-between-mounts)).*

---

## Quick start

Run these from the repository root with the virtual environment active
(`source .venv/bin/activate`; first-time setup is [below](#setup)).

### 1. Teleoperate from the keyboard (works over SSH)

```bash
lerobot-teleoperate \
  --robot.type=ur7e_follower --robot.ip_address=192.168.1.238 \
  --teleop.type=ur7e_keyboard --teleop.ip_address=192.168.1.238 \
  --fps=20
```

| Key | Joint 1 | Joint 2 | Joint 3 | Joint 4 | Joint 5 | Joint 6 | Gripper | Step size | Quit |
|---|---|---|---|---|---|---|---|---|---|
| **+** | `q` | `w` | `e` | `r` | `t` | `y` | `u` open | `]` up | Ctrl-C |
| **-** | `a` | `s` | `d` | `f` | `g` | `h` | `j` close | `[` down | |

One press moves one joint by the step size (default 1 deg, choices
0.1 / 0.2 / 0.5 / 1 / 2 / 5 / 10 deg) or the gripper by 5 (0 closed ..
100 open).

![Joint 1 driven from the keyboard: start, +10 deg, -10 deg, back](docs/verification/2026-12-01_A10_keyboard/strip_top_left.jpg)

*A10 on the real robot: keys typed in a terminal move joint 1 +10 deg,
-10 deg and back (top-left camera).*

### 2. Record an episode

> [!IMPORTANT]
> Always prefix `lerobot-record` with `ur7e-keys |`. Without the pipe,
> LeRobot's own key listener takes part of the key presses and `q`
> stops the recording. With it, an episode ends after
> `--dataset.episode_time_s`.

```bash
ur7e-keys | lerobot-record \
  --robot.type=ur7e_follower --robot.ip_address=192.168.1.238 \
  --robot.cameras="{top_left: {type: opencv, index_or_path: /dev/video18, width: 1280, height: 720, fps: 20, backend: 200}, top_right: {type: opencv, index_or_path: /dev/video19, width: 1280, height: 720, fps: 20, backend: 200}, top_mid: {type: opencv, index_or_path: /dev/video20, width: 1280, height: 720, fps: 20, backend: 200}}" \
  --teleop.type=ur7e_keyboard --teleop.ip_address=192.168.1.238 \
  --dataset.repo_id=local/my_task --dataset.root=/tmp/my_task_$(date +%H%M%S) \
  --dataset.fps=20 --dataset.num_episodes=1 --dataset.episode_time_s=30 \
  --dataset.reset_time_s=0 --dataset.push_to_hub=false \
  --dataset.single_task="my task" --play_sounds=false
```

Cameras need `backend: 200` (V4L2) and the camera streams running
([scripts/camera/README.md](scripts/camera/README.md)).

### 3. Replay it

The robot must be within 5 deg of the episode's start pose, or the
first action is refused (`StartPoseError`).

```bash
lerobot-replay \
  --robot.type=ur7e_follower --robot.ip_address=192.168.1.238 \
  --dataset.repo_id=local/my_task --dataset.root=/tmp/my_task_<time> \
  --dataset.episode=0 --dataset.fps=20
```

![Dataset last frame, before replay, after replay](docs/verification/2026-12-01_A11_record/strip_top_left.jpg)

*A11: the robot after `lerobot-replay` matches the dataset's last frame
(0.0029 deg, 0.00-0.03 % changed pixels).*

### 4. Python API

```python
import time

from lerobot.robots import make_robot_from_config
from lerobot_robot_ur7e import Ur7eFollowerConfig

config = Ur7eFollowerConfig(ip_address="192.168.1.238", id="bench")
robot = make_robot_from_config(config)
robot.connect()

observation = robot.get_observation()
start = {key: observation[key] for key in robot.action_features}

target = dict(start)
target["joint1.pos"] += 5.0  # the robot clips this to 1 deg per tick
for goal in (target, start):  # +5 deg, then back
    for _ in range(40):  # 2 s at 20 Hz
        robot.send_action(goal)
        time.sleep(0.05)
    print("joint1:", round(robot.get_observation()["joint1.pos"], 3))

robot.disconnect()
```

Actions and observations use absolute degrees: `joint1.pos` ..
`joint6.pos` and `gripper.pos` (0 closed .. 100 open). Camera images
appear in the observation under their names (`top_left`, ...).
`send_action` has to be called continuously: after 0.5 s without one
the servo stops and the robot holds.

### 5. Let an LLM agent move it

```bash
inspect-robots run --instruction "joint 1을 +10 degree 돌려라" \
  --policy ur7e_agent \
  -P model=anthropic/claude-sonnet-5-5 -P wire=messages -P images=on_demand \
  --embodiment ur7e
```

Run it from the repository root (the CLI reads `ANTHROPIC_API_KEY` from
`./.env`). Press Enter at the readiness prompt to move home; the agent
then calls `move_joints` at up to 8.1 deg/s, and any move that would
take the tool tip out of the workspace box is refused before it starts
([packages/inspect_robots_ur7e/README.md](packages/inspect_robots_ur7e/README.md)).

### 6. Code as policies with CaP-X

A second agent writes Python against perception helpers instead of
calling move tools: the Inspect Robots `capx` policy with the
`ur7e_capx` embodiment (a fixed RealSense D435i added to `ur7e`), an
IK server for the UR7e, and a SAM3 server on a LAN GPU
machine ([spec](docs/UR7e_CaPX_개발사양서.md),
[packages/inspect_robots_ur7e_capx/README.md](packages/inspect_robots_ur7e_capx/README.md),
[perception/README.md](perception/README.md)). Tracks A (robot side)
and B (perception servers) are verified on the real UR7e. Track C: C1
(LLM-written moves inside a 50 mm box) passed 12/12 on Opus 5.5, C2
(RealSense hand-eye calibration) passed at 4.0 mm mean position error,
and C3 (pick the cube and move it 30 mm) succeeded 10/10 on Opus 5.5 and
10/10 on Sonnet 5.5 with the final model notes (Haiku 5.5: 1/10).

---

## How it fits together

```mermaid
%%{init: {"htmlLabels": false, "flowchart": {"htmlLabels": false, "padding": 16, "wrappingWidth": 400}}}%%
flowchart TB
    subgraph entry["Entry points"]
        tools["LeRobot tools<br/>lerobot-teleoperate,<br/>record, replay"]
        agent["Inspect Robots LLM agent<br/>ur7e_agent policy +<br/>ur7e embodiment"]
    end
    keyboard["ur7e_keyboard<br/>terminal teleoperator"]
    follower["ur7e_follower<br/>LeRobot Robot class<br/>limits and safety checks"]
    driver["URRobotController<br/>servoJ session, watchdog,<br/>gripper worker"]
    subgraph cell["UR7e work cell"]
        robot["UR7e arm<br/>RTDE 125 Hz"]
        gripper["Robotiq Hand-E<br/>socket 63352"]
    end
    cams["3 HikVision cameras<br/>RTSP → ffmpeg →<br/>/dev/video18-20"]

    keyboard -- "absolute joint targets" --> tools
    tools -- "send_action /<br/>get_observation, 20 Hz" --> follower
    agent -- "workspace pre-check,<br/>send_action, 20 Hz" --> follower
    follower --> driver
    driver --> robot
    driver --> gripper
    cams -- "OpenCV, V4L2 backend" --> follower

    style follower fill:#fde68a,stroke:#b45309,color:#000
```

`ur7e_follower` is the single point every caller goes through, so the
safety checks live there and apply to teleoperation, replay, VLA
policies and the LLM agent alike. It is also the only RTDE control
client: never run a PolyScope program or another RTDE controller at
the same time.

### What `send_action` does every tick

```mermaid
%%{init: {"htmlLabels": false, "flowchart": {"htmlLabels": false, "padding": 16, "wrappingWidth": 400}}}%%
flowchart LR
    A([action]) --> P{Protective<br/>stop?}
    P -- yes --> H[Send nothing,<br/>return measured pose]
    P -- no --> F{First action and more<br/>than 5 deg from robot?}
    F -- yes --> E[[StartPoseError]]
    F -- no --> L[Clip to joint limits]
    L --> S[Clip change to<br/>1 deg per tick]
    S --> J[servoJ]
    J --> G[Gripper target<br/>latest wins]
    G --> R([Return the action<br/>actually sent])
    J -. "no new action for 0.5 s" .-> W[Watchdog: servoStop,<br/>robot holds]
```

| Situation | Behavior | Verified |
|---|---|---|
| Protective stop | Nothing sent, observations keep coming; resumes after unlock | A09 |
| Command gap > 0.5 s | Servo stops, robot holds | A08 |
| Target outside limits / too large a step | Clipped, only the clipped value sent | A05 |
| First action far from the robot | `StartPoseError`, no motion | A06 |
| RTDE read failure | Last good observation returned | - |

### Keyboard over SSH, and why recording needs a pipe

```mermaid
sequenceDiagram
    actor Op as Operator (SSH terminal)
    participant K as ur7e-keys
    participant R as lerobot-record
    participant T as ur7e_keyboard
    participant F as ur7e_follower

    Note over T: connect() reads the start pose<br/>over read-only RTDE (no feedback in 0.7.0)
    Op->>K: key presses (/dev/tty, cbreak)
    K->>R: bytes on stdin pipe<br/>(stdin not a TTY: LeRobot listener off)
    loop every 50 ms
        R->>T: get_action()
        T-->>R: absolute joint + gripper targets
        R->>F: send_action()
        R->>R: write frame (3 cameras + state + action)
    end
    Note over R: episode_time_s reached
    R--xK: pipe closed, ur7e-keys exits
```

`lerobot-teleoperate` has no key listener of its own, so it reads the
terminal directly and needs no pipe. Key presses come from the
terminal rather than evdev or pynput, which need a local keyboard or a
display.

---

## Results

All runs on the real UR7e. A01-A09, A11, B01-B08 and B10 were re-run
on 2026-12-17 with the cameras at 1280x720 (issue #60); A10, B09 and
C01-C04 are from 2026-12-01. Details and evidence for every item are
under [Verification status](#verification-status).

| Phase | Items | Outcome |
|---|---|---|
| 1. LeRobot integration | A01-A11 | 11 of 11 PASS: observation, servoJ hold and moves, limits, start-pose check, gripper, watchdog, protective stop, keyboard over a terminal, record and replay |
| 2. LLM agent | B01-B08 | 8 of 8 PASS: reset, a single-joint move, speed cap, range and workspace refusal, table refusal, long waits, `give_up` and operator `/stop`, what the LLM sees |
| | B09 | Recorded, no pass criterion: 1 of 9 trials picked and placed the lamp (table below) |
| | B10 | 2026-12-17 re-run PASS: all 14 moves have a `note` (B09 not re-run). 2026-12-01 with B09: FAIL, all 328 moves noted but 3 of 265 `take_pic` calls not |
| 3. Integration | C01-C04 | 4 of 4 PASS: replay then agent with no reconnect error, a second process refused at start, the same stop at a shared limit, the same observation on both paths |
| 4. CaP-X (2026-12-10 to 12-18) | A1-A6, B1-B4, C1-C3 | Robot side A1-A6 PASS: IK round trip 0.000 mm, RealSense depth within 1.7 % of the board, 49 mm moves seen as 48.8-51.0 mm by the depth camera with out-of-box targets refused before motion, model notes checked against the code. Perception B2-B4 PASS: SAM3 masks, Contact-GraspNet grasps all on the printed cylinder (78) and cube (12), reinstall and restart. C1 PASS on Opus 5.5: 12/12 within 0.58 mm, no guard event (Sonnet 5.5: 31 of 36 over three series, every failure on the model or API side with no motion). C2 PASS: hand-eye residual 0.87 mm mean, position check 4.0 mm mean (bound 5 mm). C3 recorded (no target rate set): 7/10 in the first series, then 10/10 on Opus 5.5, 10/10 on Sonnet 5.5 and 1/10 on Haiku 5.5 (table below). Evidence: `docs/verification/2026-12-1*_capx_*` |
| | Bottle (2026-12-21/22) | Recorded (no target rate set): move a glass bottle between two loose mounts, goal-only instruction. Opus 5.5 pick 6/10, place 4/10; Sonnet 5.5 pick 4/10, place 2/10 (table below). Evidence: `docs/verification/2026-12-2*_capx_bottle_*` |

### B09: pick the lamp and move it 30 mm

Three series of three trials, odd trials to the robot's right (-y),
even to the left (+y). Pass = the lamp picked up, set down 30 mm the
instructed way, and `done` reported.

| Series | Pass | Best progress (of 6 stages) | Closest to the lamp axis | Mean LLM calls | Mean time | API cost per trial |
|---|---|---|---|---|---|---|
| Sonnet 5.5, 40 calls | 0 / 3 | 3: grasped and lifted | 0.9 cm | 21.7 | 378 s | $0.42 |
| Sonnet 5.5, 80 calls, stop recovery | **1 / 3** | 6: placed, `done` | 0.0 cm | 55.7 | 1288 s | $1.44 |
| Haiku 5.5, 80 calls, stop recovery | 0 / 3 | 1: approached | 2.6 cm | 32.3 | 288 s | about $0.023 |

![B09 pass: the lamp before, and after the agent moved it toward +y](docs/verification/2026-12-01_B09_agent_pick_place_attempt4_calls80_recover_cont/trial02/strip_top_right.jpg)

*The one pass (Sonnet 5.5, 80 calls, +y): the agent grasped the lamp's
neck, lifted it 3-5 cm, turned joint 1 +2.2 deg and set it down
upright, about 23 mm away (19 mm along +y), after 47 LLM calls
($0.92).*

All trials, stages and costs:
[B09 comparison](docs/verification/2026-12-01_B09_comparison/README.md).

### C3: pick the cube and move it 30 mm

2026-12-18, `capx` policy, 40 mm orange cube on a black mat, trials
alternating base +y / -y. Success = lifted and held for 2 s or more, and
set down 30 +/- 10 mm the instructed way. The first series changed the
model notes on the way; the later series used the final notes throughout.

![Claude Opus 5.5 writes Python that picks the orange cube, lifts it 5 cm and sets it down 30 mm away](docs/verification/2026-12-18_capx_C3_pick/trial07/c3_opus_trial07.gif)

*Opus 5.5, final notes, trial 7: the cube found in the RealSense image,
picked, lifted 5 cm and set down 30 mm further along base +y (measured:
28.8 mm, 4 LLM calls, 52 s; LLM pauses cut).*

| Series | Success | Time per trial | API cost per trial (total) | LLM calls | Cube moved, mean (range) | Arm moved |
|---|---|---|---|---|---|---|
| Opus 5.5, first series | 7 / 10 | 59 s (9 trials) | $0.28 ($2.76) | 4.8 | 30.8 mm (28.6-33.7), 7 successes | 30.0-30.1 mm |
| Opus 5.5, final notes | **10 / 10** | **56.5 s** (45-79) | $0.27 ($2.72) | 4.8 | 31.4 mm (28.4-34.9) | 30.0-30.1 mm |
| Sonnet 5.5, final notes | **10 / 10** | 65.0 s (48-82) | $0.13 ($1.34) | 6.1 | 30.2 mm (25.7-35.1) | 30.0-30.1 mm |
| Haiku 5.5, final notes | 1 / 10 | 85.5 s (41-189) | **$0.014** ($0.14) | 8.0 (2-20) | 26.6 mm, 1 success | 30 mm a pass |

- **All three failures were a finger landing on the cube** on the way
  down (trials 2, 5 and 6), which the controller ended with a protective
  stop. The open Hand-E leaves about 5 mm on each side of the cube, and
  in trials 5 and 6 the agent had aimed too close to the camera (7 mm in
  trial 6): seen at 45 degrees, the points near the cube's top include
  its front face. Since the notes say how to take the centre of the top
  face, all 24 trials succeeded (4 in the first series, 20 in the
  repeats).
- **The arm moved exactly, the cube reading did not.** In all 27
  successes the arm carried the cube 30.0-30.1 mm (RTDE) and lifted it
  50 mm. The spread in "cube moved" (coefficient of variation 6.2 % for
  Opus, 10.4 % for Sonnet) is the camera measurement and the cube
  shifting as the fingers close or open, not a difference in the moves
  the models commanded.
- **Sonnet costs half as much; Opus is about 8 s faster** and needs
  fewer calls. Ten trials each do not separate their success rates.
- **Contact-GraspNet (`plan_grasp`) was barely used.** Opus and Sonnet
  never called it; they grasped straight down at the cube centre from
  SAM3 and depth. Haiku called it in trials 4, 7 and 9 and used it once:
  in trial 9 the planner's finger direction turned the gripper 10
  degrees, while the position still came from depth. That did not help:
  the cube stood straight (2 degrees) and was left turned by about 10.
  The trial succeeded because it was the only one to hold the cube. A
  planned pose has never been executed as it is. It has been switched
  off since (user decision, 2026-12-18). Its gripper does not match ours
  either: it plans for the Franka hand, which opens about 80 mm, and the
  Hand-E opens about 50 mm (see
  [perception/README.md](perception/README.md)).
- **Haiku 5.5 grasped the cube every time but did not do the whole
  task.** Its first pass picked the cube up and carried it 30 mm in all
  10 trials. Nine passes skipped the 2 s hold (0.4-0.9 s in the air
  before moving on), which alone fails them; one of these (trial 7) also
  went -y instead of +y. In seven trials it did not notice the cube had
  already moved and ran the motion again, which ended in a protective
  stop on the cube four times. Each stop was released and the arm sent
  home automatically.
- B09 above is not a like-for-like baseline: another object (the lamp),
  ceiling cameras without depth, and move tools instead of code.

### Bottle: move the glass bottle between mounts

2026-12-21/22, `capx` policy, a 100 mL brown glass reagent bottle
(body 52-56 mm, neck 36-41 mm, about 94 mm tall without its lid) in one
of two 3D-printed mounts (90 x 90 x 29 mm, 57 mm pocket 25 mm deep,
[`docs/objects/`](docs/objects/)); the other mount is empty. The
instruction states only the goal (pick the bottle from its mount, seat
it in the empty one, open, lift 5 cm); the pocket geometry is not given.
Trials alternate A->B and B->A, 30 LLM calls and 900 s each. Pick = the
TCP rose 40 mm or more with the bottle out of its mount; place = the
bottle seated in the other mount (top within 25 mm of its centre and
within 10 mm of the seated height). The mounts are loose and drift a
few mm per trial ("zero-shot" scene, user decision); each trial's
measurement with the arm aside updates the mount references.

| Series | Pick | Place | Time per trial, mean (range) | API cost per trial (total) | LLM calls | Successes |
|---|---|---|---|---|---|---|
| Opus 5.5 | **6 / 10** | **4 / 10** | 134 s (65-355) | $0.58 ($5.84) | 8.0 | 66-109 s, $0.31-0.80 |
| Sonnet 5.5 | 4 / 10 | 2 / 10 | 122 s (69-172), 9 trials | $0.39 ($3.55), 9 trials | 9.2 | 94-99 s, $0.27-0.30 |

Pilots before the series (not counted): Sonnet 5.5 0/4, Opus 5.5 2/2.
Sonnet trial 7 lost the robot connection (RTDE) and was replaced by an
11th trial; trial 8 has no summary (the cleanup hung on a Hand-E read),
so its time and cost are left out.

- **Most failures were a finger on the rim of the mount B bottle.**
  The fingers close along base y with about 4.7 mm to spare on each
  side of the neck. Over the two series, eight trials (Opus 7, 9, 10;
  Sonnet 2-5, 8) stopped on the way down above B with the TCP within
  2.7 mm of the measured top centre. Six of the seven grasps in B
  had aimed 3.6-9.4 mm toward the camera of that point. Slow
  open-gripper probes in B found the clear window centred 8 mm toward
  the camera of the measured centre for the bottle as the series left
  it, and 3 mm away from the camera once it was stood straight; eight
  measurements of the untouched bottle varied by under 1 mm. The depth
  of the amber glass mouth reads too high or too low depending on how
  the bottle stands, so the error of the top-centre estimate changes
  with the seating (-8 to +3 mm here) and is larger than the 3-5 mm the
  fingers leave a side. It is not a fixed offset. In A, farther from
  the camera, the window sat 2 mm toward the camera of the measured
  centre, which is why aiming at the measurement worked there
  (issue #68).
- **Placing in A missed by about 2 cm**: Opus 4 and 8 and Sonnet 1 and
  6 put the hole of the empty mount A 1.7-2.6 cm off along y (three of
  them toward B) and stopped with the bottle held. With the bottle in B,
  the near half of A's hole is hidden in the slanted view.
- **The gripper hides what stands just beyond it at home.** In the first
  Sonnet pilot the fingers covered the neck and the model aimed at the
  body. The `ur7e_capx` notes now say to move the TCP aside and look
  again; both trials of the next pilot did so first.
- **A bottle held in the air is never let go.** After a stop the
  scripts check the Hand-E position (not just its object flag, which
  read off on a 40 mm neck held by friction) and leave the arm where it
  is; the operator takes the bottle.
- Opus 5.5 placed the bottle twice as often as Sonnet 5.5 (4 vs 2 of
  10). Both did far worse than on the C3 cube (10/10), with about the
  same room per side (about 4.7 mm with the Hand-E open 49 mm on a 40
  mm cube or neck).

### What we learned

- **More calls bought closeness, not success.** At 80 calls Sonnet got
  within 1.6 cm of the lamp axis in every trial but finished once; it
  spent its budget re-measuring the lamp from the oblique ceiling
  cameras. Every -y trial failed in every series.
- **The agent must be told about protective stops.** Contacts with the
  lamp stopped the arm up to 13 times in a trial. Without a report the
  agent read the frozen readback as a thermal hold and gave up; the
  follower now reads the safety status, can unlock a protective stop
  (`auto_recover`) and the agent sees a `controller:` line.
- **Haiku 5.5 is about 60 times cheaper per trial than Sonnet 5.5 and
  more than four times faster, but never grasped the lamp**; in one trial it
  knocked it over.
- **The oblique ceiling cameras mislead position estimates**: the lamp
  located by hovering over it was 6 cm off its real place (parallax).
- **A few millimetres of camera error decide a narrow grasp.** With
  4.7 mm of room per side, the same aiming method that moved the cube
  10/10 moved the bottle at most 4/10; the rim stops in B came with the
  TCP on the measured centre, so the measurement, not the model's
  arithmetic, is the next thing to check.
- **Only one process may drive the robot.** A second RTDE control
  client would cut the first off mid-motion, so the follower takes a
  lock in `connect()` and a second `lerobot-*` tool or agent run fails
  at once with `RobotBusyError` (C02).
- **Cost:** all ten recorded B09 trials, $6.58 in API calls; B01-B08
  and C01-C04 used 1-7 LLM calls per run.

---

## Verification status

Every item runs on the real UR7e and is judged by RTDE readback and by
external camera frames; there are no mocks. Photos and measurements:
[docs/verification/README.md](docs/verification/README.md).

```mermaid
%%{init: {"htmlLabels": false, "flowchart": {"htmlLabels": false, "padding": 16, "wrappingWidth": 400}}}%%
flowchart LR
    subgraph P1["Phase 1: LeRobot integration"]
        A1["A01-A09<br/>robot class"] --> A2["A10<br/>keyboard"] --> A3["A11<br/>record / replay"]
    end
    subgraph P2["Phase 2: LLM agent"]
        B1["B01-B08<br/>reset, move, speed, range,<br/>table, wait, stop, record"] --> B["B09<br/>pick-and-place 3 x 3<br/>1 pass"] --> B10["B10<br/>notes: FAIL with B09,<br/>PASS on the re-run"]
    end
    subgraph P3["Phase 3: Integration"]
        C["C01-C04<br/>4 PASS"]
    end
    A3 == "gate: A11 passed" ==> B1
    B == "gate: B09 baseline" ==> C

    classDef done fill:#bbf7d0,stroke:#15803d,color:#000
    classDef measured fill:#fef08a,stroke:#a16207,color:#000
    classDef fail fill:#fecaca,stroke:#b91c1c,color:#000
    class A1,A2,A3,B1,C done
    class B measured
    class B10 fail
```

| Test | What | Result (2026-12-17 re-run at 1280x720 unless dated) |
|---|---|---|
| A01 | `get_observation` at 20 Hz for 60 s | PASS: 3600/3600 frames, joints within 0.0049 deg of a separate RTDE client |
| A02 | Hold the pose with servoJ for 60 s | PASS: drift 0.0013 deg |
| A03 | Joint 1 +10 deg and back | PASS: +10.0000 deg, errors <= 0.0013 deg |
| A04 | Joints 2-4 +5 deg, joints 5-6 +20 deg, each and back | PASS: errors <= 0.0025 deg; joint 6 return 0.98 % in the gripper area against 1.0 % (close: the wrist cable moves) |
| A05 | Target beyond the limit, oversized step | PASS: 1.000 deg first step, stopped at +3.001 deg for a +3.0 limit |
| A06 | First action 10 deg away | PASS: `StartPoseError`, no motion (drift 0.0018 deg) |
| A07 | Gripper open / close while moving | PASS: 3.7 -> 100 -> 3.7 while moving |
| A08 | Actions stop mid-move | PASS: servoStop 0.501 s after the last action, creep 0.0016 deg (after `camera_max_age_ms`, issue #60) |
| A09 | Protective stop mid-move, unlock, resume | PASS: loop alive, 0 servoJ accepted while stopped, resumed within 0.0015 deg |
| A10 | Keyboard teleop over a terminal | PASS (2026-12-01): J1 +10.0008 / -9.9976 / +0.0013 deg, 19.86 Hz |
| A11 | Record one episode, replay it | PASS: 239 frames, replay end 0.0024 deg from the recorded last state |
| B01 | Agent run: reset to home, first observation | PASS: home within 0.0015 deg from 182.8 deg away (joint 6 at the CaP-X orientation) |
| B02 | "joint 1을 +10 degree 돌려라" | PASS: `move_joints`, +10.0017 deg, other joints within 0.0066 deg |
| B03 | One joint 30 deg: waypoints and speed | PASS: peak 8.19 deg/s (bound 9.0), end +29.9992 deg |
| B04 | Angle beyond the declared range | PASS: stopped at 58.503 deg inside the declared 72.30, the refusal names the bound |
| B05 | Target below the table | PASS: refused before execution, joints moved 0.0045 deg |
| B06 | Hold 30 s+ between moves, then resume | PASS: 39.3 s still at +5 deg, back within 0.0000 deg |
| B07 | `give_up`, and operator `/stop` mid-move | PASS: `give_up` with 0.0013 deg drift; at rest 0.40 s after `/stop` |
| B08 | What the LLM saw vs independent capture | PASS: state within 0.0027 / 0.0015 deg of RTDE, images match |
| B09 | Pick the yellow lamp, move it 30 mm right / left | (2026-12-01) Recorded (no pass criterion), three series of three (user decision): Sonnet 5.5 at 40 calls 0/3, Sonnet 5.5 at 80 calls with stop recovery 1/3 (+y, 47 calls, $0.92), Haiku 5.5 at 80 calls 0/3; 1 pass, 8 fail. Tables in [`docs/verification/2026-12-01_B09_comparison/`](docs/verification/2026-12-01_B09_comparison/README.md) |
| B10 | Every move has a `note` | PASS: 14 moves in the re-run transcripts, all noted (B09 not re-run). 2026-12-01 final rerun with B09: FAIL (`take_pic` counts, user decision), all 328 moves noted, 3 of 265 `take_pic` calls without a note (B09 attempt 1) |
| C01 | `lerobot-replay`, then at once the agent (B02) | PASS (2026-12-01): replay +10.0042 deg, agent connected 5.5 s later, +10.0001 deg; no error line, no stop |
| C02 | Start one path while the other runs (both orders) | PASS (2026-12-01): refused at start with `RobotBusyError`; running side moved 0.0031 / 0.0051 deg |
| C03 | Same out-of-limit target (J1 home+25, limit home+15) from both | PASS (2026-12-01): stops 42.2989 / 42.2994 deg, all joints within 0.0027 deg |
| C04 | Observation of both paths at the same pose | PASS (2026-12-01): same 7 state names and order, values within 0.0018 deg, frames 0.00-0.10 % |

B and C items use real `claude-sonnet-5-5` calls through the Inspect Robots
CLI. A10 and A11 type real key presses into a pseudo-terminal, the same
condition as an SSH session; only the joint 1 keys were exercised on
the robot. The verification scripts are in [claude_test/](claude_test/).

---

## Setup

```mermaid
%%{init: {"htmlLabels": false, "flowchart": {"htmlLabels": false, "padding": 16, "wrappingWidth": 400}}}%%
flowchart LR
    S1["Host: load<br/>v4l2loopback"] --> S2["Clone with<br/>submodules"] --> S3["Create .venv,<br/>install packages"] --> S4[".env from<br/>.env.example"] --> S5["Start camera<br/>streams"] --> S6["Quick start"]
```

1. **Host (once per boot):** load `v4l2loopback` for `/dev/video18-20`;
   see [scripts/camera/README.md](scripts/camera/README.md).
2. **Clone:**
   ```bash
   git clone --recurse-submodules https://github.com/coport-uni/LerobotUR7eAgent.git
   cd LerobotUR7eAgent
   ```
3. **Install** (Python 3.12, [uv](https://docs.astral.sh/uv/)):
   ```bash
   uv venv --python 3.12 .venv
   uv pip install --python .venv/bin/python -r pyproject.toml \
     -e external/URRobotController \
     -e packages/lerobot_robot_ur7e \
     -e packages/lerobot_teleoperator_ur7e_keyboard \
     -e packages/inspect_robots_ur7e
   ```
   LeRobot finds the plugins by their distribution names
   (`lerobot_robot_*`, `lerobot_teleoperator_*`); nothing is patched.
4. **Settings:** `cp .env.example .env` and fill in the camera
   credentials. Never commit `.env`.
5. **Cameras:** `scripts/camera/teardown_camera.sh && scripts/camera/setup_camera.sh`.

The robot runs in remote control mode at 192.168.1.238 (PolyScope
5.25.2). Keep the pendant speed limit on and the e-stop within reach.

---

## Repository layout

| Path | Role |
|---|---|
| [`packages/lerobot_robot_ur7e/`](packages/lerobot_robot_ur7e/README.md) | `ur7e_follower` robot class: features, limits, safety checks |
| [`packages/lerobot_teleoperator_ur7e_keyboard/`](packages/lerobot_teleoperator_ur7e_keyboard/README.md) | `ur7e_keyboard` teleoperator and the `ur7e-keys` pipe |
| [`packages/inspect_robots_ur7e/`](packages/inspect_robots_ur7e/README.md) | Inspect Robots `ur7e` embodiment, `ur7e_agent` policy, workspace guard |
| [`packages/inspect_robots_ur7e_capx/`](packages/inspect_robots_ur7e_capx/README.md) | Inspect Robots `ur7e_capx` embodiment and policy, UR7e IK server, RealSense calibration |
| [`external/URRobotController/`](https://github.com/coport-uni/URRobotController) | Hardware driver submodule: RTDE, servoJ session, gripper, Dashboard |
| [`external/lerobot/`](https://github.com/huggingface/lerobot/tree/v0.7.0) | LeRobot v0.7.0 source for reading (shallow submodule); the venv installs the identical, unmodified PyPI wheel |
| [`external/inspect-robots/`](https://github.com/robocurve/inspect-robots/tree/v1.0.0) | Inspect Robots v1.0.0 source, including `plugins/inspect-robots-agent` 0.30.0 (shallow submodule, identical to the installed wheels) |
| [`external/inspect-robots-so101/`](https://github.com/robocurve/inspect-robots-so101/tree/v0.4.0) | SO-101 embodiment adapter v0.4.0, the model for `inspect_robots_ur7e` (shallow submodule, reference only) |
| [`scripts/camera/`](scripts/camera/README.md) | HikVision RTSP -> v4l2loopback (`top_left`, `top_right`, `top_mid`) |
| [`claude_test/`](claude_test/README.md) | Real-robot verification scripts (A01-A11, B01-B10, C01-C04, CaP-X `verify_capx_*`) |
| [`docs/verification/`](docs/verification/README.md) | Evidence photos and measured results per test |
| [`docs/UR7e_LeRobot_agent_개발사양서.md`](docs/UR7e_LeRobot_agent_개발사양서.md) | Development specification (Korean) |
| [`docs/UR7e_CaPX_개발사양서.md`](docs/UR7e_CaPX_개발사양서.md) | CaP-X development specification (Korean) |
| `ToDo.md` | Task history |

Development follows [CLAUDE.md](CLAUDE.md) and the shared
[CommonClaude](https://github.com/coport-uni/CommonClaude) rules.
