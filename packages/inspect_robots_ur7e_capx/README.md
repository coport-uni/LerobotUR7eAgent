# inspect_robots_ur7e_capx

Robot side of the CaP-X track (`docs/UR7e_CaPX_개발사양서.md`, track A):
an [Inspect Robots](https://pypi.org/project/inspect-robots/) 1.0.0
plugin that lets the `capx` code-as-policies plugin
(`inspect-robots-capx` 0.4.0) drive the UR7e with a fixed RealSense
D435i. It registers:

| Entry point | Name | What |
|---|---|---|
| `inspect_robots.embodiments` | `ur7e_capx` | Subclass of the `ur7e` embodiment that adds the RealSense (colour, aligned depth, intrinsics, extrinsics) and an optional +/-`box_m` box around the home TCP |
| `inspect_robots.policies` | `ur7e_capx` | The stock `capx` policy with UR7e defaults: `camera=realsense`, `max_speed_frac` 0.09, IK at `http://127.0.0.1:8116`, SAM3 URL from `CAPX_SAM3_URL`. Contact-GraspNet is switched off (user decision 2026-12-18, barely used in C3): `plan_grasp` is taken out of the system prompt and the code namespace; the commented `GraspNet off` lines bring it back. It also logs each trial's LLM calls and tokens as `llm_usage`, and marks the last action of each motion chunk so the embodiment holds it until the joints are within 0.02 deg (at most 3 s) before the next observation (spec C1). Ceiling-camera images reach the LLM downscaled to `ceiling_image_width` (default 480 px, `-P ceiling_image_width=0` keeps them whole); the RealSense image stays whole. Spec C3 attempt 1 hit HTTP 413 (request too large) on the 9th call with three 1280 x 720 ceiling images per turn; C3 runs with `-E hikvision=top_mid` |
| script | `ur7e-ik-server` | HTTP server answering CaP-X's PyRoKi `/ik` protocol with the analytic UR7e IK, in degrees at the Hand-E tip, inside the embodiment's joint bounds and workspace (`--box-m` adds the box) |

## Install

```bash
uv pip install --no-sources -e external/inspect-robots/plugins/inspect-robots-capx
uv pip install -e packages/inspect_robots_ur7e_capx --no-deps
uv pip install "pyrealsense2>=2.55.1.6486,<2.57.0" opencv-python-headless
```

## Modules

| Module | What |
|---|---|
| `ik.py` | Closed-form UR IK plus Gauss-Newton polish; picks the allowed solution nearest the seed, or raises `IkError` with the reason |
| `ik_server.py` | `ur7e-ik-server`; a refused target answers HTTP 422 with `"UR7e IK: <reason>"`, which the policy shows the model |
| `realsense.py` | `RealSenseCamera`: background reader, depth aligned to colour |
| `embodiment.py` | `Ur7eCapxEmbodiment` (with `settle()` after a marked action), `StartBoxGuard`, `load_extrinsics` (JSON key `camera_to_base`) |
| `calibration.py` | ChArUco detection and the eye-to-hand solve (board on the Hand-E, camera fixed) |

The TCP box is narrower than the `ur7e` one: x 0.40-0.65, y -0.25-0.05
(widened from -0.20-0.00 on 2026-12-18),
z -0.027-0.30 m (`-E tcp_z_low` moves the floor), first chosen on
2026-12-16 to keep every target within 0.73 m of the RealSense on its
stand (the wider y reaches 0.80 m at the mat, +0.05); the floor
was lowered from 0.05 on 2026-12-17 to the lowest point the operator
found safe (issue #51), which leaves the fingertips about 5 mm above the
mat (the controller TCP is 20 mm beyond them). Home is
the A4 start pose, tool straight down at TCP (0.49, -0.13, 0.15) m. Give
`ur7e-ik-server` the same `--home-deg` and `--tcp-z-low`.

The model notes also say that at home the gripper hides what stands
just beyond it (in the bottle check, the top `home_hidden_top_mm` 15 mm
of a bottle `home_hidden_beyond_cm` 7 cm beyond the home TCP), so the
model should move the TCP aside to `look_aside_tcp_m` (0.60, -0.02,
0.20) m and segment in the next turn (added 2026-12-21 after the first
bottle pilot, issue #68).

Embodiment options (`-E key=value`) are those of `ur7e` plus
`realsense_serial`, `realsense_width` / `realsense_height` (default
640 x 480), `extrinsics_file`, `box_m` (0 = off) and `hikvision` (the
ceiling cameras to open, default `top_left,top_right,top_mid`).

## Tests and verification

`pytest packages/inspect_robots_ur7e_capx/tests` (IK round trip and
refusals, synthetic eye-to-hand calibration, the numbers and names in
the model notes, spec A6, the policy's usage record and settle marks,
and the settle loop against a fake robot). Real-hardware checks are
`claude_test/verify_capx_realsense.py`, `verify_capx_board_depth.py`
(A2) and `verify_capx_motion.py` (A4); results in
`docs/verification/README.md`.
