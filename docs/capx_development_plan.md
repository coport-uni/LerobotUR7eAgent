# UR7e code-as-policy (capx) development plan

Revision 3, 2026-12-10. Tracks issue #36 (research: issue #35).

English summary. The reference document is the Korean development
specification `docs/UR7e_CaPX_개발사양서.md`; where the two differ, the
specification wins.

## 1. Goal

Run the Inspect Robots `capx` code-as-policy policy on the UR7e: an LLM
writes Python each turn, the code calls perception and IK helpers, and
the queued motion runs through the existing UR7e safety chain. First
target task: pick up one small object from the table.

## 2. Resources as of 2026-12-10

| Resource | State |
|---|---|
| UR7e + Robotiq Hand-E, `lerobot_robot_ur7e`, `inspect_robots_ur7e` | Verified earlier (A01-A11, B01-B10) |
| HikVision cameras `top_left`, `top_right`, `top_mid` | Working, RGB only |
| RealSense D435i | Connected on USB 3.2, 30 fps color + aligned depth (`docs/verification/2026-12-10_realsense_check/`). Mounted too low; must be raised |
| GPU container | Reachable over SSH. RTX 3090 24 GB (4.4 GB in use at check time), driver 591.59, CUDA 13.1, Ubuntu 22.04, Python 3.10.12. No `uv`, no Docker inside. Only `/workspace` survives a restart |
| GPU service ports | 17042, 17044, 17046, 17048 reachable from the robot-side container (tested with temporary listeners) |
| Hugging Face | Read token valid for the operator's account; SAM3 gating request pending (download answers 403 until accepted) |
| ChArUco board | `docs/calibration/charuco_7x5_38mm_a4.pdf` generated; not printed or mounted yet |
| `inspect-robots-capx` 0.4.0 | In `external/inspect-robots/plugins/`; not installed yet |

Host address, credentials and tokens live only in the gitignored `.env`.

## 3. Decisions

| Topic | Decision |
|---|---|
| Repository | Everything stays in this repository: robot side under `packages/`, GPU side under `perception/` |
| Robot-side package | `packages/inspect_robots_ur7e_capx`, copied from `inspect_robots_ur7e`; embodiment name `ur7e_capx`. The follower and the driver are dependencies, not copies |
| Agent loop | Inspect Robots `capx` plugin, unmodified |
| Perception | CaP-X `default` set: SAM3 and Contact-GraspNet. The plugin calls only `/segment`, `/plan` and `/ik`, so the `full` profile adds nothing yet |
| CaP-X source | Pinned as the `external/cap-x` submodule (reference only); fixes go in `perception/` wrappers, never in the submodule |
| GPU runtime | Native inside the GPU container, which is already a container: no Docker inside it. One `uv` environment per model under `/workspace`; a setup script and a start script give reproducibility |
| Ports | SAM3 17042, Contact-GraspNet 17044; 17046 and 17048 spare |
| Code flow | Edit and commit only on the robot-side container. Before verification, copy the working tree's `perception/` to the GPU clone over SSH; after merge, `git pull` on the GPU clone. No GitHub credentials on the GPU container |
| Depth camera | One fixed D435i (eye-to-hand), 0.5-0.71 m from the workspace centre, 45-60 degrees downward |
| IK | Own server with the CaP-X `/ik` protocol, analytic UR solution, answers in degrees at the Hand-E tip (0.18 m TCP offset). Runs on the robot side |
| Motion before calibration | A4 and C1 may move the TCP inside a +/-50 mm box per axis around the start (home) pose |
| LLM | Claude through the existing `ANTHROPIC_API_KEY` |

## 4. Layout

```
packages/inspect_robots_ur7e_capx/   robot side (track A)
perception/                          GPU side (track B)
  sam3/        environment (pyproject, uv.lock), server wrapper
  graspnet/    environment, server wrapper
  setup.sh     rebuilds both environments from the repository
  start_servers.sh
  README.md
external/cap-x/                      CaP-X, pinned submodule
docs/capx_development_plan.md        this plan
docs/calibration/                    board PDF, calibration results
docs/verification/<date>_<step>/     evidence photos
```

Kept out of the repository (GPU container, under `/workspace`):
weights, the Hugging Face cache (`HF_HOME`), `uv` environments and
Python installs, tokens.

## 5. Architecture

```
Robot-side container                         GPU container (RTX 3090)
--------------------                         ------------------------
inspect-robots --policy capx
  --embodiment ur7e_capx
    | Python from Claude, exec per turn
    |-- segment(text)   -------- HTTP -----> SAM3 server             :17042
    |-- plan_grasp(mask) ------- HTTP -----> Contact-GraspNet server :17044
    |-- solve_ik(pos, quat) -> UR7e IK server :8116 (local, CPU)
    |-- move_to_joints / open_gripper / close_gripper
    v
  guards: clamp, delta limit, workspace (FK), 50 mm box (A4, C1)
    v
  Ur7eFollower (1 deg per tick, watchdog) -> UR7e
  cameras: RealSense (perception + LLM view), HikVision (LLM view)
```

## 6. Work packages and verification

Pass limits are proposals and can be tightened after the first runs.

### Track A: robot side

