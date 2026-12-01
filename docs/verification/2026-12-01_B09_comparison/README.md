# B09 comparison: 40 vs 80 LLM calls (2026-12-01)

Task (user): pick up the yellow lamp standing on the table and move it
30 mm to the robot's right (base -y, odd trials) or left (base +y, even
trials), release it, lift away, report `done`. Model
`anthropic/claude-sonnet-5-5`, `ur7e_agent`, `images=on_demand`,
`image_horizon=none`, TCP floor released (`tcp_z_low=0.0`).

Produced by `claude_test/analyze_b09.py` (`comparison.md`,
`comparison.json` hold the full table).

## Series

| Series folder | Calls / steps / timeout | Stop handling | Trials kept |
|---|---|---|---|
| `2026-12-01_B09_agent_pick_place_attempt2_calls40/` | 40 / 4000 / 20 min | none (operator) | 1-2 complete, 3-4 interrupted |
| `2026-12-01_B09_agent_pick_place_attempt3_calls80/` | 80 / 8000 / 40 min | none (operator released the stop) | 1 complete, 2 interrupted (stopped by the user to add recovery) |
| `2026-12-01_B09_agent_pick_place_attempt4_calls80_recover/` | 80 / 8000 / 40 min | `auto_recover`, cap 3 | 1 (4th stop over the cap ended the series) |
| `2026-12-01_B09_agent_pick_place_attempt4_calls80_recover_cont/` | 80 / 8000 / 40 min | `auto_recover`, no limit | 2-3 |

## Results

| Series | Trial | Dir | Outcome | LLM calls | s | Input / cache write / cache read / output tokens | API cost (USD) | Closest xy to lamp (m) | z there (m) | Closest to stem top (m) | Stage reached | Lamp moved (px) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| attempt2_calls40 | trial01 | -y | gave up | 40 | 510.2 | 160 / 56,911 / 1,464,330 / 26,083 | 0.55 | 0.051 (per LLM call) | 0.031 | 0.081 | 0 / 6 | -1.6, 6.4 |
| attempt2_calls40 | trial02 | +y | reported done | 23 | 572.2 | 92 / 68,319 / 908,194 / 42,141 | 0.68 | 0.009 (per LLM call) | 0.098 | 0.020 | 3 / 6 | 4.0, -0.8 |
| attempt2_calls40 | trial03 | -y | interrupted | 2 | 52.5 | 8 / 1,952 / 6,011 / 1,518 | 0.02 | 0.220 (per LLM call) | 0.478 | 0.395 | 0 / 6 | -0.0, 0.0 |
| attempt3_calls80 | trial01 | -y | gave up | 34 | 863.2 | 132 / 97,313 / 1,869,036 / 50,903 | 0.94 | 0.012 (RTDE 50 Hz) | 0.127 | 0.021 | 2 / 6 | 1.2, 6.9 |
| attempt4_calls80_recover | trial01 | -y | gave up | 56 | 1437.9 | 208 / 155,849 / 4,401,825 / 82,524 | 1.66 | 0.001 (RTDE 50 Hz) | 0.247 | 0.005 | 2 / 6 | 0.3, 9.0 |
| attempt4_calls80_recover_cont | trial02 | +y | reported done | 47 | 756.4 | 182 / 97,913 / 2,409,470 / 43,018 | 0.92 | 0.000 (RTDE 50 Hz) | 0.092 | 0.018 | 6 / 6 | 4.2, 15.2 |
| attempt4_calls80_recover_cont | trial03 | -y | gave up | 64 | 1670.9 | 256 / 162,807 / 5,723,289 / 76,019 | 1.74 | 0.016 (RTDE 50 Hz) | 0.253 | 0.024 | 2 / 6 | -0.1, 14.4 |

