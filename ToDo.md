# ToDo

## chore/claude-harness — Apply CommonClaude harness and hooks

### Background
User request (2026-12-01): apply the harness (CLAUDE.md rules) and hooks
from https://github.com/coport-uni/CommonClaude (`main`, Python) to this
repository. Layout mirrors LinearMotorController: project `CLAUDE.md`
plus vendored `CommonCLAUDE.md`.

### Tasks
- [x] Vendor CommonClaude `CLAUDE.md` as `CommonCLAUDE.md`
- [x] Write project `CLAUDE.md` that imports `CommonCLAUDE.md`
- [x] Copy `.claude/settings.json` and the five hook scripts
- [x] Add `ruff.toml` (80 columns, 4-space indent)
- [x] Add `.gitignore` from CommonCLAUDE.md §13.1
- [x] Create `claude_test/README.md` index
- [x] Verify each hook with sample tool-call payloads
- [x] Create public GitHub repository and add `origin` remote
- [x] GitHub issue — https://github.com/coport-uni/LerobotUR7eAgent/issues/1
- [ ] Commit on `chore/claude-harness`, push, and open a PR — pending
      user approval

## chore/claude-harness — Add CommonClaude as a git submodule

### Background
User request (2026-12-01): add CommonClaude under `external/` as a git
submodule so upstream rule and hook updates can be pulled.

### Tasks
- [x] `git submodule add` CommonClaude at `external/CommonClaude`
      (pinned to `main` @ 4390147)
- [x] GitHub issue update — progress noted on #1
- [ ] Commit, push, and open a PR — pending user approval

## Task 3 — UR7e LeRobot + LLM agent integration (DRAFT, awaiting approval)

### Background
User request (2026-12-01): read `docs/UR7e_LeRobot_agent_개발사양서.md`
and `docs/UR7e_LeRobot_agent_대화정리.md` and start development.
Fixed by the user (handoff §2): LeRobot 0.7.0, Python only, every
command goes through `ur7e_follower.send_action`, no mock or fake
tests — real-robot verification only, back up before editing, never
delete files (move unused ones aside).

### Environment check (2026-12-01)
- Python 3.12.3 and uv present; lerobot and ur_rtde not installed
- Controller Dashboard port 192.168.1.238:29999 reachable from here
- No `/dev/video*` in this container — camera-based motion checks
  need the RTSP to v4l2loopback setup first (spec §2.5)
- Local `/workspace/URrobotController` at `e21a114` (matches handoff)

