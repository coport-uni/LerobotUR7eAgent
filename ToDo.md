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
- [x] After the camera is moved: one still frame check (no motion)
- [x] Issue #42 opened for Task 18
- [x] Task 18 correction: Min-Z at 640x480 is 0.175 m (datasheet), not
      0.15 m; accuracy is +/-2 % up to 2 m, so 0.71 m does not guarantee
      the 5 mm criterion (the z^2 scaling above was wrong)
- [x] Task 18 decision (user, 2026-12-15): distance range 0.5-0.71 m
- [x] Task 18: 3D-printed stand design spec for the 3030 profile table,
      with the user's M3x5, M4x12 and M6x12 screws; -y side, because the
      front position is off the table (branch docs/d435i-stand)
- [x] Task 18: measure slots, screw heads and free space; print; install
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

## Task 19 — Stand check, CaP-X home and workspace (2026-12-16)

User request: check the assembled D435i stand against the spec, take the
current pose as home, and set the workspace from it.
- [x] Stand measured from one still frame (no motion): camera about
      0.56 m above the table, 51 deg down (spec 45), roll 2-3 deg, lens
      y about -0.61 m (spec -0.46), 0.72 m to the cylinder (spec
      0.5-0.71); the upper Hand-E is cut off, so spec 8 fails
- [x] `ur7e_capx` home = J 0.000 -94.418 -109.174 -66.410 89.976
      -179.976 deg (TCP 0.493/-0.134/0.150 m), also the IK server
      default; the `ur7e` home is unchanged (B and C scripts use it)
- [x] Stand moved 132 mm towards +y by the user (the profile slots did
      not allow 150 mm); RealSense reads about +116 mm, lens y about
      -0.50 m; cylinder 0.63 m and cube 0.67 m from the lens (spec
      0.5-0.71); the Hand-E is in view up to its coupling, which touches
      the top edge; tilt still 50 deg. The RealSense failed to start once
      (USB I/O error after the cable moved) and worked after a reset
- [x] Camera tilted by the user: 44.9 deg (spec 45), roll 1.9 deg, lens
      0.55 m above the mat, y about -0.49 m; the whole Hand-E and the
      wrist above it in view; cylinder 0.63 m, cube 0.67 m from the lens.
      Image centre meets the mat at 0.78 m, beyond 0.71. The RealSense
      again needed a reset after the stand was touched (USB I/O error)
- [x] `measure_stand_view.py` finds the objects and fingertips itself;
      the four frames agree (moved +121 / +127 mm, fingertips 186-196 mm)
- [ ] Spec 8 checks still open: push-and-release, 1 h hold, back
      temperature, board depth at 0.5-0.71 m
- [x] `claude_test/measure_stand_view.py` added (writes
      `stand_pose_moved.txt`); `analyze_stand_pose.py` no longer stops
      when the first-frame object window is empty
- [ ] Cause of the 36 mm: the user measured about 100 mm from the flange,
      which fits the Hand-E body without the fingers (fingers about 45 mm
      in the RealSense frame); the base plate top reads about 14 mm above
      the mat (noisy, 7-30 mm), so both the TCP offset (180 mm) and the
      base height seem to contribute. Re-measure flange face to the
      fingertip end, and plate top to mat top
- [x] Printed board squares are about 37 mm, not 38 mm (user): PnP
      distances shrink by 2.6 %, so the A2 depth error changes from
      -1.67 % to about +1.0 % (still within 2 %)
- [x] Board measured by the user: 7 squares 258 mm (36.86 mm each), 5
      squares 188 mm (37.60 mm each); the RealSense image gives the same
      x/y scale ratio (0.982 against 0.980), so the print is stretched
      unevenly. Depth against PnP: -1.06 % at 38 mm, +1.07 % at 37.2 mm
- [x] Board for C2: reprint at actual size (100 %, 266 x 190 mm) and
      check both sides, or give `calibration.py` separate x and y sizes
      (user decision pending)
- [x] Board for C2: the user reprints
      `docs/calibration/charuco_7x5_38mm_a4.pdf` at actual size (user
      decision 2026-12-16); check 7 squares = 266 mm, 5 squares = 190 mm
- [x] Adjustment guide drawn on the current photos: stand and mat both
      150 mm towards +y, glove box out of the way, 45 deg; simulated view
      shows the whole Hand-E
- [ ] Height difference: fingertips about 0.19 m above the table while
      the controller reports TCP z 0.150 m; find the cause before
      lowering `z_low`
- [x] Workspace around the new home (user decision pending); three
      tests fail until then because 50 mm moves in y- and z- leave the
      present box. Proposal revised after the tilt: x 0.40-0.65,
      y -0.20-0.00, z 0.05-0.30 m (lens 0.59-0.73 m away; y up to +0.20
      would reach 0.86-0.88 m, beyond the 0.71 m depth limit)
- [x] CaP-X workspace (user decision 2026-12-16): x 0.40-0.65, y -0.20-
      0.00, z 0.05-0.30 m in `ur7e_capx` and `ur7e-ik-server`
      (`capx_workspace`); `ur7e` keeps its box through a new
      `_make_workspace` hook. 21 of 21 capx tests pass, ruff clean;
      targets just outside y and z are refused by the IK solver
- [ ] Hardware check of the new box (a refused move before motion on
      the real robot) before any commit
- [ ] The `ur7e` notes still say "z = 0 is the table surface"; the mat
      lies about 36 mm lower (fix after the height cause is known)
- [x] Matte mat laid by the user (spec 6 item 4): no depth holes on the
      mat, 17.1 % bad pixels in the same area before; plane noise 1.0 mm
- [x] Fingertip height at home: ruler about 186 mm (user), RealSense
      186-190 mm over the mat, controller TCP z 150 mm, so the mat lies
      near z = -0.036 m in the base frame, not at z = 0
- [x] GitHub issue #44 opened
- [ ] Branch, commit and PR after the user confirms
- [x] top_left stream: camera .218 answers over RTSP (640x480, 24 fps)
      but `/dev/video18` accepts no writer (no output capability, no
      holder); the host must reload v4l2loopback, then setup_camera.sh.
      top_right and top_mid read 24 fps
- [x] top_left restored (2026-12-16 06:29): the operator reloaded
      v4l2loopback and restarted the writers; all three read 24 fps over
      8 s, no frozen or black frames
- [x] Reprint failed again (user, 2026-12-16): correct in software.
      `detect_board(print_scale=...)` scales the board points along x and
      y before PnP; `measured_print_scale` = (258/266, 188/190). Synthetic
      test at 0.65 m: board origin off by 23.6 mm without it, 0.06 mm
      with it; 22 of 22 capx tests pass, ruff clean
- [x] Board decision (user, 2026-12-16): keep the measured first print
      (258 x 188 mm) with `measured_print_scale`; no reprint
