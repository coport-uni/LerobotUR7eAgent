# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working
with code in this repository.

## Project Overview

LeRobot agent for the Universal Robots UR7e arm, per
`docs/UR7e_LeRobot_agent_개발사양서.md`. LeRobot 0.7.0 is used unmodified
from PyPI; UR7e support is added as plugin packages under `packages/`.

| Path | Role |
|---|---|
| `packages/lerobot_robot_ur7e/` | `ur7e_follower` Robot class (limits, servoJ streaming) |
| `packages/lerobot_teleoperator_ur7e_keyboard/` | `ur7e_keyboard` terminal teleoperator (works over SSH), `ur7e-keys` pipe for `lerobot-record` |
| `packages/inspect_robots_ur7e/` | Inspect Robots `ur7e` embodiment, `ur7e_agent` policy (workspace pre-check) |
| `packages/inspect_robots_ur7e_capx/` | Inspect Robots `ur7e_capx` embodiment (`ur7e` + RealSense, test box), `ur7e_capx` policy, UR7e IK server, eye-to-hand calibration (CaP-X spec track A) |
| `perception/` | GPU-side CaP-X servers (SAM3 17042; Contact-GraspNet 17044 is switched off) run natively with uv on the LAN GPU container (track B) |
| `external/URRobotController/` | Hardware driver submodule (RTDE, gripper, Dashboard) |
| `external/lerobot/` | LeRobot v0.7.0 source, reference only (shallow submodule); the venv uses the unmodified PyPI wheel |
| `external/inspect-robots/` | Inspect Robots v1.0.0 source incl. `plugins/inspect-robots-agent` (0.30.0), reference only (shallow), except `plugins/inspect-robots-capx` (0.4.0), installed editable with `--no-sources` for `ur7e_capx` |
| `external/inspect-robots-so101/` | Inspect Robots SO-101 adapter v0.4.0, the model for `inspect_robots_ur7e`, reference only (shallow) |
| `external/cap-x/` | CaP-X (capgym/cap-x) source for the perception servers, pinned submodule |
| `scripts/camera/` | HikVision RTSP -> v4l2loopback cameras (`top_left/right/mid`) |
| `claude_test/verify_follower.py` | Real-robot checks A01-A09 |
| `claude_test/verify_keyboard_teleop.py`, `verify_record_replay.py` | Real-robot checks A10, A11 |
| `claude_test/verify_agent.py` | Real-robot LLM agent checks B01-B10 (run from the repo root) |
| `claude_test/verify_capx_*.py` | CaP-X checks: A2 RealSense and board depth, A4 motion with the test box, B2 SAM3, C1 moves in the box, C3 pick and move the cube |

Setup: `uv venv --python 3.12 .venv`, `uv pip install -e .` equivalents
for the root dependencies, `external/URRobotController` and every
package under `packages/` (see each package README). Robot at
192.168.1.238; settings and secrets in the gitignored `.env`.

## Environment

This project runs inside a **Docker container** with
[Claude Code](https://claude.ai/code) as the primary development tool.

| Item     | Detail                                |
|----------|---------------------------------------|
| Runtime  | Docker container (`--privileged`)     |
| OS       | Ubuntu 24.04 (Noble)                  |
| Dev tool | Claude Code (CLI / VS Code extension) |

## Verification Photos

Every photo taken during development and verification (camera checks,
before/after frames of hardware runs) is kept on GitHub under
`docs/verification/<date>_<item>/`, where the item is the spec test
number (e.g. `A03`) or a short description. Verification scripts write
their evidence frames there directly, not only to `/tmp` or a
gitignored output folder. Add a row to `docs/verification/README.md`
with what was run and the measured result. The repository is public:
look at every photo before committing it and leave out any that show
people, readable credentials or screens.

## Common Conventions

This project follows the shared CommonClaude ruleset
(<https://github.com/coport-uni/CommonClaude>), vendored as
`CommonCLAUDE.md` and imported below. Rules written in this file take
precedence over it (CommonCLAUDE.md §1 Rule Priority).

@CommonCLAUDE.md

## Automated Enforcement (Hooks)

Configured in `.claude/settings.json`; scripts live in `.claude/hooks/`.

| Hook script                  | Event                   | Behavior |
|------------------------------|-------------------------|----------|
| `pre-write-guard.sh`         | PreToolUse (Write/Edit) | Blocks `debug_*`, `scratch_*`, `tmp_*`, `experiment_*` files in `tests/` |
| `pre-bash-secret-scan.sh`    | PreToolUse (Bash)       | Blocks commands containing secret literals |
| `pre-read-env-guard.sh`      | PreToolUse (Read)       | Blocks reading `.env`, `*.key`, `*.pem` |
| `post-write-lint.sh`         | PostToolUse (Write/Edit)| Runs `ruff check` and `ruff format --check` on `.py` files |
| `post-write-debug-remind.sh` | PostToolUse (Write/Edit)| Reminds to update `claude_test/README.md` |
| Stop prompt hook             | Stop                    | Checks ToDo.md entry, GitHub issue, ruff, claude_test index |

Ruff settings live in `ruff.toml` (80 columns, 4-space indent).