### Phase 0 — Repository scaffolding
- [x] Commit `docs/` specs (after review; repo is public) — PR #4
- [x] Python 3.12 environment pinned (PR #4): lerobot==0.7.0, ur_rtde,
      inspect-robots==1.0.0, inspect-robots-agent==0.30.0
- [ ] Package layout for `lerobot_robot_ur7e`,
      `lerobot_teleoperator_ur7e_keyboard`, `inspect_robots_ur7e`

### Phase 1a — URRobotController servo path (in that repo, own PR)
- [x] Confirm ur_rtde `servoJ`, `servoStop`, `setWatchdog`,
      `getInverseKinematics` signatures from docs, not memory
- [x] `servo_j`, `servo_stop`, command watchdog,
      `unlock_protective_stop`, public IK/FK, gripper worker
- [x] Hardware run: hold 60 s (A02), joint 1 ±10 deg and back (A03),
      gripper worker, protective stop unlock — URRobotController#4
      (merged as `ef504cf`), submodule bumped

### Phase 1b — `ur7e_follower` Robot class and keyboard teleop
- [x] Robot class per spec §2.2 (7-dim joint/gripper, limits,
      start-error check, step clip, last-good observation) —
      `packages/lerobot_robot_ur7e`
- [x] `ur7e_keyboard` teleoperator (evdev backend) — terminal backend
      instead, see A10 decision; `packages/lerobot_teleoperator_ur7e_keyboard`
- [x] Camera pipeline ported from FR5 (`scripts/camera/`), LeRobot
      read verified with the V4L2 backend
- [x] External cameras `top_left`, `top_right`, `top_mid` in
      `ur7e_follower` (spec §2.5; user added `top_mid` = .220)
- [x] A01–A09 on the real UR7e (`claude_test/verify_follower.py`);
      A04 wrist travel changed by user decision (spec A04 note)
- [x] A10 keyboard teleop. User decision (2026-12-01): it must work
      over SSH, so `ur7e_keyboard` reads keys from the terminal (tty)
      instead of evdev; verify by emulating key presses through a
      pseudo-terminal into the real `lerobot-teleoperate`, moving J1
      +10 / -10 deg and back. Initial pose comes from a read-only RTDE
      client because lerobot-teleoperate sends no feedback (0.7.0)
- [x] A11 record one episode and replay (`ur7e-keys | lerobot-record`,
      spec §2.6 note)

### Phase 2 — `inspect_robots_ur7e` embodiment adapter
- [ ] Adapter per spec §3.3, workspace-box guard (§3.5)
- [ ] B01–B10 with real LLM calls

### Phase 3 — Integration
- [ ] C01–C04

### Decisions (2026-12-01)
- Plan approved as drafted
- Hardware verification may run without per-run confirmation (user:
  the cell is safe)
- New packages live in this repo under `packages/` (uv workspace)
- URRobotController referenced as a submodule under `external/`
- Cameras: reuse the FR5ControllerVLA HikVision setup (.218/.219/.220,
  RTSP channel 02); credentials moved to the gitignored `.env`.
  RTSP frame grab from all three verified, 640 x 480

## Task 4 — Keep development photos under docs/ (2026-12-01)

User request: save the photos taken during development to `docs/` on
GitHub, including the ones taken from now on.

- [x] Collect existing photos into `docs/verification/<date>_<item>/`:
      camera pipeline (RTSP and LeRobot reads), V6 servo A02/A03 frames
- [x] Before/after/return strips per camera for A03
- [x] `docs/verification/README.md` index with what each photo shows
- [x] Project rule in `CLAUDE.md`: verification photos go to
      `docs/verification/` from now on
- [x] Review every photo before publishing (public repository)
- [x] `claude_test/check_lerobot_cameras.py` saves into
      `docs/verification/<date>_camera_check/`; re-run verified

## Task 5 — Root README for Phase 1 (2026-12-01)

User request: reflect the Phase 1 (A01-A11) work in the main README;
examples first, with flowcharts and other visuals.

- [x] Root `README.md`: quick-start examples at the top (teleoperate,
      record, replay, Python API), then demo photos, architecture and
      data-flow diagrams (Mermaid), `send_action` safety pipeline,
      verification status A01-A11, roadmap, setup, repository layout
- [x] Check every command and number against the code and the
      verification logs; run the Python example on the robot
- [x] Link the package READMEs and `docs/verification/README.md`
- [x] Then continue with Phase 2
- [x] Then continue with Phase 2 (tracked as Task 6)

## Task 6 — Phase 2: `inspect_robots_ur7e` embodiment adapter (2026-12-01)

User request: continue development after Phase 1 (spec §3). Draft;
decisions below need the user's answer before code that moves the
robot is written.

- [x] Read the inspect-robots 1.0.0 / inspect-robots-agent 0.30.0
      embodiment, guard, registry and agent interpolation source
- [x] Decide with the user: home pose, declared joint working range
      (sets agent speed), workspace box and table height (layer 3),
      UR controller safety plane (layer 5), LLM model, API key
      rotated + spending limit set (spec §3.5 key rules)
- [x] `packages/inspect_robots_ur7e`: embodiment `ur7e` wrapping
      `ur7e_follower` (spec §3.3), `inspect_robots.embodiments` entry
      point, `DEVICE_SLOTS` for the cameras, operator-ready check in
      `reset`, `contribute_guards` workspace-box guard via FK (§3.5)
- [x] `assert_embodiment_conformant` for the declaration only
- [ ] B01-B10 on the real UR7e with real LLM calls, evidence in
      `docs/verification/<date>_Bxx/`
- [x] B01-B05 PASS on the final code (first PR); B03 led to the
      0.09 agent speed (user decision), B05 to rounded bounds
- [ ] B06-B10 (wait, stop, delivered frames/state, pick-and-place,
      notes audit)
- [ ] Package README, root README update, spec notes, PR

### Task 6 decisions (2026-12-01, user)
- Home = the current pose J [27.30, -92.27, -72.03, -81.83, 91.21,
  2.84] deg; declared joint range home +/-45 deg (agent 9 deg/s at
  `max_speed_frac` 0.1), gripper 0..100
- Workspace box (base frame, TCP): x 0.30..0.85, y -0.15..0.45,
  z 0.10..0.70 m; robot base assumed on the table surface (z = 0)
- Model `anthropic/claude-sonnet-5-5`; key rotated and spending limit
  set (user); no controller safety plane (layers 1-4 + operator)
- Findings: agent waypoints are linear (`np.linspace`); the Anthropic
  native wire needs `-P wire=messages`; guards see single waypoints,
  so "reject before execution" (B05) uses the agent's programmatic
  `pre_check` hook through a `ur7e_agent` policy entry point, with a
  per-waypoint guard as backstop. Analytic UR FK (DH + 0.18 m TCP)
  matches the controller FK within 1.57 mm over 20 poses


## Task 7 — LeRobot 0.7.0 as a reference submodule (2026-12-01)

User request: add the LeRobot 0.7 repository under `external/` as a
git submodule.

- [x] `external/lerobot` submodule pinned to tag `v0.7.0`
      (410c095), shallow, for reading the source; the venv keeps the
      unmodified PyPI `lerobot==0.7.0` (plugin approach unchanged)
- [x] Verify the pinned source matches the installed PyPI package
- [x] Note it in CLAUDE.md and the README layout table

## Task 8 — inspect-robots repositories as reference submodules (2026-12-01)

User request: organize other repositories under `external/` as
submodules; user chose the inspect-robots family.

- [x] `external/inspect-robots` (robocurve, monorepo incl.
      `plugins/inspect-robots-agent`) pinned to tag `v1.0.0`, shallow
- [x] `external/inspect-robots-so101` (adapter model for spec 3.3)
      pinned to tag `v0.4.0`, shallow
- [x] Verify the pinned sources against the installed PyPI packages
      (inspect-robots 1.0.0, inspect-robots-agent 0.30.0)
- [x] CLAUDE.md, README layout rows

### Task 6b — B06-B10 (2026-12-01, branch feature/agent-b06-b10, issue #13)
- [x] B06: move, 35 s `sleep`, move back; still window >= 30 s, frames
      still, resume peak speed <= 9 deg/s (a forced 30 s gap between
      LLM calls is not possible; natural gaps are a few seconds)
- [x] B07a: agent `give_up`; robot at rest after exit, log saved
- [x] B07b: operator `/stop` mid-move; at rest within 1 s, log saved
- [x] B08: `images=always --store-frames`; delivered frames and state
      vs independent capture and RTDE at the same still pose
- [x] B09: pick-and-place x10 (waits for the user's object setup)
- [x] B10: note audit over all B transcripts (B01-B05: 8 motion
      calls, all with notes; rerun after B06-B09)
- [x] B10 rerun over B01-B08: 15 motion calls, all with notes (PR #19)
- [x] B10 final rerun after B09: FAIL, 3 `take_pic` calls without a note in B09 attempt 1 trial 1 (all 328 moves noted)

### Task 6c — B09 pick-and-place (2026-12-01, branch feature/agent-b09, issue #13)
User decisions: object = the yellow lamp on the table; move it 30 mm
to the robot's right (base -y), 10 trials alternating right / left;
release the TCP floor (`tcp_z_low=0.0`, tip may reach the table
surface; x/y box and 0.10 m arm clearance kept); record the API inputs
and an mp4 of the robot; failure is acceptable.
- [x] Configurable TCP floor: `-E tcp_z_low` / `-P tcp_z_low`,
      separate `arm_z_low`; default 0.10 unchanged (B05 re-verified)
- [ ] B09 x10 with per-trial mp4 (3 cameras), `api_inputs.md`,
      transcript, before/after frames, lamp displacement (top_right)
- [x] Review videos and frames (people, screens) before committing
- [x] B09 attempt 1 (aborted after 2 trials, kept in
      `2026-12-01_B09_agent_pick_place_attempt1/`): the agent's image
      trimming (`image_horizon=2`) rewrote history and the Messages API
      rejected the replayed thinking blocks (HTTP 400); a full gripper
      opening also broke the 10 s per-call cap. Fixes: `-P
      image_horizon=none` for B09, declared gripper `max_step` 5 per
      tick (joints unchanged); B02 re-run with the new declaration

### Task 6d — Protective-stop recovery (2026-12-01, branch feature/agent-b09)
Request: "lerobot 상에서도 stop이 발생하면 상태를 읽고 enable 할 수 있으면
좋을 것 같아". Trigger: B09 80-call trial 1 hit a protective stop at
about 594 s (TCP (0.507, 0.388, 0.136) m, 6.4 cm from the lamp axis,
descending); the agent never learned of it, guessed "motors hot" and
gave up after ~4 min; the operator released it on the pendant.
- [x] Follower: on a stop read the Dashboard safety status; with
      `auto_recover` unlock only a PROTECTIVE_STOP (never an e-stop),
      retry at most once per second, cap unlocks with `max_recoveries`
      (default 3), expose a stop report (active, status, stops,
      recoveries)
- [x] Embodiment: `-E auto_recover=true -E max_recoveries=N`, report
      the stop to the agent through `extra["motion_report"]` lines
- [x] Verify on the robot: trigger a protective stop while streaming,
      check the unlock, resumed motion and the agent-facing line;
      check an e-stop-like refusal path is not unlocked
- [x] Docs: package READMEs, spec note, claude_test README
- [x] Found during verification: hold the interrupted move and slew at
      agent speed after a release (the agent's unnamed joints keep the
      pre-stop setpoint); `MotionError` racing the stop flag; Dashboard
      status lag; pendant release needs `release_motion()`
- [x] B09 rerun with `-E auto_recover=true` (80 calls x3)
- [x] verify_agent.py b09: pass `-E auto_recover=true`, strip ANSI
      codes before reading the outcome (trial 1 recorded None), record
      `controller_stops` / `auto_unlocks` per trial
- [x] Compare 40-call vs 80-call series (proximity, stages) with
      `analyze_b09.py`; docs, PR (Refs #13, #21)
- [x] User decision during the B09 rerun: no limit on automatic
      unlocks, count only (`max_recoveries` default 0 = no limit, a
      positive value still caps); re-verified 6/6 on the robot
- [x] B09 attempt 4 trial 1 (80 calls, auto_recover, cap 3 then):
      4 stops, 3 unlocks, the 4th left for the operator; series stopped.
      Cleared with `locate_lamp.py unstick` (unlock, lift 10 cm, home)
- [x] Re-measure the lamp position (stops and agent camera estimates
      suggest it is nearer the base than (0.57, 0.40)), then B09 trials
      2-3 at 80 calls, auto_recover without a limit
- [x] verify_agent.py b09: `B09_FIRST` env to continue a stopped
      series (direction follows the trial number); trials 2-3 started
- [x] Lamp position corrected to (0.52, 0.37) m in `analyze_b09.py`
      from the attempt-4 trial 2 grasp (the locate_lamp.py hover estimate
      (0.57, 0.40) was 6 cm off from camera parallax)
- [x] API cost per trial (user request): tokens x `claude-sonnet-5-5`
      list prices in `analyze_b09.py`; all seven recorded trials $6.51
- [x] Comparison written: `docs/verification/2026-12-01_B09_comparison/`
- [ ] B09 x10 (spec) not reached: 7 trials recorded over 4 series; decide
      with the user whether to continue
- [x] Evidence review: no secrets; the operator is visible in two B09
      clips and one frame, kept by user decision ("operator 보여도
      괜찮을 것 같아"), noted in `docs/verification/README.md`

### Task 6e — B09 trials 8-10 on Haiku (2026-12-01, branch feature/agent-b09, issue #13)
User decision: run the remaining 3 B09 trials with `claude-haiku-5-5`,
80 calls, same setup (auto_recover without a limit).
- [x] `AGENT_MODEL` env in `verify_agent.py` (default Sonnet 5.5)
- [x] B09 trials 8 (+y), 9 (-y), 10 (+y) on Haiku 5.5
- [x] Per-model pricing in `analyze_b09.py` (model read from the Inspect
      log); Haiku 5.5 cost as an estimate with a low-high range, since
      the log keeps only trial totals (prompt growth assumed linear)
- [x] Add the Haiku trials to the comparison; PR #22

### Task 6f — B09 Haiku summary and B10 final rerun (2026-12-01, branch feature/agent-b09, issue #13)
User request: record B09 trial 10 (lamp knocked over) as a failure,
summarize the three Haiku trials in a table, leave the lamp lying.
- [x] `README.md` in the Haiku series folder: 3-trial table, all FAIL
- [x] B10 audit also reads the B09 `trialNN/` transcripts; final rerun
      recorded as FAIL (3 `take_pic` without a note)

## Task 10 — Spec §4 integration checks C01-C04 (2026-12-01, branch feature/integration-c)

User request: run the C stage in the current state (lamp left lying,
no object needed). Both paths share one `ur7e_follower`; only one may
hold RTDE control (spec 2.2 rule 1).
- [x] Follower: refuse `connect()` while another process holds the
      robot (per-host `flock` lock, released on disconnect or exit)
- [x] Embodiment: pass `joint_limits_lower` / `joint_limits_upper` to
      the follower, so both paths can share one limit (C03)
- [x] `claude_test/verify_integration.py` c01-c04, evidence in
      `docs/verification/2026-12-01_C0N_*/`
- [x] C01: `lerobot-replay` of the A11 episode, then at once the B02
      instruction through the agent; frames, mp4, no reconnect error
- [x] C02: start the other path while one runs (both orders); refused
      at start, the running one unaffected
- [x] C03: J1 target home+25 deg with a follower limit of home+15 from
      `lerobot-teleoperate` and from the agent; same stop position
- [x] C04: observation at the same pose from both paths; keys, units,
      values and camera frames compared
- [x] READMEs, verification index
- [x] PR #26 (stacked on PR #22)
### Task 6g — table of all ten B09 trials (2026-12-01, branch feature/agent-b09, issue #13)
User request: record the ten B09 trials (7 Sonnet + 3 Haiku) in one table.
- [x] "All ten B09 trials" table in the B09 comparison README: result,
      how it ended, calls, time, proximity, stage, stops, cost

### Task 6h — B09 as three series of three, B10 confirmed (2026-12-01, branch feature/agent-b09, issue #13)
User decisions: `take_pic` without a note counts, so B10 is FAIL; the
interrupted trial 3 counts as a failure (1 pass, 9 fail of ten); drop
the first Sonnet 80-call trial (no stop recovery) and report three
series of three: Sonnet 40, Sonnet 80, Haiku 80.
- [x] Three-by-three table and per-series summary in the B09
      comparison README; README and verification index updated
- [x] Merge PRs #22, #26, #24 into main (user request)
- [ ] B10 final rerun after B09

## Task 9 — Mermaid diagram labels clipped (2026-12-01, branch docs/mermaid-labels, issue #23)

User request: the README diagram text is cut off; check the rendering
visually, fix it, and check the other visual material too.

- [x] Render every Mermaid block (README, `inspect_robots_ur7e` README)
      in headless Chromium and reproduce the clipping
      (`claude_test/render_mermaid.py`)
- [x] Switch the flowcharts to SVG-text labels with more padding and
      shorter lines; `->` in labels to `→`
- [x] Re-render: 0 clipped labels with mermaid's font and a wider font;
      view every PNG
- [x] Check the other images in the docs (A10, A11 photo strips: fine)
- [x] Evidence in `docs/verification/2026-12-01_mermaid_labels/`
- [x] PR #24, merged with main (all diagrams re-rendered: 0 clipped)

## Task 11 — Results section in the root README (2026-12-01, branch docs/readme-results)

User request: add a Results section to the root README and summarize
the outcomes there.
- [x] `## Results` before the verification table: per-phase outcome,
      B09 three series of three, cost, main findings with links
- [x] Roadmap diagram: mark B09, B10 and C01-C04 with their real state
- [x] Every number checked against the verification docs; diagrams
      re-rendered (`claude_test/render_mermaid.py`, 0 clipped)
- [x] PR #28, merged to main

## Task 12 — B09 pass video, README GIF, larger photo text (2026-12-01, branch docs/b09-video)

User request: a ~1 min sped-up video of the successful B09 trial for a
presentation, text 18 pt or larger, one line per scene saying what
happens; the same success as a GIF at the top of the README instead of
the photo; text in the README photos 18 pt or larger.
- [x] `claude_test/make_b09_video.py`: scene list from the RTDE log and
      the agent's moves, 1920x1080 mp4 about 60 s, captions >= 36 px
      (18 pt on a full-screen 1080p slide), and a README GIF
- [x] README: the GIF at the top; the A10 keyboard strip moves to the
      keyboard section
- [x] README photo strips (A10, A11, B09) rebuilt so their text is at
      least 24 px (18 pt) at GitHub's ~830 px column width
- [x] Check frames, durations, file sizes
- [x] PR #30, merged to main

## Task 13 — B09 video: footage only, short captions (2026-12-01, branch docs/b09-video-v2)

User request: no title or end card, only the robot footage; one short,
clear caption line per scene.
- [x] Remove the title and end cards and the step / model text; keep
      the caption and the speed
- [x] Shorter captions, larger text (72 px in the video); same captions
      in the README GIF
- [x] Rebuild, check frames (60 s mp4, 14.9 s GIF)
- [x] PR, merge to main

## Task 14 — Research: Kinex applied to LeRobot (2026-12-09, no branch yet)

User request: find public cases, open-source projects or code that apply
stacx-lab/kinex to LeRobot, as a first step toward a LeRobot module
experiment like `inspect_robots_ur7e`. Issue #33.
- [x] Read the Kinex README, device contract (`docs/devices.md`) and the
      joint and model templates
- [x] Search the web, GitHub repositories and code, and the stacx-lab
      repositories (kinex-sim, kinex-eval, kinex-plugins, kinex-page)
- [x] Result: no public Kinex + LeRobot integration exists. The only
      LeRobot reference is FastWAM's own normalizer import
- [ ] User to choose a direction: A (UR7e joint device), B (LeRobot
      policy as a model device) or C (kinex-plugins inside Claude Code)

## Task 15 — Research: Robota-RSI applied to LeRobot (2026-12-10, no branch yet)

User request: find public cases, open-source projects or code that apply
Robota-RSI (robota-ai.github.io/robota-rsi, arXiv 2612.13193) to
LeRobot, as a first step toward a LeRobot module experiment. Issue #34.
- [x] Read the project page, `robota-ai/robota` README and the paper
- [x] Search GitHub repositories and code and the web for LeRobot
      integrations and related robot-use-agent harnesses
- [x] Result: no public Robota-RSI + LeRobot integration exists; the
      Robota code itself is not released yet ("coming in two weeks")
- [ ] Re-check `robota-ai/robota` after the code release (~2026-12-22)
- [ ] User to choose a direction: UR7e platform adapter
      ({capture, state, move, grip, plan}), camera extrinsic
      calibration first, or wait for the code
- [x] Follow-up: review Open-RUA/uni-robot-agent (v0.2.0) for UR7e;
      result commented on #34 (Driver/Body template fits; RGB-only
      HikVision cameras need a new camera driver and calibration)

## Task 16 — Research: Code as Policies applied to LeRobot (2026-12-10, no branch yet)

User request: find public cases, open-source projects or code that apply
Code as Policies (google-research/code_as_policies) to LeRobot, as a
first step toward a code-as-policy module experiment like
`inspect_robots_ur7e`. Issue #35.
- [x] Search the web and GitHub for LeRobot / SO-101 / UR code-as-policy
      projects (rokbenko/caap, IssyPro101/so101-pick-place,
      kabilankb/so101-gap, capgym/cap-x, 2026 follow-up papers)
- [x] Review the local `external/inspect-robots/plugins/inspect-robots-capx`
      (0.4.0) against the `ur7e` embodiment: `bind()` profile fits;
      Pyroki IK is returned unconverted (embodiment takes degrees, TCP
      offset 0.18 m); no depth on the HikVision cameras
- [x] Explain stage 1 (capx + UR7e IK server in degrees + `top_mid`
      calibration + remote SAM3) and the SAM3 GPU sizing (>= 12 GB,
      Ampere or newer; gated HF checkpoint)
- [x] Explain the CaP-X repository (components, API, servers, Franka)
- [ ] User to decide: SAM3 GPU host, IK approach (analytic UR IK vs
      PyRoKi + conversion), first task (red cube pick)
- [x] Follow-up: survey Docker deployment of the perception servers on a
      LAN GPU PC (no official CaP-X Dockerfile; third-party SAM3 images
      use other HTTP APIs; spot-compose runs one GPU container per model)
- [x] Follow-up: RealSense mounting for `capx` (fixed eye-to-hand D435 on
      a table stand recommended for stage 1; wrist D405 as a later option)
- [x] Follow-up: hardware / software checklist for `capx` on the current
      setup (LeRobot 0.7.0 RealSense camera has no depth-to-color
      alignment or intrinsics API; pyrealsense2 not installed)
- [x] Follow-up: camera count — one RealSense is enough; `capx` runs
      `segment`/`plan_grasp` on one bound camera but sends every declared
      camera image to the LLM each turn (`_observation_content`)
- [x] Follow-up: calibration target — ChArUco 7x5, 40 mm squares, 30 mm
      markers, DICT_4X4_50 (280 x 200 mm, A4) on a rigid matte plate;
      calibrate at 1280x720; 15-25 varied poses; TCP touch check
- [x] Follow-up: D435 vs D455 — D455 recommended for the fixed 0.7-1.0 m
      mount (95 mm baseline, about half the depth error, global-shutter
      RGB matched to the depth FOV); D435 only if mounted closer than 0.6 m
- [x] RealSense bring-up check (`claude_test/check_realsense.py`): D435i
      on USB 3.2, 30 fps, 83-84% valid aligned depth; mounted too low
      (grazing view), aluminium table leaves depth holes; firmware
      5.15.1.55 (5.17.0.10 recommended)
- [x] ChArUco A4 PDF (`claude_test/make_charuco_pdf.py` ->
      `docs/calibration/charuco_7x5_38mm_a4.pdf`): 7x5, 38/28 mm,
      DICT_4X4_50, 24/24 corners, pitch 38.000 mm
- [ ] Raise the RealSense to a 45-60 deg downward mount and re-run the check
- [ ] Commit the check script, photos and PDF on a branch with a PR

## Task 17 — Plan: UR7e code-as-policy (capx) in a separate project (2026-12-10, DRAFT, awaiting user confirmation)

User request: work in parallel with the hardware preparation; clone
`inspect_robots_ur7e` into a separate project and build the capx path
there, using the RealSense that is connected now. Planning recorded on
issue #35; a new issue is opened in the new repository once confirmed.
- [ ] P0: PR in this repo for the pending #35 files (RealSense check,
      photos, ChArUco PDF)
- [ ] P1: new repo scaffold (proposed `coport-uni/LerobotUR7eCapX`,
      `/workspace/LerobotUR7eCapX`): CLAUDE.md, hooks, ruff, venv 3.12;
      copy `inspect_robots_ur7e` as `inspect_robots_ur7e_capx`
      (embodiment `ur7e_capx`); depend on `lerobot_robot_ur7e` and
      URRobotController without copying them
- [ ] P2: RealSense module (depth aligned to color, metres, intrinsics);
      verified on the connected D435i
- [ ] P3: UR7e `/ik` server (CaP-X protocol, degrees, 0.18 m TCP
      offset, nearest in-workspace solution); FK round-trip tests
- [ ] P4: embodiment: RealSense camera + `Observation.extra` (depth,
      intrinsics, extrinsics), motion-disabled dry-run switch
- [ ] P5: eye-to-hand calibration script (ChArUco 7x5 38 mm,
      `calibrateRobotWorldHandEye`); synthetic-data test first
- [ ] P6: protocol-compatible stand-in perception servers (`/segment`,
      `/plan`) for runs without the GPU PC
- [ ] P7: capx dry-run end to end (real camera, Claude, no motion)
- [ ] P8 (needs user hardware): camera mount + calibration, GPU servers,
      operator-attended real pick, photos in `docs/verification/`
- [x] Follow-up (Task 16): GPU PC runtime — Docker recommended (only the
      NVIDIA driver and Container Toolkit native); one container per
      model resolves the Python 3.10 vs 3.12 conflict
- [x] Task 17 decision (user, 2026-12-10): no new repository; the capx
      package goes under `packages/` in this repo (replaces the P1
      proposal of `coport-uni/LerobotUR7eCapX`)
- [x] Task 17 follow-up: GPU PC container access plan — SSH only
      (host port e.g. 2222 -> 22), SAM3 8114 and Contact-GraspNet 8115
      reached through SSH port forwarding; key-based login
- [x] Task 17 decision (user, 2026-12-10): P4 and P7 may move the robot,
      TCP within 50 mm in x, y and z of the start pose, with camera
      feedback as the check (replaces the read-only / motion-disabled
      limit for those phases; enforced by an extra guard box)
- [x] Task 17 issue: #36 (work starts after the user confirms P0-P3)
- [x] Task 17 confirmed (user, 2026-12-10): the 50 mm allowance is a
      +/-50 mm box per axis around the start-pose TCP; GPU server is an
      RTX 3090 (24 GB, Ampere: fits SAM3 + Contact-GraspNet)
- [x] Task 17 follow-up: CaP-X `full` profile — not needed now; the
      `capx` plugin 0.4.0 calls only `/segment`, `/plan` and `/ik`, so
      OWL-ViT and SAM2 would sit unused; start with `default`
- [x] Task 17: GPU container connection check (2026-12-10): SSH on the
      `.env` port works (password login; RTX 3090 24 GB, driver 591.59,
      CUDA 13.1, Ubuntu 22.04, Python 3.10.12, no uv/docker inside);
      ports 17042/17044/17046/17048 time out from this container and
      nothing listens on them inside yet
- [ ] Task 17: re-test 17042-17048 once a listener and the host
      firewall / port publishing are in place (or use SSH forwarding)
- [x] Task 17: re-test with temporary listeners (user-approved,
      `python3 -m http.server`, 40 s, self-terminating): 17042, 17044,
      17046 and 17048 all reachable from this container (HTTP 200)
- [x] Task 17: plan rewritten for the new resources as
      `docs/capx_development_plan.md` (revision 2: tracks A robot side,
      B GPU container, C integration; supersedes the P0-P8 list above)
- [x] Task 17 inputs (user, 2026-12-10): Hugging Face account
      `coport-uni`, SAM3 gating request pending; on the GPU container
      only `/workspace` persists, so environments, the CaP-X checkout
      and `HF_HOME` go under `/workspace`
- [x] Task 17 proposal (awaiting confirmation): keep the GPU-side work
      in this repository under `perception/`, CaP-X pinned as the
      `external/cap-x` submodule; edit and commit only here, copy the
      working tree over SSH for pre-commit verification, `git pull` on
      the GPU container after merge
- [x] Task 17 decision (user, 2026-12-10): no containers inside the GPU
      container; B runs natively with uv environments, and B4 becomes a
      setup script plus a start script instead of a Dockerfile
- [x] Task 17: plan revision 3 in `docs/capx_development_plan.md`
      (`perception/` folder, `external/cap-x` submodule, native GPU
      runtime, per-step verification and pass criteria, code flow)
- [x] Task 17: development specification written as
      `docs/UR7e_CaPX_개발사양서.md` (Korean, same form as the existing
      spec): tracks A/B/C, per-item verification, and recording rules
      R1-R7 (before/after frames, motion video, RTDE log, depth, masks,
      LLM transcript) for every item that uses a camera or moves the arm
- [x] A0: PR #37 merged (spec, plan, RealSense check, board PDF)
- [x] SAM3 gating accepted (2026-12-10): `facebook/sam3` `sam3.pt`
      downloads with the token (HTTP 206)
- [x] B1: uv 0.13.13 (release binary, SHA-256 checked), Python 3.12,
      repo clone, `/workspace/capx_env.sh`, HF token in `$HF_HOME/token`
- [ ] B1: restart survival check (needs an operator container restart)
- [x] B2: `perception/sam3` env (torch 2.11.0+cu128), CaP-X server on
      17042; `/segment` from the robot side: vial 0.57, UR arm 0.59;
      load 3.36 GiB, peak 4.62 GiB, 0.53 s warm inference
- [x] B1/B2: PR #38 merged (SAM3 server env on 17042, CaP-X submodule)
- [x] A1: `packages/inspect_robots_ur7e_capx` (embodiment `ur7e_capx`
      subclasses `ur7e` instead of copying it; policy `ur7e_capx` with
      UR7e defaults); doctor conformant, health all ok, capx bind ok
- [x] A3: analytic IK + CaP-X `/ik` server (degrees, Hand-E TCP, joint
      bounds, workspace, optional 50 mm box); 12 tests pass, 2000 poses
      worst 0.000000 mm / 0.000002 deg, plugin client round trip
- [x] A5: eye-to-hand solver; synthetic test at 1280x720: 0.597 mm /
      0.026 deg noise-free, 1.425 mm with noise
- [x] A2 (partial): RealSense module 30 fps, intrinsics = SDK, alignment
      checked on the overlay
- [ ] A2: depth against a tape measure (needs the operator)
- [ ] A4: blocked — robot not at home (J1 0, J6 -180 on 2026-12-10) and
      the gripper is outside the RealSense view; embodiment `_observe`
      path not yet run on hardware, so track A stays uncommitted
- [x] Current RealSense view on request (2026-12-10 02:56, 1280x720,
      no motion): `docs/verification/2026-12-10_capx_realsense_view/`;
      camera still at table height, gripper out of frame, 83.7% valid
      depth
- [x] A2 tape targets marked (`tape_targets.png`): P1 robot-base label,
      camera straight-line 0.955 m (Z 0.906 m, 15-frame median); P2 a
      flat box at the image centre (preferred, on the depth axis)
- [x] A4 option (b) chosen by the user (2026-12-10): start pose = the
      current pose (J1 0, J6 -180, TCP 0.492/-0.133/0.150 m), 5 moves of
      49 mm (x+, x-, y+, z+, z-); y- leaves the workspace and is the
      refused-before-motion check. Script `claude_test/verify_capx_motion.py`
      (guard chain, 20 Hz recording, ICP / median / fingertip estimators)
- [ ] A4 run blocked: HikVision streams were down after a restart;
      re-started with teardown/setup, top_right and top_mid read 24 fps,
      but the top_left writer (/dev/video18) fails "Could not write
      header: Invalid argument" twice; no process in this container
      holds the device (host-side reload or release needed). Robot did
      not move.
- [x] A4 attempt 1 (2026-12-10, operator present, without top_left by
      user choice): joint-space interpolation bowed the TCP to +51.6 mm
      on z+; the box guard aborted before sending (safe stop)
- [x] A4 attempt 2: straight TCP-line waypoints; refusals before motion
      (IK y-, box guard z+ 60 mm), reached 0.01-0.03 mm, back 0.06 mm
- [x] A4 camera check fixed and re-run on the saved depth (no motion):
      lower 0.10 m of the Hand-E only; 48.7-52.2 mm against FK 49.0,
      direction residual <= 3.5 mm -> A4 passes spec (50 +/- 5 mm)
- [ ] C1 note: capx `move_to_joints` interpolates in joint space and can
      bow out of the 50 mm box like attempt 1; the box guard stops it,
      but C1 needs short steps or Cartesian waypoints
- [ ] A2 board-based (user choice 2026-12-10): ChArUco board in the
      RealSense view, PnP distance from the 38 mm squares vs depth
      (needs the printed board)
- [x] A2 board-based (2026-12-10): board 0.31 m from the camera,
      20 corners, PnP 0.3167 m vs depth 0.311 m, median -1.67 %
      (spec 2 %) -> A2 complete
- [x] Track A: commit, push, PR on `feat/capx-package` (closes the A
      items of #36)
- [x] A4 attempt 3 on request (2026-12-10, operator present): fixed
      estimator live, all five moves 48.8-51.0 mm vs FK 49.0, residual
      <= 3.1 mm, refusals before motion, reached <= 0.03 mm
- [ ] Follow-up: the follower logs "target clipped by max_relative_target"
      1-2 times per A4 move although the guard limits commands to 0.405
      deg per tick; find which tick (probably command vs measured lag)
- [x] A6 (2026-12-10): `ur7e_capx` notes checked against the code;
      seven sentences fixed (cameras, controller line not shown by capx,
      sleep advice, computed home tip, IK refusal wording, motion bow),
      `tests/test_docs.py` 7 tests; audit in
      `docs/verification/2026-12-10_capx_A6_notes/`
- [x] Correction to the C1 note above: capx `move_to_joints` moves all
      joints together; the tip bows about 1 mm over 5 cm (0.15 mm over
      2 cm), so the attempt-1 overshoot does not carry over directly
- [x] Root README (section 6, results row) and CLAUDE.md path table
      list the CaP-X package, `perception/` and `external/cap-x`
- [x] B3 server (2026-12-10): `perception/graspnet` uv env (numpy < 2.4
      for `np.in1d`, no pyrender), `serve.py` replaces the training-only
      renderer module (no X11/EGL on the GPU), started on 17044;
      `check_load.py` plans on the bundled scene, peak 5.27 GiB
- [x] B3 pre-check from the robot side through the capx `GraspNetClient`:
      135 grasps on the bundled scene's object, all on it, 4.5 s
- [ ] B3 live: RealSense frame + SAM3 mask of a printed object
      (`docs/objects/` STEP/STL, cylinder 35 x 80 mm, cube 40 mm)
- [x] B4: `perception/setup.sh`; fresh clone set up in 222 s, servers up,
      B2 same scores on the saved frame, B3 137 grasps on the object
- [ ] B1/B4 restart: a real container restart (on 2026-12-10 only the
      server processes ended; PID 1 and /tmp were unchanged)
- [x] B1/B4 restart (2026-12-10): the operator restarted the container
      at 06:54:35 (containerd-shim/sshd start time; `ps` PID 1 belongs to
      the Docker Desktop VM because the container shares the host PID
      namespace, which first misled the check); tools, clone, envs and
      token kept, servers back in 93 s with the same results
- [x] Issue #41 opened for B3/B4 (PR #40)

## Task 18 — D435i placement guide (2026-12-15, no branch, no repo files)

User request: check the CaP-X repository's camera placement advice for
the D435i, show it visually, and take the D435i depth range into
account. Output is a private claude.ai page (not in the repo).
- [x] Progress check of the CaP-X spec: A0-A6, B1, B2, B4 done; B3 live
      frame and the PR #40 merge still open; C1 can start (A4 and B2 done)
- [x] CaP-X `docs/real-franka.md`: only "a metric depth camera" and one
      Franka + ZED extrinsics example; solved as about 30 deg down,
      0.29 m high, 0.58 m along the axis to x 0.505 m
- [x] D435i depth stream read on the connected camera (no motion):
      640x480 fx 386.4 px, baseline 50.0 mm, depth scale 1 mm
- [x] Depth range: datasheet ideal 0.3-3 m; Min-Z = f*B/126 ~ 0.15 m at
      640x480; RMS ~ z^2*0.08/(f*B) = 1.7 mm at 0.65 m; datasheet bound
      (2 % at 2 m) scaled by z^2 reaches the C1/C2 5 mm budget at
      0.71 m -> recommended range 0.5-0.71 m (spec 6 says 0.5-0.8 m);
      calculated, not measured per distance
- [x] Interactive side-view page (tilt/distance sliders, presets,
      footprint, depth error, CaP-X comparison, install steps)
- [x] Finding: at 45 deg / 0.65 m aimed at the table centre the Hand-E
      body is just above the colour view (VFOV 43.1 deg); aim between
      the object and the TCP instead
- [ ] Decide whether spec section 6 item 3 changes 0.5-0.8 m to
      0.5-0.71 m (needs the user's decision and a docs PR)
- [ ] After the camera is moved: one still frame check (no motion)
- [x] Issue #42 opened for Task 18
- [x] Task 18 correction: Min-Z at 640x480 is 0.175 m (datasheet), not
      0.15 m; accuracy is +/-2 % up to 2 m, so 0.71 m does not guarantee
      the 5 mm criterion (the z^2 scaling above was wrong)
- [x] Task 18 decision (user, 2026-12-15): distance range 0.5-0.71 m
- [x] Task 18: 3D-printed stand design spec for the 3030 profile table,
      with the user's M3x5, M4x12 and M6x12 screws; -y side, because the
      front position is off the table (branch docs/d435i-stand)
- [ ] Task 18: measure slots, screw heads and free space; print; install
- [ ] Task 18: depth check with the board at 0.5-0.71 m, then C2
- [x] Task 18: PR #43 opened for the spec change and the stand spec
- [x] Task 18: screw dimensions confirmed from the MISUMI tables the user
      supplied; printed holes enlarged to M3 3.8, M4 4.8, M6 7.0 mm (the
      M3 neck under the head is 3.6 mm); 3D assembly view made as a
      private page
- [x] Task 18 decisions (user, 2026-12-15): base fixed with spring nuts,
      hole pitch a multiple of 30 mm (90 mm); mounting spot is free; no
      STEP/STL files, the deliverable is the design spec only
- [x] Task 18: stand spec revision 2 as MD and PDF with 3D views, part
      drawings, fastener sections and assembly steps; lens height range
      corrected to 0.43-0.64 m (700 mm post)
- [x] Task 18 decision (user, 2026-12-15): the post is the 30120
      heavy-type profile at hand, 1000 mm, uncut (slot 6.3 mm wide,
      10.5 mm deep, 3.279 kg/m)
- [x] Task 18: stand spec revision 3 for that post: P1 is two L brackets,
      P2 a plate on the wide face; M6x12 and spring nuts now 18 each
- [x] Task 18: placement photo, choice of side, CaP-X comparison and
      depth limits added to the stand spec in docs/ (MD and PDF)

## Task 25 — B3 live: GraspNet on a RealSense frame (2026-12-17, issues #41, #55)

User request: start with B3 (spec: RealSense frame and SAM3 mask of a
real object to `/plan`, grasps drawn on the scene; pass: scored grasp
candidates on the object; no robot motion).

- [x] GPU container restarted at 00:04 today, servers were down; started
      with `perception/start_servers.sh`: SAM3 17042 and GraspNet 17044
      answer (`/docs` 200), GPU memory 6.6 GiB
- [x] Cylinder out of the gripper, cylinder and cube on the mat (user)
- [x] `claude_test/verify_capx_graspnet.py` live with SAM3 prompts for
      both objects; check the grasps sit on the object, record timing
- [x] B3 live PASS (no motion): "orange cylinder" SAM3 0.898, 2860 px,
      97 % valid depth, 78 grasps all on the object (scores 0.18-0.23),
      SAM3 5.7 s, plan 4.1 s; "orange cube" SAM3 0.891, 12 grasps all on
      it, SAM3 2.3 s, plan 1.9 s. Evidence
      `docs/verification/2026-12-17_capx_B3_graspnet_{cylinder,cube}/`
- [x] Commit the B3 evidence: user chose PR #40 (issue #56); then
      merge feat/capx-graspnet into feat/capx-c2-calibration (PR #53)

- [x] B3 live run recorded in issue #57 (with #55, #41, #56)
- [x] User asked how the B3 numbers are computed: `claude_test/plot_b3_grasps.py`
      draws `explain.png` (pipeline, grasp outlines on the frame and in 3D,
      score histogram with the on-object check) in both B3 run folders;
      recomputed on-object counts match (78/78, 12/12)
