# B09 trials 8-10 on Haiku 5.5 (2026-12-01)

Task: pick up the yellow lamp standing on the table and move it 30 mm
to the robot's left (base +y, trials 8 and 10) or right (base -y,
trial 9). Model `anthropic/claude-haiku-5-5` (user decision for the
last three B09 trials), 80 LLM calls / 8000 steps / 40 min,
`ur7e_agent`, `images=on_demand`, `image_horizon=none`, TCP floor
released, `auto_recover=true` without a limit. Run:
`AGENT_MODEL=anthropic/claude-haiku-5-5 B09_FIRST=8 B09_TRIALS=3
.venv/bin/python -u claude_test/verify_agent.py b09`.

All three trials are recorded as **FAIL**. Trial 10 fails with the lamp
knocked over, and it was left lying for the following steps (user
decision).

| | Trial 8 (+y) | Trial 9 (-y) | Trial 10 (+y) |
|---|---|---|---|
| Result | FAIL: gave up | FAIL: gave up | FAIL: lamp knocked over, gave up |
| Failure type | never reached the lamp | reached near the lamp, no descent | descended onto the lamp, fingers toppled it |
| Closest horizontal approach to the lamp axis | 11.4 cm | 2.6 cm | 4.5 cm |
| TCP z at that point | 0.48 m | 0.37 m | 0.07 m |
| Stage reached (of 6) | 0 | 1 | 1 |
| Grasp | no | no | no |
| Lamp after the trial (top_right) | unchanged (0.2 px) | unchanged (0.2 px) | lying on its side, about 40 px away |
| LLM calls / of 80 | 38 | 37 | 22 |
| `move_joints` / `take_pic` calls | 19 / 19 | 19 / 17 | 20 / 21 |
| Wall time | 287 s | 268 s | 309 s |
| Protective stops | 0 | 0 | 0 |
| Tokens (input / cache write / cache read / output) | 146 / 40,556 / 818,020 / 15,395 | 140 / 33,831 / 727,848 / 13,879 | 86 / 60,839 / 743,025 / 27,773 |
| API cost (estimate; range) | $0.021 (0.021-0.105) | $0.018 (0.018-0.092) | $0.029 (0.029-0.145) |

Reasons given by the agent in `give_up`:

- **Trial 8:** "I never established a reliable mapping from joint
  angles to the lamp's position. The three ceiling views disagree
  about the tool's offset from the lamp, and the tool tip keeps hitting
  the x=0.30 m workspace limit whenever I try to swing joint1 toward
  the lamp." It also claimed to have used "about 60 of the 80 calls"
  after 38.
- **Trial 9:** "The two ceiling views disagree on its position, and
  the workspace y limit (0.45 m) blocks further joint1 rotation toward
  the lamp at this reach."
- **Trial 10:** "While lowering the open gripper onto the standing
  yellow lamp, the fingers knocked the lamp over; it now lies on the
  table at an angle ... Stopping to avoid further damage."

Reading:

- The lamp axis (0.52, 0.37) m is well inside the workspace box
  (x >= 0.30, y <= 0.45 m). The limits the agent hit came from its own
  joint choices: in trial 8 the tool was drawn in to x 0.30 near the
  base, and in trial 9 joint 1 turned the tool past the lamp to y 0.45.
- Trial 10 is the only one that went down to the lamp. The agent saw
  the toppled lamp in all three cameras and stopped instead of
  pushing on.
- Cost: the Inspect log keeps only per-trial token totals. The
  estimate assumes every prompt stayed under Haiku 5.5's 100K-token
  price step (input $0.10, cache write $0.125, cache read $0.01, output
  $0.50 per million tokens). The upper end prices all calls at the
  rate above that step. Three trials together: about $0.07, at most
  $0.34.

Comparison with the Sonnet 5.5 trials:
[`../2026-12-01_B09_comparison/README.md`](../2026-12-01_B09_comparison/README.md).
Per-trial evidence: `trialNN/` (before/after frames, `trialNN.mp4`,
`transcript.txt`, `api_inputs.md`, `inspect_log.json`, `tcp.csv`,
`usage.json`, `cli_log.txt`).
