# inspect_robots_ur7e

[Inspect Robots](https://pypi.org/project/inspect-robots/) 1.0.0 plugin
that lets an LLM agent drive the real UR7e. It registers:

| Entry point | Name | What |
|---|---|---|
| `inspect_robots.embodiments` | `ur7e` | Embodiment wrapping LeRobot's `ur7e_follower` |
| `inspect_robots.policies` | `ur7e_agent` | The stock `agent` policy plus the workspace pre-check, `max_speed_frac` 0.09 by default |

## Run

```bash
inspect-robots run --instruction "joint 1을 +10 degree 돌려라" \
  --policy ur7e_agent \
  -P model=anthropic/claude-sonnet-5-5 -P wire=messages -P images=on_demand \
  --embodiment ur7e
```

- Run from the repository root: the CLI reads `ANTHROPIC_API_KEY` from
  `./.env`.
- `-P wire=messages` selects Anthropic's native Messages API; without
  it the agent uses the OpenAI-compatible endpoint.
- The CLI asks the operator to press Enter before the robot moves home,
  and for a verdict at the end. Logs go to `./logs/`; read the agent's
  reasoning with `inspect-robots inspect logs/<file>.json --transcript`.
- Embodiment options use `-E key=value`: `ip_address`, `home_deg`
  (`"j1,j2,j3,j4,j5,j6"` in degrees), `range_deg` (default 45),
  `top_left` / `top_right` / `top_mid` (video devices),
  `operator_gate` (default true), `tcp_z_low` (default 0.10 m),
  `auto_recover` (default false), `max_recoveries` (default 0 = no
  limit) and `joint_limits_lower` / `joint_limits_upper` (six
  comma-separated degrees, passed to the follower like LeRobot's
  `--robot.joint_limits_upper`; empty = the follower default).
- Controller stops: the embodiment reports a stop to the agent as a
  `controller:` line under the state (`extra["motion_report"]`). With
  `-E auto_recover=true` the follower unlocks a `PROTECTIVE_STOP` (never
  an emergency or safeguard stop) every time by default and counts the
  unlocks; a positive `max_recoveries` caps them per trial. After any
  release the arm holds where it stopped for the rest of the
  interrupted move, and at the agent's next call (a gap of 1 s or
  more between steps) slews to the new target no faster than the agent
  speed (0.405 deg per tick), because joints the agent does not name
  still hold the pre-stop setpoint.

## How an agent move reaches the robot

```mermaid
%%{init: {"htmlLabels": false, "flowchart": {"htmlLabels": false, "padding": 16, "wrappingWidth": 400}}}%%
flowchart TB
    LLM["LLM: move_joints<br/>(targets, note)"] --> T{"Target inside<br/>declared range?"}
    T -- no --> X1["Tool error to the LLM<br/>(robot at rest)"]
    T -- yes --> W["Linear waypoints,<br/>0.0045 x range per tick"]
    W --> P{"ur7e_agent pre-check:<br/>every waypoint in the<br/>workspace box (FK)?"}
    P -- no --> X2["Tool error to the LLM<br/>(robot at rest)"]
    P -- yes --> G["Guard chain per waypoint:<br/>clamp, delta-limit,<br/>ur7e-workspace"]
    G --> E["Ur7eEmbodiment.step:<br/>send_action, 20 Hz"]
    E --> F["ur7e_follower:<br/>limits, 1 deg per tick,<br/>0.5 s watchdog"]
    F --> R["UR7e"]
```

| Layer (spec 3.5) | Where | Check |
|---|---|---|
| 1 agent | inspect-robots-agent | speed `max_speed_frac` 0.09 of the range per second (8.1 deg/s; `ur7e_agent` default, set after B03), at most 10 s per call, one move per reply |
| 2 Inspect guard | `clamp`, `delta-limit` | action range, 5 % of the range per step |
| 3 embodiment guard | `ur7e_agent` pre-check + `ur7e-workspace` guard | TCP inside the box, elbow and wrists above the table clearance |
| 4 robot class | `ur7e_follower` | joint limits, 1 deg per tick, command-gap watchdog |
| 5 controller | UR controller | protective stop (no safety plane configured on this cell); reported to the agent, optional `auto_recover` unlock, hold then slew after a release |
| 6 operator | readiness gate in `reset` | Enter before moving home, e-stop in reach |

## Declaration

| Item | Value |
|---|---|
| Action | 7 absolute values `joint1..joint6` (deg), `gripper` (0 closed .. 100 open) |
| Range | home +/-45 deg per joint (home = `27.30, -92.27, -72.03, -81.83, 91.21, 2.84`) |
| State | `joint_pos`, the same 7 values |
| Cameras | `top_left`, `top_right`, `top_mid`, 720 x 1280 RGB |
| Control | 20 Hz, self-paced |
| Workspace box | TCP x 0.30..0.85, y -0.15..0.45, z 0.10..0.70 m (base frame, table at z = 0) |

The box uses an analytic UR FK (nominal DH and the 0.18 m TCP offset)
so it can run before the robot is connected; it agrees with the
controller FK within 1.57 mm.

## Install

```bash
uv pip install --python .venv/bin/python -e packages/inspect_robots_ur7e
```

Real-robot verification: `claude_test/verify_agent.py` (B01-B10),
results in `docs/verification/README.md`.