- [ ] C2 preparation: glue the board flat on a rigid plate, fix it to the
      Hand-E (spec 6 item 5), then write the C2 pose script (15-25 poses,
      operator present; a new kind of motion, needs the user's go-ahead)
- [x] Calibration details written down (user request 2026-12-16): spec
      3.4 (board measurement, `measured_print_scale`, mounting, camera
      pose before C2, mat at z -0.036 m) and `docs/calibration/README.md`
- [x] Board mounting guide `docs/calibration/board_mount_guide.png`
      (RealSense frame, side view, holder): plate 300 x 215 mm, PETG
      holder gripped by the fingers, arm 100 mm towards -y, 60 mm above
      the tips, 25 deg back; the first idea (48 deg) hits the Hand-E
- [ ] Check the Hand-E body thickness (assumed 70 mm) before printing
      the holder, so the plate keeps its 20 mm gap
- [x] Files from the calibration write-up: new
      `docs/calibration/README.md` (board, measured print, `print_scale`,
      mounting) and `docs/calibration/board_mount_guide.png`; spec 3.4 got
      four bullets (old spec copy in
      /workspace/Archive/LerobotUR7eAgent_calib-docs_2026-12-16)
- [x] GitHub issue #46 opened for the C2 board preparation (split
      from #44)

## Task 20 — Ceiling cameras on the main stream (2026-12-16)

User request: switch the RTSP cameras to the main stream. The sub stream
was the same view squeezed from 16:9 to 4:3 (scale 2.0 x, 1.5 y).
- [x] `.env` / `.env.example` `CAMERA_RTSP_PATH` -> `.../channels/01`
      (old copies in /workspace/Archive); writers restarted, all three
      1280x720 at about 24 fps through LeRobot
- [x] `ur7e` embodiment, LeRobot commands, verification scripts and docs
      use 1280x720; three-camera read keeps the 20 Hz loop (19.9 Hz)
- [x] GitHub issue #45 opened
- [ ] Agent run with the larger images: cost, latency, B09 comparison
- [ ] Branch, commit and PR after the user confirms
- [x] Resolution choice for the main stream (2026-12-16, research):
      keep 1280x720 for now; 1920x1080 is the candidate to test, 2691
      visual tokens an image against 1196 at
      1280x720; 2560x1440 costs 4784 and its PNGs fill the 128 MB
      request limit soonest. The new framing was set by the user
- [ ] Offline comparison 720p / 1080p / 1080p crop (user decision
      pending)
- [x] New encoder settings set by the user (Highest, 20 fps, I-frame 20)
      confirmed on .220 and .219; .218 still sends 24 fps, I-frame 50
- [x] .218 set the same way by the user: all three send 20 fps, I-frame
      20, about 5.3-5.6 Mbit/s
- [x] Repeated frames found: 27 of 160 on every camera, also after two
      restarts, because ffmpeg guesses 24 fps for the 20 fps stream; a
      trial of `-fps_mode passthrough` on .218 gave 20.0 fps, 0 of 200
- [x] Fixed by the user's choice: all three cameras set to 24 fps
      (I-frame 20, about 5.5 Mbit/s); 24.0 fps read, 0 of 200 frames
      repeated. `setup_camera.sh` stays unchanged; after the
      user's restart at 06:48:38 without the trial option all three
      still read 24.0 fps with 0 of 200 repeated
- [x] `scripts/camera/README.md`: main and sub stream explained, and a
      note to keep the cameras at 24 fps (20 fps repeats 1 frame in 6)

## Task 21 — Board holder design spec (2026-12-16, issue #46)

User request: write a design spec for the C2 board holder in the style
of the stand spec, without CAD; first list what the user must measure.
- [x] Measurement list for the user: finger closing direction at home,
      finger pad size and surface, finger opening range, Hand-E body
      thickness and width, finger length below the body, items on the
      camera side of the body, flange to fingertip, paper margins,
      plate material, printer build volume, spare screws. Grip force
      needs no measurement (driver 0-255, default 128)
- [x] Measurements from the user
- [ ] Spec `docs/mounts/UR7e_CaPX_보드홀더_설계사양서.md` (MD and PDF,
      figures, parts, print settings, assembly, checks)
- [x] Hand-E dimensions from the Robotiq manual (2026-07-12) Fig. 5-1,
      5-6, 5-16, 5-17: base to fingertip 146 mm, body 100.5 mm, fingers
      45.5 mm below the body, open gap 50 mm (66.4 mm outside), body
      Ø75 near the coupling, coupling 16.9 mm; NBR pad 24 x 20 mm,
      aluminum finger 21 mm wide. The RealSense photo shows silver
      fingers, so likely aluminum (to confirm)
- [x] User answers: fingers close left-right (toward the camera);
      flange to fingertip re-measured 160 mm (controller TCP 180 mm is
      20 mm beyond the fingertip ends, part of the 36 mm height gap);
      printer 200 x 200 x 200; bolts MISUMI SFB-M4X12
- [x] Paper layout from `charuco_7x5_38mm_a4_real.pdf`: squares
      266 x 190 mm, margins 15.5 mm left/right, 10 mm top/bottom;
      scaled print 258 x 188 gives about 19.5 / 11 mm
- [x] Plate decision: two halves 148.5 x 196 mm with an interlocking
      (toothed) seam, since A4 does not fit a 200 x 200 bed; paper held
      by bolts in the left/right margins instead of glue
- [x] Item 6 question figure `docs/calibration/q6_camera_side_check.png`
      (cable connector on the camera side, about 110 mm above the tips)
- [x] User answer to item 6: nothing sticks out (a, b, c all no);
      fingers are the flat NBR rubber ones. Spare bolt count still open
- [x] Put the holder spec, figures and PDF under `docs/calibration/`
      in the same layout as `docs/mounts/` (user request)
- [x] Spec `docs/calibration/UR7e_CaPX_보드홀더_설계사양서.md` and PDF
      (13 pages), figures from `claude_test/make_board_holder_figs.py`:
      plate halves with 7 teeth, H2 seam bar, H1 block (pad pockets
      25 x 21 x 0.8), clamp strips, 12 M4 bolts, about 326 g, board
      0.444 m from the lens at 31.6 deg. The spec line above named
      `docs/mounts/`; the user asked for `docs/calibration/` instead
- [x] Updated `docs/UR7e_CaPX_개발사양서.md` 3.4 (mounting, mat z
      -0.016 m from the 160 mm flange-to-tip, C2 TCP z 0.20-0.25 m,
      never below 0.15 m) and `docs/calibration/README.md`
- [ ] Print the test coupons, then the parts; assemble and run the
      spec chapter 10 checks (user)

## Task 22 — While the holder prints: box check, C2 poses, links, snapshot (2026-12-16, issues #44, #46)

User decisions (2026-12-16): 1 go; 2 the C2 poses may move the real
robot as long as they stay inside the CaP-X workspace (no board yet);
3 keep the controller TCP (180 mm) for now; 4 fix the links. Later
request: one still from all four cameras (three RTSP and the RealSense).

- [x] Stand spec image links: `docs/mounts/UR7e_CaPX_카메라거치대_설계사양서.md`
      linked `mounts/...` after the move; now relative to its folder,
      all 15 images resolve. Dev spec 6 item 3 points to `docs/mounts/`
- [x] Snapshot `docs/verification/2026-12-16_scene_snapshot/` with
      `claude_test/snapshot_cameras.py`: three ceiling cameras saved; a
      person and a laptop screen in `top_mid` blurred (original kept out
      of the repo)
- [x] RealSense off USB since about 07:38 (error -71; re-authorising
      bus 4 did not help): user to replug, then add its frames
- [x] Box check on the real robot: targets just outside each face of
      the CaP-X box are refused before motion and the joints do not move
      (#44)
- [x] C2 pose script: 15-25 poses, TCP z 0.15-0.30 m and inside the box,
      board predicted in view at each pose; first a dry run (IK and
      projection only), then the real robot through the poses without
      the board, operator present (#46)
- [ ] TCP: controller 180 mm kept for now (user); fingertip is 160 mm
- [x] RealSense replugged by the user; snapshot retaken at 09:55 with all
      four cameras (90.9 % valid depth)
- [x] Box check PASS (`claude_test/verify_capx_box.py`): six faces
      refused 10 mm outside by the IK server and the guard chain,
      accepted 10 mm inside, joints moved at most 0.002 deg
- [x] C2 poses (`claude_test/run_c2_poses.py`): 20 poses planned (home
      TCP is z 0.1497, so the run lifts 50 mm first), driven on the real
      robot without the board: 20/20 reached, no guard abort
- [x] Holder spec 10: clear the mat before C2 (the 80 mm cylinder is
      above the plate edge at home); PDF rebuilt (12 pages)
- [x] `docs/calibration/q6_camera_side_check.png` is gone from disk but
      still linked from the holder spec and README (ask the user)
- [ ] C2 with the board: re-run `--move` once the holder is on, then
      solve and check (spec C2)
- [x] q6 figure deleted by mistake (user): redrawn with the same script,
      holder spec PDF rebuilt (13 pages, figure back)
- [x] Mat cleared by the user before C2
- [x] Workspace size drawn on the RealSense frame
      (`docs/verification/2026-12-16_scene_snapshot/workspace_box.png`);
      the home TCP lands about 20 mm below the fingertips, as the 180 mm
      TCP against the 160 mm fingertip predicts (recorded on #46; floor
      z 0.05 too high to grasp from the mat, noted for #44 after C2)
- [x] Holder not on yet (RealSense frame 2026-12-16 10:2x): C2 software
      prepared instead: `run_c2_poses.py --move` captures at 1280x720,
      saves board/flange pairs (`samples.json`), `--payload-kg` sets and
      restores the payload, `--solve` writes `camera_to_base.json` with
      residuals and leave-one-out. Synthetic check: lens within 1.9 mm.
      Second no-board run at 1280x720: 20/20, joint error <= 0.003 deg
- [x] Controller payload read: 1.30 kg, CoG (0, 0, 0.00007) m; the CoG
      is at the flange, against the Hand-E manual's z 59 mm
- [ ] C2 with the holder: payload for the run (user decision), then
      `--move --suffix _board`, solve, contact check (5-9 points)

- [x] Payload decision (user, 2026-12-17): keep 1.30 kg, CoG (0, 0, 0)
      during C2; run `--move` without `--payload-kg` (issue #46)

## Task 23 — Payload estimation (2026-12-17, issue #47)

User request: save the present payload values, then try the controller's
payload estimation.

- [x] Saved (read-only RTDE, `claude_test/read_payload_state.py`):
      1.30 kg, CoG (0, 0, 0.00007) m, inertia 0.002384 diagonal; TCP
      offset from FK (0, 0.001, 0.180) m; at home the TCP force reads
      (-0.9, -6.2, -42.9) N, so the wrist sensor is not zeroed
- [ ] Operator runs the estimation on the teach pendant (hold-to-run)
- [ ] Read the new values, compare with the Hand-E manual (1.068 kg,
      CoG z 59 mm), keep or restore (user decision)
- [x] Payload kept as it is (user, 2026-12-17); estimation not run (#47)
- [x] C2 with the board on the holder (2026-12-17, #46): 24 corners at
      home, 0.446 m (plan 0.444). `--move --suffix _board`: 20/20 poses,
      all 24 corners at every pose, home error 0.001 deg
- [x] First solve with `measured_print_scale` (258/266, 188/190): mean
      residual 4.1 mm, max 6.8 mm, 1.27 deg; residuals do not follow
      gravity (plate sag ruled out); PnP reprojection 0.4-1.9 px
- [x] Cause: the board is printed evenly. A free x/y ratio fits 1.0008
      (reprojection 0.93 -> 0.42 px); the uniform scale fitted on the
      hand-eye residual is 0.985 (37.43 mm squares): mean 0.84 mm, max
      2.38 mm, 0.27 deg, leave-one-out <= 0.92 mm / 0.12 deg; lens at
      (0.471, -0.514, 0.544) m. User ruler: about 37 mm per square
- [x] `run_c2_poses.py --solve RUN --fit-scale | --square-scale S`;
      corners cached in `corners.json`, frames archived outside the repo
- [x] User: measure 7 squares and 5 squares end to end on the mounted
      board; then fix `measured_print_scale` (library) to that value
- [ ] Contact check (spec C2, 5-9 points, mean <= 5 mm): method to agree
- [x] `docs/calibration/KakaoTalk_20261217_135147346.jpg` shows a person
      at the right edge: crop or leave out before any commit
- [x] User measured 263 mm (7 squares) and about 190 mm (5 squares);
      263 x 190 as separate scales gives 2.50 mm mean, even 263/266 gives
      0.87 mm mean, 2.06 mm max, 0.27 deg, leave-one-out <= 0.88 mm /
      0.12 deg. `measured_print_scale` set to (263/266, 263/266); the
      uneven-print test keeps its own 258 x 188 scale; 22 tests pass
- [x] Result saved as `docs/calibration/realsense_camera_to_base.json`
      (lens (0.471, -0.515, 0.545) m); spec 3.4 and
      `docs/calibration/README.md` updated
- [x] Person in `KakaoTalk_20261217_135147346.jpg` blurred (original in
      /workspace/Archive)
- [x] `claude_test/verify_c2_fingertips.py` written (six TCP points
      inside the box, fingertips from depth vs FK, mat plane); targets
      and straight paths pass IK offline
- [x] Run it once the user has removed the board holder (#46)
- [x] Gripper opened on the user's request so the holder can come off
      (2026-12-17): position 68 (holding the 40 mm block) -> 3 (open);
      it is to be closed again before the fingertip check (#46)

- [x] Tracking note: the gripper open, the board scale change, the
      calibration file and the fingertip check all belong to issue #46
      (C2); no separate issue is opened for them
- [x] Fingertip check tracked in its own issue #48 (part of #46)
- [x] Holder removed by the user, gripper closed (240, fingers touching);
      `verify_c2_fingertips.py` run, 6/6 points reached (#48)
- [x] Result is not a valid check: the camera point sits 54-63 mm
      nearer along the viewing ray than the FK fingertip (point 4: 14 mm),
      lateral 5-21 mm. From the camera (47 deg down, -y side) the fingers
      hide behind the Hand-E body and the black pads give little depth;
      the lowest slice is the body's front-bottom edge (33 mm towards the
      camera, 45.5 mm above the tips). Fitted mat plane z -0.0115 m at
      the work centre (expected -0.016 m), slope 1.4 % along y
- [ ] Redo with a well-seen target: the orange 35 mm cylinder held in
      the fingers, sticking out below them; fit its axis and lower rim
      and compare with the FK TCP axis (user to insert it)

- [x] Tracking note: the fingertip run and the planned cylinder check
      belong to issue #48 (part of #46); no separate issue is opened
- [x] Cylinder check opened as its own issue #49 (follows #48, part of #46)
- [x] Cylinder check (#49, `claude_test/verify_c2_cylinder.py`): the user
      put the cylinder in, said it sticks out about 52 mm, switched the
      pendant back to Remote Control; 6/6 points reached
- [x] Axis (horizontal): error x 0.5 +/- 1.1 mm, y -2.6 +/- 1.0 mm, circle
      fit RMS 0.9-1.3 mm. Lower end: +23.3 +/- 1.3 mm at every point, the
      same offset everywhere. At home the lower rim has valid depth and
      sits 17.5 mm in front of the axis as it should; it is 192 mm from
      the flange, so the cylinder sticks out about 32 mm below a 160 mm
      fingertip; the 52 mm reading likely starts at the pad top (about
      140 mm). The user is asked to re-measure from the fingertip end

- [x] Tracking note: the cylinder run and verify_c2_cylinder.py are the
      work issue #49 was opened for; results posted there
- [x] Re-measure the protrusion and recompute the end error: issue #50
- [x] User re-measured 31 mm from the fingertip end (#50). Recomputed from
      the saved run (no motion, `recomputed_31mm.json`): error x 0.5,
      y -2.6, z 2.3 mm mean (spread 1.1 / 1.0 / 1.3), mean norm 4.0 mm,
      max 4.8 mm: spec C2 mean <= 5 mm passes. With the reprojection
      (0.42 px) and leave-one-out (<= 0.88 mm) checks, C2 is complete

- [x] Tracking note: the 31 mm recompute and the C2 pass are the work
      issue #50 was opened for (its three checkboxes); results on #50, #46
- [ ] Lower the CaP-X box floor before C3: issue #51 (user decision)
- [x] Box check and C2 run collected in issue #52 for the PR

## Task 24 — Commit and PR (2026-12-17, user request)

- [x] Photos reviewed (101 images, two CAD renders): no people, screens
      or credentials beyond the blurred ones; no file over 5 MB
- [x] Branch `feat/capx-c2-calibration` from `feat/capx-graspnet`
      (PR #40 still open): camera 720p, CaP-X box, stand spec move,
      holder spec, C2 calibration, then the records; `.claude/settings.json`
      (a local permission change) left out
- [x] 22 capx tests pass, ruff clean on the 21 changed Python files
- [ ] PR #53 merged after #40: tracked in issue #54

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

## Task 26 — C1: `capx` inside the 50 mm box (2026-12-17, DRAFT, awaiting user confirmation)

User request: merge PR #40, then start C1 (spec 5.4: three to five
instructions such as "raise the gripper 5 cm", several runs each;
generated code, reached position and the next-turn judgement; pass:
right direction and distance within 5 mm, no guard violation, correct
finish; records R1-R5 and R7).

- [x] PR #40 merged (2879b8e); PR #53 retargeted to main (clean);
      `feat/capx-graspnet` deleted after the merge; issue #41 closed
- [ ] Branch `feat/capx-c1` from `feat/capx-c2-calibration` (C1 needs
      its home, box and calibration; PR #53 is still open)
- [ ] `claude_test/verify_capx_c1.py`, reusing `verify_agent.py`:
      `ur7e-ik-server --box-m 0.05` (same home and floor), then
      `inspect-robots run "<instruction>" --policy ur7e_capx
      --embodiment ur7e_capx -E box_m=0.05 -E extrinsics_file=...` in a
      pty; R2 frames before and after (3 HikVision + RealSense), R3
      video, R4 RTDE csv from a read-only client, R5 depth before and
      after, R7 transcript, code per turn, calls and tokens
- [x] Judge each run from RTDE: TCP displacement against the
      instruction within 5 mm per axis, no box-guard abort, the trial
      ends with FINISH; the verdict prompt answered from that
- [x] Dry check first without motion (`--policy` bind, IK server, box
      docs the model sees)
- [x] Real runs (robot moves, LLM-generated code for the first time):
      instructions and repeats as the user confirms
- [x] Records: `docs/verification/<date>_capx_C1_*`, README rows,
      claude_test index, issue, PR
- [x] User confirmed the plan: model Sonnet 5.5; four instructions x 3
      runs, all at least 20 mm inside the box: (1) up 3 cm, (2) down
      2 cm, (3) +x 3 cm, (4) -y 2 cm and up 2 cm
- [x] Branch `feat/capx-c1` from `feat/capx-c2-calibration`; issue #58
- [x] `ur7e_capx` policy records `llm_usage` (calls, tokens) per trial
      in the log; capx 0.4.0 kept none (3 tests)
- [x] `claude_test/verify_capx_c1.py`; dry run PASS (no motion, done,
      one call, about $0.01); ffmpeg on the loopback devices stopped
      when the CLI reopened them, so the mp4 is written from the reader
      threads; the RealSense is held by the CLI, so the frames the LLM
      saw are saved instead of a RealSense video
- [x] First up3 run: 27.65 mm (pass), but RTDE showed 29.4 mm reached
      and then a 2 mm pull-back: the observation after a chunk was read
      while the arm trailed, and the FINISH hold used it. Fix: the
      policy marks each motion chunk's last action and the embodiment
      holds it until the joints are within 0.02 deg (at most 3 s); notes
      updated; 7 tests (policy, fake-robot settle, docs). Attempt kept
      in `attempt1_no_settle/`. Rerun 29.34 mm, no pull-back
- [x] The other 11 runs with the fix
- [x] C1 series result: 10/12 PASS. Moving runs within 0.71 mm per axis
      (mean 0.64 mm), rotation <= 0.04 deg, no guard change or abort in
      any run. FAIL xplus3 r2 (`content_filter` on the first reply) and
      r3 (tool-call markup three turns in a row, capx stopped); no
      motion in either. Markup in 17 of 52 turns; 52 calls, about $2.47.
      Policy errors were first counted as guard violations; rescored
      from the saved logs (`--rescore`)
- [x] Photos and videos checked: no people (video change <= 3.4 %)
- [x] Records: docs/verification README row, spec 5.4 C1 record line
- [x] User to decide on the two model failures (C1 not fully passed):
      add a "Replies" sentence to the notes and rerun all 12 runs
- [x] Commit, PR (after the decision; not merged with a FAIL recorded):
      superseded by the items below
- [x] Notes sentence (plain Python, no tool-call markup, stop word alone)
      with a docs test; series 1 kept in `attempt2_before_reply_note/`
- [x] Rerun the 12 runs; records
- [x] Series 2: 11/12 PASS; moving runs within 0.82 / 0.43 / 0.63 mm,
      mean 0.60 mm; no guard change or abort; markup 10 of 41 turns, no
      text before a stop word; about $1.12. FAIL down2 r2: content_filter
      on the first reply, no motion
- [x] A person behind the fence in down2 r2 (before, top_mid): originals
      backed up to /workspace/Archive/LerobotUR7eAgent_C1_unblurred_2026-12-17,
      fence area blurred in all C1 top_mid photos and videos (52 + 26)
- [x] User to decide on the content_filter failure (C1 still not 12/12):
      retry a blocked reply once in the policy, then rerun the 12 runs
- [x] Commit, PR (after that decision): superseded by the items below
- [x] `Ur7eCapxPolicy`: a `content_filter` reply is requested once more
      (counted as a call and as `content_filter_retries`); 1 test, 34 pass;
      series 2 kept in `attempt3_before_filter_retry/`
- [x] Series 3 (12 runs); records
- [x] Series 3: 10/12 PASS. FAIL up3 r2: blocked, retried, blocked again;
      FAIL yminus2_up2 r3: one block recovered, then two markup turns and
      a KeyError (three code failures). Over 36 runs: the 31 that moved
      within 0.97 mm, no guard change or abort, all 5 FAILs model or
      provider side with no motion. Series-3 photos checked (no people),
      fence area blurred, originals archived
- [x] User to decide how C1 is judged (the robot side passes every run;
      Sonnet 5.5 fails about 1 in 7 runs on its own output): one series on
      Opus 5.5 (`C1_MODEL`); series 3 kept in `attempt4_sonnet_series3/`
- [x] Series 4 on Opus 5.5 (12 runs); records
- [x] Series 4 (Opus 5.5): 12/12 PASS, error <= 0.58 mm, no guard change
      or abort, 26 turns, no markup, about $1.17; photos checked (no
      people), fence area blurred, originals archived. C1 passes on Opus
- [x] User request: highlight video of a Sonnet and an Opus success
      (ceiling cameras only; RealSense left out, user decision):
      `claude_test/make_c1_video.py` -> `c1_sonnet_vs_opus.mp4` (15.3 s)
- [x] C1 folder 218 MB: frames re-saved 640 px wide (95 MB); the 955
      full-size jpgs archived in /workspace/Archive/LerobotUR7eAgent_C1_fullres_jpg_2026-12-17
- [x] The capx config logs `sam3_url`: the GPU host address replaced by
      `<gpu-host>` in the 50 C1 inspect logs (originals archived); no API
      key in any file; no tracked file holds the address
- [x] User go-ahead: commit, push, PR into `feat/capx-c2-calibration`
- [x] Commit, push, PR: 04cbf1b, d27c7e1 on `feat/capx-c1`, PR #59 into
      `feat/capx-c2-calibration` (stacked on PR #53)
- [x] PR #59 merged after PR #53 (f05d478)

## Task 27 — Merge PR #53 and #59: 720p re-runs first (2026-12-17, user request)

User request: merge what is done so far, then list the remaining steps.
PR #53 records NOT VERIFIED (the A and B checks not re-run at 1280x720),
so merging waits for those runs (user decision: run them now, the two
printed objects stay on the mat; B09 left out).

- [x] Robot to the bench (`ur7e`) home with the embodiment reset
- [x] `verify_follower.py a01 ... a09` at 1280x720 (all PASS)
- [x] `verify_record_replay.py` (A11) at 1280x720 (PASS)
- [x] `verify_agent.py b01 b02 b03 b04 b05 b06 b07a b07b b08 b10` (all PASS)
- [x] Photos checked; records; PR #53 Testing updated (30c0843)
- [x] Merge PR #53, then PR #59 (after main is merged into it): 81ccc0f, f05d478
- [x] Remaining steps listed for the user

Found during the runs (2026-12-17):

- [x] A08 crash diagnosed: the watchdog's control release holds the
      GIL for ~503 ms (`claude_test/debug_gil_stall.py`,
      `debug_a08_stall.py`); fix: `camera_max_age_ms` (default 1000)
      in `ur7e_follower`, unit tests in
      `packages/lerobot_robot_ur7e/tests/test_camera_age.py` (user
      decision); A08 PASS after the fix
- [x] A09 stop check counted two timed joint reads as a send; now
      counts the servoJ calls accepted during the stop (0, PASS)
- [x] Joint6 turned to the CaP-X home orientation (-179.976 deg) and
      checked in images (user request; `rotate_j6_capx.py`)
- [x] A04 joint6 return: the wrist cable rests elsewhere (ROI 4.2 %,
      joint error 0.002 deg); masking the cable by opening does not
      separate it from the gripper turn at 720p; re-run at the CaP-X
      joint6 orientation, then decide with the user; at -179.976 deg
      A04 PASSES (0.98 % against 1.0 %, recorded as close)


## Task 28 — CaP-X C3: pick the cube and move it 30 mm (2026-12-17, user request, draft)

User decision: C3 is the orange cube picked up and moved 30 mm left or
right (base y, as B09 moved the lamp), 10 trials. The new box floor
(#51) follows from a mat height the user measures and shares.

Before the floor height:

- [x] Draft confirmed by the user ("진행해보자" and the three decisions); issue #61; branch `feat/capx-c3` from main
- [x] Commit the Task 26/27 checkbox flips on that branch
- [x] Model notes: the home tool quaternion [0, 0.7071, 0.7071, 0]
      (w, x, y, z: gripper pointing down) and a correct IK refusal hint
- [x] `claude_test/verify_capx_c3.py` from `verify_capx_c1.py`: one
      instruction per trial (direction alternating +y / -y), the
      `ur7e_capx` workspace without the 50 mm box, per-trial records
      (4 cameras before/after, motion.mp4, rtde.csv, turns.md,
      inspect_log.json, summary.json), results table; cube position
      before and after from SAM3 + depth + `realsense_camera_to_base.json`

After the user's measurement (#51):

- [x] New floor in `capx_z_m` (`ur7e_capx`, `ur7e-ik-server`), the
      model notes and the `ur7e` "z = 0 is the table" note: TCP z -0.027
      m, the operator's jogged point (user decision); the capx notes'
      workspace sentence replaced (floor in mm, TCP 20 mm beyond the
      fingertips, mat height); the `ur7e` sentence itself left as it is
- [x] Hardware: a move below the new floor refused before motion
      (`claude_test/verify_capx_box.py`): PASS twice, robot moved
      0.0029 deg at most; refusal text now names the bound with three
      decimals (`[-0.027, 0.300]`)
- [ ] Trial 1 with the operator: check the Hand-E approach depth
      against Contact-GraspNet's Franka assumption
- [x] 10 trials on Opus 5.5, operator present, video per trial
- [x] Results: success count, failures by cause, LLM calls, time,
      tokens and cost; comparison with the B09 baseline
- [x] Photos checked; `docs/verification/README.md` row; spec C3 note;
      PR with the console output

Decisions (2026-12-17, user):

- Success in two stages: the spec C3 success (lifted, held 2 s) and a
  move success (set down 30 +/- 10 mm along the instructed direction,
  measured in the base frame from the RealSense)
- Positions as in B09: the cube placed once, trials alternate +y / -y
  so it goes back and forth; re-placed only when a failure leaves it
  out of place
- Per trial at most 30 LLM calls and 900 s

Added during the task (2026-12-17, user requests):

- [x] Docs brought up to date (user decision): CaP-X spec header, SAM3
      weight status, B2 / B3 / B4 run records; verification README C2
      row now names the calibration in use (263/266); LeRobot spec
      gains `camera_max_age_ms` and the 2026-12-17 A and B re-run
      records; root README results tables use the 2026-12-17 values
- [x] README hero replaced by the C1 Opus 5.5 "+x 3 cm" run (user
      decision: C2 has no video, only stills): `c1_opus_xplus3.gif`
      from `claude_test/make_c1_readme_gif.py`; frames checked, fence
      area already blurred, no one in view
- [x] Commit the docs and GIF on `feat/capx-c3` (with the user's go-ahead): user go-ahead 2026-12-17
- [x] After C3: README hero becomes a passing C3 trial video (user request), recorded with the C3 results
- [x] Floor point recorded without motion (`capture_floor_point.py`),
      then lifted straight up and moved to the CaP-X home
      (`lift_to_capx_home.py`, user decision); tests 42 passed, ruff clean
- [x] y range wider? (user question: RealSense looks along +y):
      projected mat points stay in the image for y -0.25..+0.10
- [x] y range -0.20..0.00 -> -0.25..+0.05 (user decision 2026-12-18):
      `capx_y_m`, notes, package README, spec; tests 42 passed
- [x] Hardware: refusal check with the new y faces (`verify_capx_box.py`):
      PASS, robot moved 0.0020 deg
- [x] Hardware (user request): move the TCP to both y edges and the
      centre (10 mm inside, x 0.52, TCP z 0.05 via z 0.15), check that
      the RealSense still segments the gripper (SAM3) with valid depth,
      and that the camera-measured shift between positions matches FK
      (`claude_test/verify_capx_y_edges.py`)
- [x] That check, attempt 1 FAIL by its own method ("gripper" scored
      0.0 and took the whole arm; the mat patch overlapped the cube), so
      the shift comparison was dropped; attempt 2 PASS: arm end found,
      mat depth within 2.4 mm of the calibration at 0.59-0.79 m, cube
      found and still where the arm does not cover it; the arm at y -0.24
      covers 99 % of the cube (perceive with the arm away from the camera)
- [x] Commit the floor and y-range work on `feat/capx-c3` (user
      go-ahead 2026-12-18); robot confirmed at the CaP-X home first
      (0.0017 deg, no motion needed)
- [x] C3 model notes (2026-12-18): home quaternion and TCP axes from FK,
      Hand-E closes along TCP y (seen at home in top_left, base x;
      `docs/verification/2026-12-18_capx_C3_gripper_axis/`), Franka
      fingertip depth 0.1034 m for `plan_grasp`, calibration accuracy
      (mean 4.0, max 4.8 mm), look with the arm near home;
      `wxyz_from_rotation` in `ik.py`; tests 43 + 3 passed
- [x] `claude_test/verify_capx_c3.py` written; hold check tested on a
      synthetic profile
- [x] C3 trial 1 (cube at about (0.49, -0.17), +y), operator present:
      grasped (gripper 76) and held 13 s at 4 cm (lift_hold), then the
      9th LLM request failed with HTTP 413 (request too large: four
      camera PNGs per turn, three at 1280x720, accumulate); 3 of 8 turns
      lost to prose before the code (SyntaxError); the cleanup opened
      the gripper at 4 cm, so the cube's end position is not the agent's
- [x] Fix the request size (user decisions 2026-12-18): the LLM sees the
      RealSense and top_mid only, top_mid downscaled to 480 px by the
      new `ceiling_image_width` option of `ur7e_capx` (about 0.9 MB per
      turn, 30 calls under 32 MB); the notes' Replies sentence says to
      put explanations in `#` comments and not to write the next turn's
      report; attempt 1 kept as a preparation run in
      `attempt1_request_too_large/` (not one of the 10); tests 49 passed
- [x] C3 series trial 1 (+y): lift_hold and move both succeeded: held
      10.5 s at 3.5 cm, cube +32.3 mm in y, 1.8 mm in x, 5 turns,
      about $0.29, 58 s; no one in the frames
- [x] C3 series trial 2 (-y): protective stop while descending onto the
      cube (TCP z 0.015, fingertips at the cube top, gripper 91); the
      agent read `motion_report` and gave up (6 calls). The last
      RealSense frame shows one finger in front of the cube, so the
      fingers most likely close along base y at home, against the notes
      (base x, read from top_left); clearance is about 5 mm a side. The
      script hung in its cleanup (follower moveL during the stop) and
      was stopped by hand; trials 3-10 did not run
- [x] Robot released from the protective stop (user decision: Dashboard
      unlock after the operator looked), then gripper open, straight up,
      home (`claude_test/recover_from_stop.py`)
- [x] Finger axis checked directly and the notes corrected: the operator
      saw the fingers on the camera side and the far side (base y = TCP
      x at home); notes and test now say TCP x; applies from trial 3
- [x] Cleanup: skip the moveL when the controller is stopped (the series
      then stops on the safety mode); trial 2 records rebuilt from its log
- [x] C3 trials 3-5 run (series stopped at trial 5 on the safety mode):
      trial 3 (+y) PASS/PASS, held 11.8 s, cube +30.5 mm y / 4.1 mm x,
      5 turns, $0.29, 59 s; trial 4 (-y) PASS/PASS, held 18.7 s, cube
      -33.7 mm y / -0.7 mm x, 5 turns, $0.31, 60 s; trial 5 (+y)
      protective stop while descending (lowest TCP z 0.0037, fingertips
      about 6 mm below the cube top, then pushed back to 0.0136), agent
      read `motion_report` and gave up (4 calls, $0.20, 44 s); cleanup
      skipped as designed
- [x] Trial 5 cause analysed: the open Hand-E reads 91 (about 45.7 mm)
      against a 40 mm cube, so about 2.9 mm a side; the agent aimed at
      the median of the top-face points, which leans toward the camera
      (-y) because the band also holds the top of the camera-side face;
      after placing, the perceived cube sat 1.2 / 6.3 / 4.0 mm on the -y
      side of the TCP that had just held it (trials 1, 3, 4)
- [x] Release the trial 5 protective stop (user go-ahead): Dashboard
      unlock, gripper open, straight up, home (`recover_from_stop.py`)
- [x] Correction to the trial 5 analysis above: 91 is the reading after
      the stop (raw 24); at the impact the gripper was fully open (raw 3,
      about 49.4 mm), so the clearance is about 4.7 mm a side, not 2.9
- [x] Clearance fix, software (user decision): estimator check
      (`claude_test/analyse_c3_cube_centre.py`): median of the top band
      -3.8 mm mean (up to -6.3) against the TCP y, 2nd-98th percentile
      midpoint -0.8 mm (up to -2.7); notes now give the open width and
      the slant advice (calibrated only), `verify_capx_c3.py` reports the
      midpoint from trial 6 on (median kept); tests 51 passed
- [x] C3 trial 6 (-y): protective stop on the descent again (lowest
      TCP z 0.0046), gave up, 6 calls, $0.33, 56 s; series stopped. The
      agent followed the midpoint advice but kept only 4 mm below the
      highest point: the band held 18 mm of the face nearest the camera
      and its aim was (0.5373, -0.1903) against the script's 8 mm band
      midpoint (0.5317, -0.1830), 7.3 mm toward the camera
- [x] Notes made exact: the top is the 95th percentile of the heights and
      the band 8 mm below it (`top_face_band_m`, shared with
      `verify_capx_c3.py`); a narrower band or one from the highest point
      holds only the near part of the face; tests 51 passed
- [x] Release the trial 6 protective stop (user go-ahead), home
- [x] C3 trials 7-10 with the exact band note, all four PASS/PASS:
      7 (+y) held 12.4 s, dy +28.8 / dx -0.7 mm, 4 calls, $0.22, 52 s;
      8 (-y) 15.2 s, -31.4 / -0.7, 4 calls, $0.23, 63 s; 9 (+y) 17.3 s,
      +28.6 / -1.9, 5 calls, $0.32, 85 s; 10 (-y) 12.9 s, -30.0 / +0.6,
      4 calls, $0.22, 53 s. Series total: 7/10 on both stages (trials
      1-6: 3/6, three protective stops on the descent; 7-10: 4/4),
      about $2.76; robot home in normal mode
- [x] C3 repeat with the final notes (user decision 2026-12-18: Opus 10
      + Sonnet 10, one folder per model): Opus 5.5 10 trials into
      `2026-12-18_capx_C3_pick_opus_r2/` (`C3_SERIES`, new in
      `verify_capx_c3.py`)
- [x] Sonnet 5.5 10 trials into `2026-12-18_capx_C3_pick_sonnet/`
- [x] Protective stops released without asking (user decision
      2026-12-18): `recover_from_stop.recover()` (unlock, open, lift,
      home) is called by `verify_capx_c3.py` after a stopped trial and
      the series carries on; `--stop-on-stop` keeps the old behaviour.
      The Opus r2 run had already started with the old code, so a stop
      there still ends it and the Sonnet run picks up the new code
- [x] Opus r2 progress: trials 1-7 all PASS/PASS (holds 7.1-17.3 s, dy
      +28.4..+31.8 / -30.3..-33.2 mm, |dx| <= 2.1 mm, 4-5 calls and
      $0.21-0.28 each except trial 7: 8 calls, $0.52, the extra calls
      re-measuring the cube after the arm had hidden it); trials 8-10
      running
- [x] Opus r2 trial 8 (-y) PASS/PASS: held 9.8 s, dy -32.7 / dx -0.9 mm,
      4 calls, $0.21, 45 s
- [x] Opus r2 done: 10/10 PASS on both stages, no protective stop; holds
      7.1-17.3 s, |dy| 28.4-34.9 mm (mean 31.4), |dx| <= 2.1 mm; 4.8
      calls (4-8), 57k tokens, $0.27 a trial, $2.72 in all; trial 9
      (+y) 6 calls, $0.37, trial 10 (-y) 4 calls, $0.22. Sonnet series
      started after a NORMAL safety check
- [x] Sonnet 5.5 done: 10/10 PASS on both stages, no protective stop
      (the auto-release was not needed); run 65.0 s mean (48-82), |dy|
      30.2 mm mean (25.7-35.1, |err| 2.7 mean, 5.1 max), |dx| 0.8 mean,
      6.1 calls (4-8), 51k tokens, $0.13 a trial, $1.34 in all; holds
      18.0 s mean (8.8-32.3). Opus r2 for comparison: 56.5 s, |dy| 31.4
      mm (|err| 1.9 mean, 4.9 max), |dx| 1.0, 4.8 calls, 57k tokens,
      $0.27 a trial, holds 12.3 s mean
- [x] Corrections from the RTDE records: in all 27 successes the arm
      carried the cube 30.0-30.1 mm in y and lifted it 50.0-50.1 mm
      (`lift_m`, 35-41 mm, starts from a point on the descent and reads
      low), so the spread of the cube distance (CV 6.2 % Opus, 10.4 %
      Sonnet) is camera measurement and the cube shifting in the
      fingers, not the models' moves
- [x] No trial used `plan_grasp`: the Hand-E approach depth against
      Contact-GraspNet's Franka convention stays unmeasured (spec 7.2)
- [x] Evidence for the public repository: the operator at the edges of
      the ceiling views pixelated, GPU host address removed from the
      logs (`verify_capx_c3.py` now does it itself), RealSense step
      frames packed into `seen_realsense.mp4` (676 to 113 MB);
      originals in `/workspace/Archive/LerobotUR7eAgent_C3_originals_2026-12-18/`
- [x] Docs (user request 2026-12-18): README hero (C3 trial 7), C3
      results section, spec C3 record, verification README row
- [x] PR #62 for `feat/capx-c3`, merge to main (user request 2026-12-18)

## Task 29 — CaP-X C3 on Haiku 5.5 (2026-12-18, user request)

Same conditions as the final-note Opus 5.5 and Sonnet 5.5 series (final
notes, RealSense + 480 px top_mid, +y / -y alternating, 30 calls, 900 s).

- [x] Haiku 5.5 list prices in `claude_test/verify_capx_c1.py`
- [x] `claude_test/place_cube.py`: cube back at the Opus start position
      (0.528, -0.186); it drifted to y -0.230 and the box ends at -0.25
- [x] 10 trials into `2026-12-18_capx_C3_pick_haiku/`, stops released
      automatically
- [x] Results against Opus 5.5 and Sonnet 5.5, failures by cause
- [x] Photos checked and redacted (see `redact_c3_evidence.py`),
      documents, PR
- [x] Result: 1/10 on both stages (trial 9), $0.14 for the series. The
      first pass grasped and carried the cube 30 mm in 10/10; nine had no
      2 s hold, trial 7 went -y for +y, seven repeated the motion without
      looking (protective stops in 1, 3, 4 and 6)
- [x] First real use of the automatic recovery: 4 of 4 worked
- [x] Correction to Task 28: `plan_grasp` is not unused any more. Haiku
      called it in trials 4, 7 and 9 and took the finger direction from it
      in trial 9
- [x] Trial 9 looked at again: the cube stood at 2 deg and the planner's
      10 deg turned it, so `plan_grasp` did not help; the trial passed
      because it held the cube (documents corrected)

## Task 30 — Switch Contact-GraspNet off (2026-12-18, user request)

Issue #64. Applied after the Haiku series so the three models were
compared on the same prompt.

- [x] `ur7e_capx` policy: `plan_grasp` out of the system prompt and the
      code namespace (`remove_plan_grasp`; the plugin under `external/`
      is unmodified and a changed plugin prompt raises an error),
      `CAPX_GRASPNET_URL` off
- [x] Model notes, `perception/setup.sh`, `start_servers.sh`, C1 and C3
      scripts: lines commented out, marked `GraspNet off`
- [x] B3 scripts and `perception/graspnet/` kept as records
- [x] C3 on the robot with the changed prompt: Sonnet 5.5 2/2 PASS
      (+29.9 and -30.3 mm), no `plan_grasp` in the transcripts
- [x] PR #66 (merge approved by the user, 2026-12-18)
- [x] Second reason written down (user question): GraspNet plans for the
      Franka's 80 mm opening, the Hand-E opens 50 mm, and `plan_grasp`
      returns no width

## Task 31 — Close finished issues (2026-12-20, user request)

Issue #67.

User request: close the issues whose work is done, and #42 (the D435i
stand was installed and checked on 2026-12-16, Task 19).
- [x] #3, #13, #35, #36, #57: checkboxes ticked to match the merged
      work, closed as completed with the PRs and results
- [x] #42: closed as completed; the separate board depth check at
      0.5-0.71 m after installation stays unticked (the C2 position check
      and the y-edge mat depth cover those distances), and the stand's
      push, 1 h hold and temperature checks were not done
- [x] #33 (Kinex), #34 (Robota-RSI): closed as not planned, no direction
      chosen; the Robota-RSI code re-check is dropped with #34
- [x] Task 18 boxes ticked: stand installed, still frame checked
- [ ] Left open: #47 (Hand-E payload, needs the operator at the pendant)

## Task 32 — CaP-X: move the brown glass bottle between mounts (2026-12-21, user request)

Issue #68.

User request: with `capx`, pick the brown glass bottle out of one mount
(`docs/objects/reagent_bottle_tile_L1_v1_tile.stl`) and put it into the
other; 10 trials on Opus 5.5 and 10 on Sonnet 5.5. Plan proposed to the
user 2026-12-21; the items below wait for the user's confirmation.

- [x] Pre-check without motion: mount 90 x 90 x 29 mm, pocket 25 mm deep,
      narrowest diameter 57 mm, funnel to 67 mm at the top; the Hand-E
      opens 50 mm, so the bottle must be taken by the neck or cap.
      Snapshot `2026-12-21_capx_bottle_scene/`: bottle mount near
      (0.49, -0.13), empty mount near (0.50, -0.24), at the CaP-X box
      edge (y >= -0.25); robot in normal mode
- [x] User decisions: mount positions (move +y about 6 cm, or widen the
      box), instruction with or without the pocket geometry, bottle
      dimensions, pilot and success criteria
- [x] Measure the bottle (neck/cap width, height, seated top height)
- [x] `claude_test/verify_capx_bottle.py` on top of `verify_capx_c3.py`
      (same cameras, 30 calls, 900 s, automatic stop release); A->B and
      B->A alternating; stages pick (TCP rose >= 40 mm with the bottle
      held, bottle left its mount) and place (top centre within 8 mm of
      the target mount centre, top height within 10 mm of seated)
- [x] Sonnet pilot, 2 trials (not counted)
- [x] Opus 5.5 10 trials into `2026-12-21_capx_bottle_opus/`
- [x] Sonnet 5.5 10 trials into `2026-12-21_capx_bottle_sonnet/`
- [x] Comparison, photos checked, docs, PR (mount STL/STEP included): PR #69
- [x] User decisions 2026-12-21: mounts stay where they are (fixed);
      instruction states the goal only (no pocket geometry); bottle is
      the 100 mL brown wide-mouth reagent bottle BT1040-100 (navimro
      K11660636): 55 x 112 mm, neck 35 mm inner diameter, glass lid
      (page gives no neck outer diameter, lid size or weight)
- [x] Revised plan proposed 2026-12-21 (neck grasp, no gripper opening
      while the bottle is in the air, box edge check); waits for the
      user's answers on the lid, the neck width and the pilot
- [x] User answers 2026-12-21: no glass lid, only the bottle is moved;
      mount geometry from `docs/objects/reagent_bottle_tile_L1_v1_tile`
      (STEP: 20 mm through-hole, four 8 mm screw holes, curved pocket
      wall); neck width not given, measured with the camera; plan,
      Sonnet pilot and the no-open-in-the-air rule approved
- [x] Pre-check on the robot (one slow move aside and home,
      `2026-12-21_capx_bottle_precheck/`): mount A at (0.490, -0.075), not
      -0.13 (at home the arm only overlaps it in the image); mount B at
      (0.497, -0.252), about 2 mm past the TCP box edge y -0.25; bottle
      top seated at z 0.0857 (about 94 mm without the lid), neck 36-40 mm,
      body 52-56 mm; at home the fingers hide the neck
- [x] `claude_test/verify_capx_bottle.py` written (measure and trial
      modes, glass release rule, own stop unlock); scoring helpers checked
      offline with synthetic samples; ruff clean; claude_test README row
- [x] User decision: mount B centre past the box edge (widen y_low or
      keep -0.25)
- [x] The operator moved the mounts (2026-12-21) instead of widening the
      box: they now touch along y, A (bottle) at (0.484, -0.065), B at
      (0.488, -0.155), 90.9 mm apart; seated top z 0.0907; both well
      inside the box (`2026-12-21_capx_bottle_precheck_moved/`); the box
      stays -0.25..0.05
- [x] Mount references in `verify_capx_bottle.py` updated to the new
      layout (A (0.4843, -0.0645), B (0.4879, -0.1554), seated top z
      0.0907); ruff check and format clean
- [x] Video of every trial (user request 2026-12-21): `motion.mp4`
      (three ceiling cameras, from before the CLI to after the arm is
      cleared) is recorded per trial; the RealSense frames the LLM saw
      are joined into `seen_realsense.mp4` per trial after each series
- [x] Sonnet pilot, 2 trials, into `2026-12-21_capx_bottle_pilot/`
      (started 2026-12-21 06:06)
- [x] Pilot result: 0/2 on both stages, a protective stop in both and
      GIVE_UP after 7 and 8 calls ($0.25, $0.31). Same cause twice: at
      CaP-X home the fingers hide the bottle neck in A from the RealSense,
      so the model centred on the visible body and aimed the TCP at y
      -0.053 / -0.055 for a neck centred at -0.064; the fingers close
      along base y, so the -y finger came down on the 40 mm rim. It also
      aimed the fingertips at z 0.062-0.066, on the shoulder (49 mm),
      below the neck (0.077-0.090). The bottle stayed in A (within 1.3
      mm); the stop unlock and lift in `clear_arm` worked both times
- [x] User decision after the pilot: run the series unchanged, or add a
      note on the occlusion at home to the `ur7e_capx` embodiment notes
- [x] User decision 2026-12-21: option 1. `ur7e_capx` notes (system
      prompt, not the instruction): with the arm at home the gripper hides
      what stands just beyond it (in a check the top 15 mm of the bottle
      7 cm beyond the home TCP); move the TCP aside, e.g. (0.60, -0.02,
      0.20), and segment in the next turn. Constants
      `home_hidden_top_mm`, `home_hidden_beyond_cm`, `look_aside_tcp_m`;
      test `test_look_aside_pose_is_named_and_inside_the_box`; the
      sentence avoids "At home the" (`test_tool_agent_sentences_are_
      replaced`); ruff clean, 51 passed
- [x] Sonnet pilot 2, 2 trials, into `2026-12-21_capx_bottle_pilot2/`
- [x] Pilot 2 result: 0/2 on both stages, a protective stop in both,
      GIVE_UP after 8 and 7 calls ($0.26, $0.22; 72 and 81 s). The new
      note worked: both trials moved the TCP to (0.60, -0.02, 0.20) first
      and segmented from there. The centre was still wrong: trial 1 aimed
      at the median of the side points (y -0.077, 13 mm toward the
      camera), trial 2 computed the top-band midpoint -0.0656 (right) but
      aimed at -0.058. All four pilot stops came at TCP z 0.079-0.080
      (fingertips 0.099-0.100, the rim; the top band reads 0.0906, the
      highest points 0.097): a finger lands on the rim whenever the aim is
      off by more than about 4.7 mm along base y (49.4 mm open, 40 mm
      neck). Bottle still in A each time; videos joined
- [x] User decision after pilot 2: Opus pilot first (user 2026-12-21)
- [x] Opus 5.5 pilot, 2 trials, current notes, into
      `2026-12-21_capx_bottle_pilot_opus/`
- [x] Opus pilot result: 2/2 on both stages, no protective stop, the
      model opened the gripper itself both times. Trial 1 A->B: lift 80
      mm, bottle 6.6 mm from the B reference, height +1.1 mm, 7 calls,
      $0.49, 82 s; trial 2 B->A: lift 68 mm, 4.5 mm, -2.0 mm, 9 calls,
      $0.71, 117 s. top_left read errors in trial 2, the reader recovered
      (motion.mp4 1014 and 1376 frames); videos joined
- [x] Mount B reference moved to (0.4880, -0.1617) from the TCP where the
      closed fingers centred the bottle in B (-0.1612 grasp, -0.1623
      place); the empty-face value -0.1554 was 6-7 mm toward +y; ruff
      clean. The pilot trials pass under both references
- [x] User decision: notes for the main series (current notes for both
      models, or add the round-object note first)
- [x] User decision 2026-12-21: current notes for both models; Opus 5.5
      10 trials, then Sonnet 5.5 10 trials
- [x] Opus 5.5 10 trials into `2026-12-21_capx_bottle_opus/`
- [x] Sonnet 5.5 10 trials into `2026-12-21_capx_bottle_sonnet/` (started
      only after the Opus run ends with the arm home and the bottle
      seated)
- [x] Opus series stopped after trial 2 (both PASS: A->B lift 105 mm,
      4.2 mm, 11 calls, $0.80, 109 s; B->A lift 85 mm, 9.9 mm, 7 calls,
      $0.46, 80 s): before trial 3 the bottle stood seated in A (photo)
      but read 10.0 mm from A's reference. The loose mounts drift once a
      bottle is lifted out (1 mm play): from the Opus pilot on, B's empty
      face moved from y -0.154 to -0.162/-0.165 and the bottle top in A
      from -0.064 to -0.055, the touching mounts now about 2 cm apart
- [x] `where_is`: the nearest mount reference within 25 mm, seated by the
      top height within 10 mm; checked offline on the trial 3 reading
      (A), drifted B (B), on the rim, between the mounts, fallen (None);
      ruff clean. The plan's 10 mm xy limit becomes 25 mm (stated in the
      report); earlier results do not change
- [x] User decision: re-fix the mounts, or continue with them loose
- [x] User decision 2026-12-21: keep the mounts loose ("zero-shot") and
      stop once a mount leaves the safe space
- [x] `verify_capx_bottle.py`: each aside measurement moves the mount
      references (seated bottle top for its mount, empty top face for the
      other; with the bottle in B, A's face is hidden and keeps its last
      reference), saved per series in `mounts.json` (`--mounts-from` seeds
      the next series); a mount centre outside the TCP box stops the
      series. Replayed offline on the 8 recorded Opus scenes: no false
      stop, trial 3 reads A, a mount past y -0.25 stops; ruff clean
- [x] Opus series resumed from trial 3 (8 trials); stopped after trial 4
- [x] Opus trial 3 A->B PASS (lift 120 mm, 2.0 mm, 5 calls, $0.32, 77
      s). Trial 4 B->A: pick PASS (lift 88 mm), place FAIL: the model put
      the empty mount A's hole at y -0.078 (A at -0.061..-0.065), the
      bottle met the funnel, protective stop, GIVE_UP (11 calls, $0.87,
      130 s)
- [x] Safety defect found in trial 4: after the stop the Hand-E read raw
      45 (the 40 mm neck) without its object flag, so `clear_arm` lifted
      the arm and went home, and the aside measurement moved it again,
      with the bottle held by friction (seen in after_top_mid.jpg: the
      bottle hangs from the gripper at home, about 9 cm above the mat).
      The series stopped (bottle in no mount). User notified; arm left
      still at home, gripper not opened
- [x] Fix: raw position between 10 (open reads 3) and 200 (closed on
      nothing) counts as holding, for the release rule and
      `released_by_model`; ruff clean. Not yet run on the robot
- [x] Operator holds the bottle, then the gripper is opened and the
      bottle set back in a mount; Opus series resumes from trial 5
- [x] 2026-12-22: operator slid the bottle out and set it in mount A;
      the empty gripper read raw 45, opened to raw 3 at home. The
      skipped trial05 measurement (taken with the bottle in the
      gripper) moved to /workspace/Archive. Resumed with
      `--series _opus --first 5 --trials 6`; output goes to
      `docs/verification/2026-12-22_capx_bottle_opus/` (the folder is
      dated by run day), starting from the default mount references
- [x] First robot run of the holding check (raw 10..200 counts as
      holding) during Opus trials 5-10: trial 5 (raw 46, at grasp
      height) opened, lifted and went home; trial 8 (raw 39, flag off,
      TCP z 0.088 over A's edge) set held_in_air, stopped the series
      and moved nothing
- [x] Merge the 12-21 (trials 1-4) and 12-22 (trials 5-10) Opus results:
      Opus 10 trials, pick 6/10 (1, 2, 3, 4, 6, 8), place 4/10
      (1, 2, 3, 6). Pick failures: 5 (aimed at the body), 7, 9, 10
      (rim, B riding on A). Place failures: 4 and 8 (A's hole placed
      2-2.6 cm toward B)
- [x] Opus trials 5-8 (2026-12-22 folder): 5 A->B pick FAIL (aimed at
      the 52-56 mm body below the neck, protective stop at TCP z
      0.0465, gave up, $0.48); 6 A->B PASS (lift 122 mm, 7.0 mm off,
      $0.31, 66 s); 7 B->A pick FAIL (protective stop at TCP z 0.079,
      aim 2.4 mm off, bottle 3.5 mm high, $0.55); 8 B->A pick PASS
      (72 mm), place FAIL (A's hole put at y -0.082, A at about
      -0.056; same error as trial 4), bottle held in the air, $1.22.
      Operator moved the bottle to B; empty gripper opened, arm lifted
      straight up and sent home
- [x] Opus trials 9-10 (`--first 9 --trials 2`): 9 B->A pick FAIL
      (protective stop at TCP z 0.0795 above B, aim 0.7 mm from the
      measured top centre, gave up, $0.34, 65 s); 10 B->A protective
      stop at TCP z 0.0796 above B, aim 0.4 mm off, gave up, $0.50,
      211 s). The fingertips stop at about z 0.0995, the rim top.
      Trials 2 and 4 grasped in B with aims 5.8 mm and 0.8 mm from
      the measured centre, so the aim alone does not explain it. The
      RealSense frames show why: B slid from y -0.165 (trial 4) to
      -0.137 and now covers the near half of A's hole (centres 81 mm
      apart, mounts 90 mm wide), so B rides on A's edge and the bottle
      in B leans
- [x] Operator decides whether to reset the mounts (flat, touching)
      before the Sonnet series; B currently overlaps A's edge. Decision:
      keep the scene as it is (zero-shot test)
- [x] Sonnet 5.5 10 trials into `2026-12-22_capx_bottle_sonnet/`
      (`--series _sonnet --trials 10 --mounts-from
      docs/verification/2026-12-22_capx_bottle_opus/mounts.json`),
      bottle starts in B, B overlapping A's edge
- [x] Sonnet trial 1 B->A: pick PASS (first Sonnet grasp in this task,
      lift 60 mm), place FAIL: A's hole put at y -0.075 (A at about
      -0.056), protective stop at TCP (0.481, -0.075, 0.084), bottle
      held in the air (raw 39); holding check stopped the series and
      moved nothing. 12 turns, $0.57, 172 s
- [x] Operator takes the bottle and seats it; Sonnet resumes at trial 2
      (bottle set in B; empty gripper opened, arm lifted straight up and
      sent home)
- [x] First resume at trial 2 skipped: the bottle (top z 0.0907,
      seated) stood 35 mm from B's reference. An aside measurement
      (`2026-12-22_capx_bottle_sonnet_reset/`) showed both mounts moved
      about 33 mm toward -y (moved by the operator while seating the
      bottle; orange top faces span y -0.223..-0.048,
      175 mm, as before). Correction: B was not riding on A; the half
      hidden hole of A is the slanted view, also seen in trial 2 on
      12-21. References reseeded in the Sonnet mounts.json (A 0.472,
      -0.093; B 0.470, -0.1708), old file and skipped trial02 moved to
      /workspace/Archive
- [x] Sonnet trials 2-10 (`--series _sonnet --first 2 --trials 9`)
      - trial 2 B->A pick FAIL: protective stop at TCP (0.472, -0.171,
        0.0794), gripper open, aim 0.6 mm from the measured top centre
        (fourth rim stop in B at TCP z 0.079-0.080); 9 turns, $0.46,
        131 s
      - trial 3 B->A pick FAIL: same stop at TCP (0.473, -0.171,
        0.0793), aim 0.4 mm off; 6 turns, $0.20, 69 s
      - trial 4 B->A pick FAIL: same stop at TCP (0.473, -0.172,
        0.0787); 10 turns, $0.41, 98 s
      - trial 5 B->A pick FAIL: same stop at TCP (0.474, -0.170,
        0.0795); 9 turns, $0.41, 154 s
      - trial 6 B->A pick PASS (lift 100 mm), place FAIL: aimed A's
        hole at y -0.076 (A about -0.093), protective stop at TCP
        (0.474, -0.076, 0.076); Sonnet replied FINISH without checking
        for the stop ("reported done"); bottle held in the air (raw
        39), holding check stopped the series and moved nothing.
        11 turns, $0.50, 160 s
- [x] Operator takes the bottle and seats it; Sonnet resumes at trial 7
      (bottle in B; empty gripper opened, arm lifted and sent home;
      aside measurement `2026-12-22_capx_bottle_sonnet_reset2/`: top
      faces y -0.224..-0.047, mounts unmoved, bottle 3.6 mm from B's
      reference, so the references were kept)
- [x] Sonnet trials 7-10 (`--series _sonnet --first 7 --trials 4`)
      - trial 7 B->A ERRORED, not a model result: after turn 7 (still
        measuring; the arm had only moved up 5 cm, gripper open) the
        CLI lost the robot: "cannot open the RTDE control interface on
        192.168.1.238 ... 30004" (connect timed out). Bottle still in
        B; the script's home move and trial 8 ran normally after it.
        7 turns, $0.53, 345 s. Counted as errored, not as a pick or
        place failure
      - trial 8 B->A pick FAIL (from the episode log
        /tmp/ur7e_capx_bottle_logs/trial08_012838/): protective stop
        above B with the gripper open (obs gripper=100), GIVE_UP. The
        cleanup released the stop and lifted to z 0.15, then
        `go_home` crashed: Hand-E answered 'STA ?' while reading STA
        (GripperError E300). The script hung in its cleanup and was
        stopped; no summary.json for trial 8. The gripper read normally
        on the next try (raw 3); arm sent home along z 0.15
- [x] Sonnet trials 9-11 (`--first 9 --trials 3`); trial 11 replaces
      the errored trial 7 so that 10 trials have a model result
      - trial 9 B->A PASS (first full Sonnet success): lift 95 mm,
        seated in A 11.1 mm from A's reference (the reference from the
        orange top-face edge was about 1 cm off; A's centre is nearer
        y -0.082), no stop; 7 turns, $0.27, 94 s
      - trial 10 A->B pick FAIL: protective stop above A at TCP
        (0.4775, -0.0698, 0.0797), aim 12.9 mm toward +y of the
        measured bottle (y -0.0827); 11 turns, $0.44, 114 s
      - trial 11 A->B PASS: lift 100 mm, seated in B 5.1 mm from B's
        reference, no stop; 8 turns, $0.30, 99 s
      - Sonnet total over the 10 trials with a model result (1-6, 8-11;
        7 errored on the RTDE connection): pick 4/10 (1, 6, 9, 11),
        place 2/10 (9, 11). The script's own count (10, pick 4, place
        2) includes the errored trial 7 and lacks trial 8, whose
        summary was lost in the crash; the totals happen to match
- [x] Post-series: build seen_realsense.mp4 per trial; review every
      photo for people and screens and redact (redact_c3_evidence.py),
      originals to /workspace/Archive; fill the README rows for the
      12-22 Opus and Sonnet folders; commit the holding check (now run
      on the robot); push and open the PR
      - 20 seen_realsense.mp4 packed at 10 fps (frame counts match);
        redact_c3_evidence.py extended to lift_frame.jpg and bare
        top_*.jpg: 188 stills, 27 videos pixelated, 6508 step frames
        archived (/workspace/Archive/LerobotUR7eAgent_bottle_evidence_2026-12-22,
        645 MB); evidence 105 MB
      - check_people_c3.py: 8294 hits, all objects (orange brackets,
        cables, box, the arm in poses C3 never used, the mounts); the
        RealSense videos show no people; no GPU host, key or email in
        the evidence
      - README rows corrected against results.json: the stops above B
        had the TCP 0.4-2.7 mm (Opus) and within 1.6 mm (Sonnet) from
        the measured top centre along y (issue comment said 2.4)
      - Commits d563d4f (drift references, holding check), b6e01ae
        (redaction); ruff clean, 51 package tests passed
- [x] Branch pushed, PR #69 opened (commits 685bec3, bdc5bd8, d563d4f,
      b6e01ae, 1df5217 and this ToDo record). Open, not fixed: a
      Hand-E read error in the cleanup (`STA ?`) is unhandled and hung
      the script (failed safe; Sonnet trial 8); the stop at TCP z
      ~0.079 above B is unexplained
- [ ] Merge PR #69 after the user's review
- [x] User request 2026-12-22: look into the unexplained stop above B
      (offline first, no robot). `claude_test/analyse_capx_bottle_grasps.py`
      over all Task 32 trials, TCP y at the first descent's low point
      minus the measured top centre (arm aside, before the trial):
      - A: grasps -2.2..+0.7 mm; failures 6.6-12.9 mm off (and Opus 5,
        the body grasp)
      - B: all 7 rim stops -2.7..+0.6 mm; 6 of 7 grasps -3.6..-9.4 mm
        (Opus 4 grasped at +0.8 mm, lower, at z 0.037)
      - Sonnet 2-6, one untouched bottle in B: -0.7, -0.5, -1.7, +0.6
        stop, -3.6 grasp
      - fingertips stop at z ~0.088, 4-7 mm below the rim top
      - the bottle can lean in its pocket (body 52-56 mm in a 57 mm,
        25 mm deep pocket, 94 mm tall: top up to about +-9 mm); placed
        bottles ended 0-9 mm toward +y of the release TCP
      Finding: at B the rim stands about 4 mm or more toward -y (the
      camera) of the measured top centre, and the clearance per side is
      only about 3-4 mm, so aiming at the measured centre fails there.
      Not yet separated: a lean toward -y of the bottle in B, or a
      position-dependent bias of the top-band estimate (B is nearer the
      camera). Needs a robot check to settle
- [ ] Robot check (operator present, after the user agrees): with the
      bottle seated in B and then in A, slow open-gripper descents at
      y offsets 0, -2, -4, -6, -8 mm from the measured top centre, plus
      a side photo of the lean
      - User agreed 2026-12-22. `claude_test/probe_capx_bottle_rim.py`:
        open gripper only, 10 mm/s, stop at the first force rise (2x
        the open-air peak, at least 6 N), 2 mm steps out from a guess,
        each side ends at its first contact (at most 3 in a row before
        a clear one)
      - Setups: (1) B as Sonnet trial 11 left it, guess -5; (2) B after
        the operator stands the bottle straight; (3) A, straight
        - lean-dependent if (1) and (2) differ, position-dependent if
        (2) and (3) differ
      - (1) done 2026-12-22, `2026-12-22_capx_bottle_rim_probe/b_as_left/`:
        measured top centre (0.4756, -0.1686), top z 0.0908; open air
        peak 0.83 N (threshold 6 N); contact at -3 mm (fingertips z
        0.0925, 6.4 N) and -13 mm (0.0921, 6.35 N); clear at -5, -7,
        -9, -11 mm. Window centre -8 mm from the measured top centre.
        Bottle after (0.4756, -0.1683): the contacts did not move it
      - (2) done: the user stood the bottle straight in B and moved the
        mount slightly (the probe measures afresh). Measured top centre
        (0.4709, -0.1707), top z 0.0831; contacts at -10, -8, -6, -4,
        -2 and +8 mm (fingertips z ~0.0923), clear at 0..+6 mm: window
        centre +3 mm. Bottle after (0.4713, -0.1707)
      - Repeat measurement of the untouched straight bottle
        (`claude_test/repeat_capx_bottle_measure.py`, 8 frames, arm
        aside): centre range 0.5 x 0.9 mm, top z 0.0811 +- 0.6 mm,
        while the fingers met the rim at 0.092: a bias per seating, not
        frame noise
      - Depth slice (`claude_test/plot_capx_bottle_depth_slice.py`,
        `depth_slice_b_as_left_vs_b_straight.jpg`): the camera sees the
        near outer wall and, through the mouth, the far wall; the rim
        reads 0.097 (leaning) or ~0.08 m (straight), so the top band and
        its centre move with the seating
      - Finding: the stops above B come from the depth of the amber
        glass mouth. The top-band centre was off by -8 to +3 mm with the
        same mount, while the open fingers leave 3-5 mm a side. Not a
        fixed offset, so a fixed correction in the notes would not fix
        it
      - (3) done 2026-12-22 03:10 (run by the issue #71 session, old
        depth settings, `a_straight/`): measured top centre (0.4653,
        -0.0736), top z 0.0862; contacts at +4 and -8 mm (fingertips z
        ~0.092), clear at -6..+2 mm (a 4.7 N touch at -6): window
        centre -2 mm. Bottle after (0.4659, -0.0752)
      - Result over the three setups: window centre minus the measured
        top centre = -8 mm (B, leaning), +3 mm (B, straight), -2 mm (A,
        straight). The depth error of the glass mouth changes with the
        seating and is largest in B; aiming at the measured centre
        works in A, fails in B
- [x] User request 2026-12-22: merge the README docs into main first
      (Task 33 files; probe sentences updated with setups (2) and (3)),
      then continue; the Task 34 code stays out of the merge
      - (2) done 2026-12-22 after the operator said the bottle stood in B
        (`b_straight/`, camera hardware-reset first, old settings):
        measured top centre (0.4756, -0.1689), top z 0.0905; contact at
        -3 mm (6.83 N) and -13 mm (6.25 N), clear at -5..-11 mm; window
        centre -8 mm, the same as (1). The operator may not have moved
        the bottle, so (1) vs (2) does not settle the lean question


## Task 33 — Bottle task in the docs, README hero (2026-12-22, user request, issue #70)

User requests: replace the README video (C3 cube GIF, Opus trial 7) with a
successful Opus 5.5 bottle move; Task 32 (bottle between mounts) is in the
docs only as rows of `docs/verification/README.md` and
`claude_test/README.md`, missing from the root README, the CaP-X spec and
the package README.

- [x] User decision 2026-12-22: plan confirmed; goes into PR #69 (the
      bottle task's own PR, trial 3 files live there), no separate branch

- [x] Root README: Phase 4 row of the Results table, a new results
      section after C3 (task, success stages, Opus and Sonnet tables:
      pick 6/10 and place 4/10 vs 4/10 and 2/10, cost, time, calls;
      failure classes: rim stops above B, A's hole placed 2-2.6 cm off,
      body grasp; loose mounts, holding check, the rim-probe finding so
      far), What we learned
- [x] `docs/UR7e_CaPX_개발사양서.md`: track C item for the bottle (5.4),
      run record, date line, open risks (7.2/7.3); every number checked
      against results.json / summary.json
- [x] `packages/inspect_robots_ur7e_capx/README.md`: the look-aside note
      (`home_hidden_*`, `look_aside_tcp_m`)

- [x] Pick the trial: Opus series trial 3 A->B (2026-12-21 folder; lift
      120 mm, seated in B 2.0 mm from its reference, 5 calls, $0.32,
      77 s), the cleanest of the six Opus passes (pilot 1-2, series 1,
      2, 3, 6); look at its frames first
- [x] `claude_test/make_bottle_readme_gif.py` after `make_c3_readme_gif.py`
      (RealSense step frames from `seen_realsense.mp4`, LLM pauses cut,
      caption, last still with the start outlined); no robot
- [x] README: new hero GIF and caption with the honest series result
      (Opus 10 trials: pick 6/10, place 4/10, loose mounts); the cube
      GIF moves down into the C3 section instead of being dropped
- [x] Look at every GIF frame (no people, screens); claude_test README
      row; ruff
- [x] Commit on `test/capx-bottle-mount`, push, update PR #69 (d279434)
- [x] Done 2026-12-22: GIF 107 frames, 21.4 s, 2.9 MB, every frame
      checked (arm, mounts, bottle only); README hero, Results row, new
      "Bottle" section and a What-we-learned bullet; spec C4 row, C4
      records, 3.5 note, 7.1-7.3 (backup in /workspace/Archive); package
      README note; numbers checked against summary.json (one wrong
      claim fixed before saving: Sonnet 6 missed A away from B, not
      toward it); ruff clean on the script
- [x] Commit held until the rim probe (Task 32) finishes: the README and
      spec cite its result and the probe files are not committed yet (d279434)

## Task 34 — RealSense depth settings and an Opus bottle re-run (2026-12-22, user request, issue #71)

User request: apply all three no-cost D435i improvements and run the Opus
bottle task to see whether it really improves. Camera: D435i, FW
5.15.1.55, USB 3.2, pyrealsense2 2.56.5, auto-calibration supported;
today depth runs at the color size (640x480), preset Custom, no filters.

- [x] User decisions 2026-12-22: plan confirmed; Opus 2-trial pilot,
      then 10 trials; write the on-chip calibration / tare to the camera
      only if the health number improves (current table saved first);
      finish the Task 32 rim probe setups (2) and (3) with the old
      settings first, as the baseline

- [x] `realsense.py`: separate depth profile (848x480 depth, color
      unchanged at 640x480, aligned to color), visual preset option
      (High Accuracy; Medium Density as fallback if the glass bottle
      loses its top points), temporal filter in the read loop (no
      persistence fill, so the moved arm leaves no ghost); after a
      settle wait for enough new frames for the filter to converge.
      Old behaviour kept selectable (`-E` parameters) for the A/B;
      unit tests; ruff
- [ ] On-chip calibration: save the current calibration table first
      (restorable), run on-chip self-calibration (health check) and tare
      against the ChArUco board facing the camera (PnP distance with the
      263/266 print scale as ground truth); write to the camera only if
      the health number improves. Note: the A2 bias -1.67 % used the old
      board scale; recompute it with 37.57 mm squares first
- [ ] Static before/after, no motion, same scene, both settings:
      mat plane noise and fill rate, board depth vs PnP, bottle top
      centre and its repeatability (20 reads), points on the neck;
      at B against the rim-probe window centre (-8 mm from the old
      measured centre, Task 32 robot check (1))
- [ ] Opus 5.5 bottle series with the new settings,
      `verify_capx_bottle.py` unchanged otherwise (same notes,
      instruction, scoring, 30 calls / 900 s), into
      `docs/verification/<date>_capx_bottle_opus_depth/`; compare with
      the Opus series (pick 6/10, place 4/10)
- [ ] Evidence redacted and checked, verification README rows, report;
      new defaults only if the run shows an improvement; PR
- [x] Code done 2026-12-22: `RealSenseCamera(depth_width, depth_height,
      preset, temporal)` (defaults = old behaviour), `settings`,
      `converge_frames` (5 with the filter), `wait_frames`; `ur7e_capx`
      `-E realsense_depth_width/height/preset/temporal`, the observation
      after a settle waits `converge_frames`; `verify_capx_bottle.py
      --depth old|new --reset-camera` (CLI and own measurements alike,
      `depth_profile` in summary.json); `tests/test_realsense.py` (6):
      57 passed, ruff clean. Old files in /workspace/Archive
- [x] Camera smoke test (no motion): both profiles 30 fps, 640x480
      aligned; valid depth old 0.906, new 0.713 (High Accuracy drops
      uncertain pixels). The preset reads back Custom even after High
      Accuracy was set, so an 'old' run after a 'new' one starts with a
      hardware reset (power-on state checked: preset 0, laser 150)
- [x] A2 bias recomputed with the 37.57 mm squares: PnP z 0.3131 m vs
      depth 0.311 m, -0.68 % (not -1.67 %); about 5 mm at 0.7 m
- [x] `claude_test/compare_realsense_depth.py` (static A/B on one scene,
      one move aside); ruff clean
- [x] Static A/B on the bottle in B (probe window centre, true neck
      centre about y -0.1769): `2026-12-22_capx_depth_compare/
      b_straight_old_new/` and `b_profiles/` (20 reads per profile):
      | profile | y err | top z | bottle fill | mat rms |
      old 640 device preset   +7.4 mm 0.0910 0.99 1.96 mm
      848 only                +5.3    0.0918 0.99 2.05
      848 + temporal          +6.6    0.0917 0.99 1.39
      848 + Default + temp.   +6.2    0.0917 0.99 1.39
      High Accuracy 640       -1.8    0.0790 0.76 1.47
      848 + HA + temporal     -3.2    0.0836 0.68 1.13
      848 + Medium Density+t. +0.2    0.0900 0.95 1.28
      The preset moves the centre (the default preset fills in glass
      edges); High Accuracy drops the thin rim and reads the top 7-12 mm
      low. Plan's fallback taken: "new" = 848x480 + Medium Density +
      temporal (`verify_capx_bottle.py`); one scene so far
- [ ] Operator: bottle to A; rim probe setup (3) with the old settings,
      then the same profile A/B in A

