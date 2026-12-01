# B09 comparison: 40 vs 80 LLM calls, Sonnet vs Haiku (2026-12-01)

Task (user): pick up the yellow lamp standing on the table and move it
30 mm to the robot's right (base -y, odd trials) or left (base +y, even
trials), release it, lift away, report `done`. Model
`anthropic/claude-sonnet-5-5` (trials 1-7) and `anthropic/claude-haiku-5-5`
(trials 8-10, user decision), `ur7e_agent`, `images=on_demand`,
`image_horizon=none`, TCP floor released (`tcp_z_low=0.0`).

Produced by `claude_test/analyze_b09.py` (`comparison.md`,
`comparison.json` hold the full table).

## B09 result: three series of three (user decision)

The B09 result is read from three series of three trials, one per
setting. Of the four Sonnet 5.5 trials at 80 calls, the first
(attempt 3 trial 1) is left out: it ran before stop recovery existed
(issue #21), so a protective stop it could not see ended it. All ten
trials are listed in the next section.

| Series | # | Folder / trial | Dir | Result | How it ended | LLM calls | Time (s) | Closest to lamp axis (cm) | Stage | Stops / unlocks | API cost (USD) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Sonnet 5.5, 40 calls | 1 | attempt2_calls40 / trial01 | -y | FAIL | gave up with the call budget spent; never within 5 cm | 40 | 510 | 5.1 | 0 / 6 | not counted | 0.55 |
| Sonnet 5.5, 40 calls | 2 | attempt2_calls40 / trial02 | +y | FAIL | grasped and lifted, reported `done`; placement not confirmed | 23 | 572 | 0.9 | 3 / 6 | not counted | 0.68 |
| Sonnet 5.5, 40 calls | 3 | attempt2_calls40 / trial03 | -y | FAIL | interrupted after 2 calls when the limits were raised | 2 | 52 | 22.0 | 0 / 6 | not counted | 0.02 |
| Sonnet 5.5, 80 calls | 1 | attempt4_calls80_recover / trial01 | -y | FAIL | gave up; the 4th stop, over the cap of 3 then, ended the series | 56 | 1438 | 0.1 | 2 / 6 | 4 / 3 | 1.66 |
| Sonnet 5.5, 80 calls | 2 | attempt4_calls80_recover_cont / trial02 | +y | **PASS** | grasped the neck, moved it about 23 mm (19 mm along +y), set it upright, `done` | 47 | 756 | 0.0 | 6 / 6 | 5 / 5 | 0.92 |
| Sonnet 5.5, 80 calls | 3 | attempt4_calls80_recover_cont / trial03 | -y | FAIL | gave up; lamp pushed 14 px the wrong way | 64 | 1671 | 1.6 | 2 / 6 | 13 / 12 | 1.74 |
| Haiku 5.5, 80 calls | 1 | attempt5_haiku_calls80 / trial08 | +y | FAIL | gave up; never reached the lamp | 38 | 287 | 11.4 | 0 / 6 | 0 / 0 | 0.021 (est.) |
| Haiku 5.5, 80 calls | 2 | attempt5_haiku_calls80 / trial09 | -y | FAIL | gave up near the lamp without descending | 37 | 268 | 2.6 | 1 / 6 | 0 / 0 | 0.018 (est.) |
| Haiku 5.5, 80 calls | 3 | attempt5_haiku_calls80 / trial10 | +y | FAIL | knocked the lamp over on the way down, gave up | 22 | 309 | 4.5 | 1 / 6 | 0 / 0 | 0.029 (est.) |

| Series | Pass / 3 | Best stage | Closest to lamp axis (cm) | Mean LLM calls | Mean time (s) | Stops / unlocks (sum) | API cost, sum (mean) |
|---|---|---|---|---|---|---|---|
| Sonnet 5.5, 40 calls (no stop recovery) | 0 | 3 / 6 | 0.9-22.0 | 21.7 | 378 | not counted | $1.25 ($0.42) |
| Sonnet 5.5, 80 calls (`auto_recover`) | 1 | 6 / 6 | 0.0-1.6 | 55.7 | 1288 | 22 / 20 | $4.32 ($1.44) |
| Haiku 5.5, 80 calls (`auto_recover`) | 0 | 1 / 6 | 2.6-11.4 | 32.3 | 288 | 0 / 0 | about $0.07 ($0.023) |
| **All nine** | **1** | | | | | | about $5.64 |

- Only Sonnet 5.5 with 80 calls and stop recovery completed the task,
  once in three (the +y trial). Every -y trial failed in every series.
- At 40 calls Sonnet 5.5 grasped once but did not finish; one of its
  three trials was cut short after 2 calls.
- Haiku 5.5 was about 60 times cheaper and four times faster per trial
  than Sonnet 5.5 at 80 calls, but never grasped the lamp.
- Trial 1 of the Sonnet 80-call series ran with a cap of 3 automatic
  unlocks (the cap was removed for trials 2-3 by user decision).

## All ten B09 trials

The ten recorded B09 trials in run order. The two attempt-1 trials
(aborted by an API error, see the verification index) are not
counted. Pass = the lamp picked up and placed 30 mm the instructed
way, then `done` (stage 6 of 6).

| # | Series (folder suffix) | Model | Calls limit | Dir | Result | How it ended | LLM calls | Time (s) | Closest to lamp axis (cm) | Stage | Stops / unlocks | API cost (USD) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | attempt2_calls40 / trial01 | Sonnet 5.5 | 40 | -y | FAIL | gave up with the call budget spent; never within 5 cm | 40 | 510 | 5.1 | 0 / 6 | not counted | 0.55 |
| 2 | attempt2_calls40 / trial02 | Sonnet 5.5 | 40 | +y | FAIL | grasped and lifted, reported `done`; placement not confirmed in the images | 23 | 572 | 0.9 | 3 / 6 | not counted | 0.68 |
| 3 | attempt2_calls40 / trial03 | Sonnet 5.5 | 40 | -y | FAIL (interrupted) | interrupted after 2 calls when the user raised the limits to 80 calls | 2 | 52 | 22.0 | 0 / 6 | not counted | 0.02 |
| 4 | attempt3_calls80 / trial01 | Sonnet 5.5 | 80 | -y | FAIL | gave up after a protective stop it could not see (no stop recovery yet) | 34 | 863 | 1.2 | 2 / 6 | 1 / 0 | 0.94 |
| 5 | attempt4_calls80_recover / trial01 | Sonnet 5.5 | 80 | -y | FAIL | gave up; the 4th stop, over the cap of 3 then, ended the series | 56 | 1438 | 0.1 | 2 / 6 | 4 / 3 | 1.66 |
| 6 | attempt4_calls80_recover_cont / trial02 | Sonnet 5.5 | 80 | +y | **PASS** | grasped the neck, moved it about 23 mm (19 mm along +y), set it upright, `done` | 47 | 756 | 0.0 | 6 / 6 | 5 / 5 | 0.92 |
| 7 | attempt4_calls80_recover_cont / trial03 | Sonnet 5.5 | 80 | -y | FAIL | gave up; lamp pushed 14 px the wrong way by repeated contacts | 64 | 1671 | 1.6 | 2 / 6 | 13 / 12 | 1.74 |
| 8 | attempt5_haiku_calls80 / trial08 | Haiku 5.5 | 80 | +y | FAIL | gave up; never reached the lamp | 38 | 287 | 11.4 | 0 / 6 | 0 / 0 | 0.021 (est.) |
| 9 | attempt5_haiku_calls80 / trial09 | Haiku 5.5 | 80 | -y | FAIL | gave up near the lamp without descending | 37 | 268 | 2.6 | 1 / 6 | 0 / 0 | 0.018 (est.) |
| 10 | attempt5_haiku_calls80 / trial10 | Haiku 5.5 | 80 | +y | FAIL | descended onto the lamp and knocked it over, then gave up | 22 | 309 | 4.5 | 1 / 6 | 0 / 0 | 0.029 (est.) |

Totals: 1 pass, 9 fail (user decision: the interrupted trial 3 counts
as a failure). By direction: +y 1 of 4 passed, -y 0 of 5. By
model: Sonnet 5.5 1 of 6 run through, Haiku 5.5 0 of 3. API cost of
all ten: about $6.58 ($6.51 Sonnet, about $0.07 Haiku).

## Series

| Series folder | Calls / steps / timeout | Stop handling | Trials kept |
|---|---|---|---|
| `2026-12-01_B09_agent_pick_place_attempt2_calls40/` | 40 / 4000 / 20 min | none (operator) | 1-2 complete, 3-4 interrupted |
| `2026-12-01_B09_agent_pick_place_attempt3_calls80/` | 80 / 8000 / 40 min | none (operator released the stop) | 1 complete, 2 interrupted (stopped by the user to add recovery) |
| `2026-12-01_B09_agent_pick_place_attempt4_calls80_recover/` | 80 / 8000 / 40 min | `auto_recover`, cap 3 | 1 (4th stop over the cap ended the series) |
| `2026-12-01_B09_agent_pick_place_attempt4_calls80_recover_cont/` | 80 / 8000 / 40 min | `auto_recover`, no limit | 2-3 |
| `2026-12-01_B09_agent_pick_place_attempt5_haiku_calls80/` | 80 / 8000 / 40 min, **Haiku 5.5** | `auto_recover`, no limit | 8-10 |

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
| attempt5_haiku_calls80 | trial08 | +y | gave up | 38 | 286.8 | 146 / 40,556 / 818,020 / 15,395 | 0.021 (est.; 0.021-0.105) | 0.114 (RTDE 50 Hz) | 0.479 | 0.290 | 0 / 6 | 0.1, 0.2 |
| attempt5_haiku_calls80 | trial09 | -y | gave up | 37 | 268.0 | 140 / 33,831 / 727,848 / 13,879 | 0.018 (est.; 0.018-0.092) | 0.026 (RTDE 50 Hz) | 0.373 | 0.063 | 1 / 6 | -0.0, -0.2 |
| attempt5_haiku_calls80 | trial10 | +y | gave up (lamp knocked over) | 22 | 308.8 | 86 / 60,839 / 743,025 / 27,773 | 0.029 (est.; 0.029-0.145) | 0.045 (RTDE 50 Hz) | 0.070 | 0.048 | 1 / 6 | -26.9, 30.4 |

Protective stops per trial (controller stops / automatic unlocks): 40
calls not counted (no counter then); 80 calls trial 1: 1 / 0 (released on the pendant);
recover trial 1: 4 / 3 (cap 3, the 4th ended the series); cont trial 2:
5 / 5; cont trial 3: 13 / 12 (the last came after the final step);
Haiku trials 8-10: 0 / 0.

API cost: `claude-sonnet-5-5` list prices per million tokens, input
$2.00, cache write (5-minute TTL) $2.50, cache read $0.10, output
$10.00. All seven recorded trials together: $6.51. Not included: the
two aborted attempt-1 trials, 40-call trial 4 and 80-call trial 2
(interrupted before the CLI wrote usage).

Haiku 5.5 is priced by prompt length: up to 100K tokens input $0.10,
cache write $0.125, cache read $0.01, output $0.50; above 100K five
times that. The Inspect log keeps only trial totals, not per-call
usage, so the cost is an estimate assuming every prompt stayed under
100K (prompts start near 3.5K tokens and grow linearly). The range runs
from all calls under 100K to all calls above it. Haiku trials 8-10
together: about $0.07 (at most $0.34).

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

## Sonnet 5.5 vs Haiku 5.5 (80 calls, `auto_recover`)

| | Sonnet 5.5 (4 complete trials) | Haiku 5.5 (3 trials) |
|---|---|---|
| Closest horizontal approach to the lamp axis | 1.2, 0.1, 0.0, 1.6 cm | 11.4, 2.6, 4.5 cm |
| TCP z at that closest point | 0.13, 0.25, 0.09, 0.25 m | 0.48, 0.37, 0.07 m |
| Best stage | 6 / 6 once | 1 / 6 |
| Grasps | 1 of 4 | 0 of 3 |
| Protective stops | 1-13 per trial | 0 |
| Mean LLM calls / wall time | 50.3 / 1182 s | 32.3 / 288 s |
| `take_pic` / `move_joints` calls per trial | 41-48 / 42-56 (cont trials) | 17-21 / 19-20 |
| Mean API cost | $1.32 | about $0.023 (est.) |

6. Haiku 5.5 never grasped the lamp. It gave up after 22-38 calls with
   most of the budget left. In trials 8 and 9 it gave as the reason
   that the workspace box (x >= 0.30 m, y <= 0.45 m) blocked it. The
   lamp at (0.52, 0.37) m is well inside the box: its own joint choices
   drew the tool in to x 0.30 near the base (trial 8) and turned it
   past the lamp to y 0.45 (trial 9). Table of the three trials:
   [`../2026-12-01_B09_agent_pick_place_attempt5_haiku_calls80/README.md`](../2026-12-01_B09_agent_pick_place_attempt5_haiku_calls80/README.md). In
   trial 8 it also misreported its budget ("about 60 of the 80 calls"
   after 38).
7. In trial 10 (+y) it lowered the open gripper over the lamp
   (TCP 4.5 cm from the axis, z 0.07 m), and the fingers knocked the
   lamp over. It saw this in all three cameras and gave up instead of
   pushing on. The lamp lies on its side about 40 px from where it
   stood; the analysis counts that as moved the instructed way, but the
   stage count stops at 1 because nothing was grasped. **The lamp must
   be stood up again before the next B09 run.**
8. Haiku cost about 1/60 of Sonnet per trial and finished each trial
   about four times faster, but none of its trials passed stage 1.
   For this task, budget and wall time are not what limits Haiku.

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