| ID | Work | Verification | Pass criterion | Robot motion | Blocked by |
|---|---|---|---|---|---|
| A0 | PR for the pending files: RealSense check, photos, board PDF, this plan | ruff; figures compared with the run logs | Clean ruff, text matches logs | None | - |
| A1 | Package scaffold, `inspect-robots-capx` and `pyrealsense2` installed | `inspect-robots doctor`; `capx` `bind()` on `ur7e_capx` | All health checks pass; `bind()` raises nothing | None (state read) | - |
| A2 | RealSense module: depth aligned to color, metres, intrinsics | Depth to a flat surface against a tape measure; color/depth overlay; intrinsics against the SDK; frame rate | Distance within 2%; edges agree within a few pixels; about 30 fps | None | - |
| A3 | IK server | FK -> IK -> FK over thousands of random in-range poses; nearest-solution choice; out-of-workspace target; call through the plugin's client | Position error under 0.1 mm, orientation under 0.01 deg; out-of-range refused | None | - |
| A4 | Embodiment: RealSense camera, `Observation.extra`, 50 mm guard box | Out-of-box command refused before motion; +/-50 mm steps per axis; readback FK; displacement seen in depth | Reached within 2 mm; camera sees 50 +/- 5 mm | Yes, 50 mm box | A1-A3 |
| A5 | Eye-to-hand calibration script (ChArUco, `calibrateRobotWorldHandEye`) | Synthetic images rendered from a known camera pose, with and without noise | Pose recovered within 1 mm and 0.1 deg without noise | None | - |
| A6 | `prior_learnings` notes for the LLM | Each statement compared with the code | All statements match | None | A4 |

### Track B: GPU container

| ID | Work | Verification | Pass criterion | Blocked by |
|---|---|---|---|---|
| B1 | `uv`, Python 3.12, clone of this repository with only `external/cap-x` initialised, `HF_HOME` under `/workspace` | Versions printed; container restart | Tools and clone survive the restart | - |
| B2 | SAM3 server on 17042 | Weights download; `/segment` on a RealSense frame from the robot side, raw and through the plugin's `segment()`; mask overlay checked by eye; latency and VRAM recorded | Mask on the named object; answer within 2 s | SAM3 access accepted (environment work can start before) |
| B3 | Contact-GraspNet server on 17044 | `/plan` on a recorded depth frame, intrinsics and mask; grasps drawn on the point cloud | Scored grasp candidates on the object | A2 (test frame), B2 (mask) |
| B4 | `setup.sh` and `start_servers.sh` | Setup into an empty directory, then the B2 and B3 calls; container restart | Same results; servers return after the restart | B2, B3 |

First risk to resolve in B2: CaP-X states Python 3.10 and `sam3`
states Python 3.12 or newer. Separate environments per server are the
planned answer.

### Track C: integration

| ID | Work | Verification | Pass criterion | Robot motion | Blocked by |
|---|---|---|---|---|---|
| C1 | `capx` run inside the 50 mm box | Three to five instructions such as "raise the gripper 5 cm", several runs each; generated code, reached pose and the next-turn judgement | Right direction and distance within 5 mm; no guard violation; correct finish | Yes, 50 mm box | A4, B2 |
| C2 | Camera calibration on the bench | Reprojection error; touch test on 5-9 table points; leave-some-out stability | Mean touch error within 5 mm | Yes, 15-25 poses, operator present | Camera mount, board |
| C3 | Pick of one object | Ten trials with the object moved; success means lifted and held 2 s | Rate reported as measured, failures classified; no target set in advance | Yes, operator present | C1, C2, B3 |

Order: A0 -> (A1, A2, A3, A5 and B1, B2 in parallel) -> A4, B3 -> C1
-> B4, C2 -> C3. Tracks A and B do not wait for the hardware items in
section 7.

Common rules: verify, then commit; paste the real console output in
each PR; record failures as they are and do not merge them; announce
every run that moves the robot; C2 and C3 only with the operator
present; review photos for people and screens before committing.

## 7. Still needed from the operator

| # | Item | Needed for |
|---|---|---|
| 1 | Go-ahead to start A0-A3 and B1-B2 | Everything |
| 2 | SAM3 gating request accepted (tell me when the status changes) | B2 model load |
| 3 | RealSense raised to the downward mount; tell me before moving it | A4 measurement, C2 |
| 4 | Matte mat on the work area (the bare aluminium table leaves depth holes) | C2, C3 |
| 5 | Board printed at 100%, glued to a flat plate, fixed to the Hand-E | C2 |
| 6 | Test objects narrower than the 50 mm gripper stroke | C3 |
| 7 | Optional: SSH key login instead of the password; `.env` keys renamed to `GPU_HOST`, `GPU_SSH_PORT`, `GPU_USER`, `GPU_PASSWORD`, `HF_TOKEN` (`USER` shadows the shell variable) | Hygiene |

## 8. Safety and limits

- Every motion still passes the existing guards, the follower's step
  clip and watchdog, and the controller's protective stop.
- A4 and C1 motion is confined to the 50 mm box; picking happens only
  in C3, with the operator present.
- `capx` executes model-written Python in-process without a sandbox.
  Guards bound the robot, not the process: the code can read files and
  the API key. Runs use Claude only, inside this container. A static
  check of generated code is stage 2 work.
- The perception servers have no authentication; the four ports stay
  on the lab network.
- System packages installed with `apt` on the GPU container vanish on
  restart; any that are needed are listed in `setup.sh`.
- Contact-GraspNet assumes a Franka-style gripper; approach depth may
  need an offset for the Hand-E fingers.

## 9. Out of scope for this stage

CaP-X `full` profile (OWL-ViT, SAM2), CaP-Agent0 features (visual
differencing, skill library), a wrist camera, nested containers or a
Dockerfile for the GPU side, and freezing successful code into a
reusable policy file.
