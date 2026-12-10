# A6: `ur7e_capx` model notes checked sentence by sentence

Spec A6 (issue #36), 2026-12-10, no robot motion. The notes are the
`docs` of the `ur7e_capx` embodiment; the `capx` policy appends them to
its system prompt (`inspect_robots_capx/policy.py`, `reset()`).
`notes_box_on.txt` is the full text with `box_m=0.05` and
`hikvision=top_right,top_mid`; `pytest.txt` is the run of
`packages/inspect_robots_ur7e_capx/tests/test_docs.py`.

## Found wrong before this check, now fixed

| Sentence (before) | Why it was wrong under `capx` | Now |
|---|---|---|
| "Cameras: top_left, top_right and top_mid are fixed ceiling cameras ... In top_left, ..." | Inherited from `ur7e`; with `hikvision=top_right,top_mid` top_left is not opened | Lists only the opened cameras; the top_left sentence only when it is opened (test `test_cameras_sentence_lists_only_opened_cameras`) |
| "A `controller:` line under the state reports it" | `capx` writes only `state_lines()` (`policy.py` `_observation_content`); `extra["motion_report"]` is never shown | Tells the model to print `obs.get("motion_report")`, which `_TurnView.get` resolves (`_sandbox.py`) |
| "sleep 1 s before judging whether a move arrived" | Advice for the tool agent; under `capx` the next turn starts after the queued moves are sent | Replaced with the readback lag at the start of a turn |
| "At home the tool tip is near x 0.59, y 0.16, z 0.48 m" | A fixed string; wrong for any other `home_deg` (A4 used another home) | Computed from `home_deg` by FK (test `test_home_tip_matches_forward_kinematics`) |
| "`realsense` is a fixed RealSense looking at the table" | The camera currently sits at table height looking across the table at the arm | "a fixed RealSense depth camera" |
| "it refuses targets ... and says why" | True, but the model sees a `ConnectionError` with CaP-X's "launch it from a CaP-X checkout" hint and may think the server is down | Names the exception and the `UR7e IK:` prefix and says the server is running |
| (missing) | `move_to_joints` interpolates in joint space, so the tip is not on a straight line | "Motion:" sentence with the speed and the bow |

## Every sentence now

| Sentence | Evidence |
|---|---|
| Arm, joints, gripper, home pose, +/-45 deg, workspace (from `ur7e`) | Unchanged `ur7e` text, checked in B01-B08 of the first spec; the limits are the same objects (`Ur7eCapxEmbodiment` subclasses `Ur7eEmbodiment`) |
| Home tool tip x, y, z | FK of `home_deg`, test above |
| Cameras: opened ceiling cameras and `realsense`; none on the wrist | `camera_devices` after the `hikvision` filter; `CameraSpec("realsense")` in `__init__` |
| `segment()` uses the `realsense` image | `_segment` reads `observation.images[self._camera]`; `ur7e_capx` policy sets `camera="realsense"` |
| `obs["depth"]` metres, aligned, 0 = no data | `_observe` stores `frame.depth_m()` (`depth_raw * depth_scale`, RealSense writes 0 for no data); `rs.align` to colour in `realsense.py`; `_TurnView.__getitem__` calls the thunk |
| `obs["intrinsics"]` 3x3 | `extra["intrinsics"] = self.realsense.intrinsics`; equal to the SDK's in A2 |
| Extrinsics / no-extrinsics sentence | `extra["extrinsics"]` only when `extrinsics_file` loads a 4x4 `camera_to_base` |
| `solve_ik` takes the TCP in the base frame, metres, returns six joints in degrees | `ik_server.solve_request`: `pose_from_wxyz_xyz`, `Ur7eIk.solve` with the Hand-E offset; client keeps `arm_dof` = 6 joints (`_servers.py`) |
| Nearest the previous answer, home at the start | `prev_cfg` is the last answer (`_servers.py`), reset per trial; server seeds with home when null |
| Refusal raises `ConnectionError` with `UR7e IK:` | HTTP 422 with `"UR7e IK: ..."`; `_post` raises `ConnectionError` for 4xx; test `test_ik.py` (`match="UR7e IK"`) |
| `move_to_joints` moves all joints together, straight in joint space, up to about 8 deg/s | `_queue_target` linear `np.linspace`, one step count for all joints; 0.405 deg/tick x 20 Hz = 8.1 deg/s (test `test_capx_speed_is_about_eight_degrees_per_second`) |
| Tip curves about 1 mm over 5 cm | FK along the joint-space line: worst 0.94 mm at home, 0.83 mm at the A4 pose; 0.15 mm over 2 cm (test `test_joint_space_bow_is_about_one_millimetre_over_five_cm`) |
| Protective stop; `obs.get("motion_report")` None until a stop, then `lines` | `Ur7eEmbodiment._stop_extra` returns `{}` with no stop, else `{"motion_report": {"lines": [...]}}`; `obs.update(observation.extra)` in `set_observation` |
| Readback up to about 1.3 deg short at the start of a turn | `ur7e` measurement at the same speed (0.09); `capx` calls `act()` with the observation after the last queued action |
| Test box centre and +/-half; a step outside ends the run | `StartBoxGuard` centre = FK of `home_deg` (test `test_box_sentence_names_the_guard_centre`); `SafetyAbort` always halts the eval (`inspect_robots/eval.py`); refused in A4 before motion |

Result: PASS after the fixes above; 7 of 7 docs tests and 21 of 21
package tests pass.