Protective stops per trial (controller stops / automatic unlocks): 40
calls not counted (no counter then); 80 calls trial 1: 1 / 0 (released on the pendant);
recover trial 1: 4 / 3 (cap 3, the 4th ended the series); cont trial 2:
5 / 5; cont trial 3: 13 / 12 (the last came after the final step).

API cost: `claude-sonnet-5-5` list prices per million tokens, input
$2.00, cache write (5-minute TTL) $2.50, cache read $0.10, output
$10.00. All seven recorded trials together: $6.51. Not included: the
two aborted attempt-1 trials, 40-call trial 4 and 80-call trial 2
(interrupted before the CLI wrote usage).

Stages are counted consecutively from the first:
1 TCP within 5 cm of the lamp axis, 2 within 3 cm and below 0.18 m,
3 gripper closed on the lamp (two steady readings between empty-closed
3.7 and open, within 5 cm), 4 lamp moved > 5 px in top_right, 5 moved
the instructed way, 6 reported done.

## Findings

| | 40 calls (2 complete trials) | 80 calls (4 complete trials) |
|---|---|---|
| Closest horizontal approach to the lamp axis | 5.1 cm, 0.9 cm (sampled per LLM call) | 1.2, 0.1, 0.0, 1.6 cm (50 Hz) |
| Best stage | 3 / 6 (grasped and lifted, placement not confirmed in images) | 6 / 6 once (attempt 4 trial 2, +y) |
| Grasps (gripper held between 3.7 and 100 through a lift) | 1 of 2 | 1 of 4 |
| Lamp moved the instructed way | 0 of 2 | 1 of 4 |
| Mean LLM calls / wall time | 31.5 / 541 s | 50.3 / 1182 s |
| Mean API cost | $0.62 | $1.32 |

1. More calls bought closeness, not success. With 80 calls every trial
   got within 1.6 cm of the lamp axis, but only one of four finished
   the task; three gave up after many probing descents. The budget was
   not the limit in those: the agent spent it re-measuring the lamp
   from oblique cameras.
2. The one success (attempt 4 trial 2, +y) grasped the lamp's neck at
   TCP z 0.09 m (gripper held at 60.6), lifted 3-5 cm, swung joint 1
   +2.2 deg and set it down upright: about 23 mm displacement, 19 mm of
   it along +y (instructed 30 mm). It reported `done` after 47 calls,
   $0.92.
3. Every -y (right) trial failed, both series. In attempt 4 trial 3 the
   lamp even ended 14 px further toward +y: it was pushed by repeated
   contacts, not carried.
4. Protective stops come from the open fingers or the gripper body
   touching the lamp head on the way down (stops seen at TCP z
   0.06-0.14 m, 2-7 cm from the axis). With `auto_recover` (issue
   #21) the agent is told and continues; without it, it read the frozen
   readback as a thermal hold and gave up. Stops per trial grew with
   longer trials (up to 13).
5. Cost scales with calls and with image history: `image_horizon=none`
   keeps every image, so cache reads dominate (1.5-5.7 M tokens per
   trial) while uncached input stays under 300 tokens.

## Measurement notes

- Lamp axis (0.52, 0.37) m comes from the one physical grasp (attempt 4
  trial 2: gripper held at 60.6 through a 3-5 cm lift at TCP (0.518,
  0.371)). The first estimate, (0.57, 0.40) from hovering over the lamp
  with `locate_lamp.py`, was 6 cm off: matching heights in the oblique
  ceiling cameras suffers parallax. Earlier contacts moved the lamp by
  up to ~9 px in top_right between trials (about 1-2 cm).
- Proximity is from the 50 Hz RTDE TCP log (`tcp.csv`) where present;
  the 40-call series has no log and uses forward kinematics of the
  joint state at each LLM call.
- The lamp pixel shift compares `before_top_right.jpg` with
  `after_top_right.jpg`. In the 40-call trial 2 the "before" frame was
  taken while the arm still stood over the lamp from trial 1, so its
  shift is not reliable.
