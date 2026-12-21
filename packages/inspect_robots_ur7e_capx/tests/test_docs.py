"""Spec A6: the numbers and names in the ``ur7e_capx`` notes hold.

Each test pins one claim of the model-facing docs to the code it
describes, so a change in that code fails here instead of leaving the
model with a stale sentence.
"""

import numpy as np
import pytest
from inspect_robots_capx._motion import MotionQueue
from inspect_robots_ur7e_capx.embodiment import (
    Ur7eCapxEmbodiment,
    calibration_check_max_mm,
    calibration_check_mean_mm,
    capx_x_m,
    capx_y_m,
    capx_z_m,
    default_capx_home_deg,
    hand_e_open_width_m,
    home_hidden_beyond_cm,
    home_hidden_top_mm,
    look_aside_tcp_m,
    mat_z_m,
    occluding_tcp_y_m,
    reference_object_width_m,
    tcp_beyond_fingertip_m,
    top_face_band_m,
    top_face_median_lean_mm,
    top_face_midpoint_error_mm,
)
from inspect_robots_ur7e_capx.ik import (
    Ur7eIk,
    pose_from_wxyz_xyz,
    tcp_pose,
    wxyz_from_rotation,
)

home = np.array([float(v) for v in default_capx_home_deg.split(",")])
# Claimed in the docs: "up to about 8 deg/s" and "about 1 mm over a 5 cm
# move"; the bounds below are the rounding those words allow.
claimed_speed_deg_s = 8.0
speed_slack_deg_s = 0.5
claimed_bow_mm = 1.0
five_cm_m = 0.05
two_cm_m = 0.02
two_cm_bow_limit_mm = 0.2
path_samples = 101
gripper_index = 6
capx_speed_frac = 0.09


def _embodiment(**kwargs) -> Ur7eCapxEmbodiment:
    return Ur7eCapxEmbodiment(**kwargs)


def test_cameras_sentence_lists_only_opened_cameras() -> None:
    docs = _embodiment(hikvision="top_right,top_mid").info.docs
    assert "top_left" not in docs
    assert "Cameras: top_right, top_mid are fixed ceiling cameras" in docs
    full = _embodiment().info.docs
    assert "In top_left, a positive joint1 move" in full


def test_home_tip_matches_forward_kinematics() -> None:
    embodiment = _embodiment()
    x, y, z = tcp_pose(home, embodiment.workspace.tcp_offset_m)[:3, 3]
    expected = f"At home the TCP is near x {x:.2f}, y {y:.2f}, z {z:.2f}"
    assert expected in embodiment.info.docs


def test_tool_agent_sentences_are_replaced() -> None:
    docs = _embodiment().info.docs
    assert "sleep 1 s" not in docs
    assert "A `controller:` line under the" not in docs
    assert docs.count("At home the") == 1


def test_capx_speed_is_about_eight_degrees_per_second() -> None:
    info = _embodiment().info
    queue = MotionQueue(
        info.action_space,
        control_hz=info.control_hz,
        max_speed_frac=capx_speed_frac,
        gripper_index=gripper_index,
    )
    arm = np.delete(queue._step_limits, gripper_index) * info.control_hz
    assert np.all(np.abs(arm - claimed_speed_deg_s) <= speed_slack_deg_s)


def _worst_bow_mm(step_m: float) -> float:
    embodiment = _embodiment()
    solver = Ur7eIk(home - 45.0, home + 45.0, embodiment.workspace)
    start = tcp_pose(home)
    worst = 0.0
    for axis in range(3):
        for sign in (1.0, -1.0):
            target = start.copy()
            target[axis, 3] += sign * step_m
            goal = solver.solve(target, home)
            for fraction in np.linspace(0.0, 1.0, path_samples):
                tip = tcp_pose(home + fraction * (goal - home))[:3, 3]
                line = start[:3, 3] + fraction * (target - start)[:3, 3]
                worst = max(worst, float(np.linalg.norm(tip - line)))
    return worst * 1000


def test_joint_space_bow_is_about_one_millimetre_over_five_cm() -> None:
    assert _worst_bow_mm(five_cm_m) <= claimed_bow_mm * 1.1
    assert _worst_bow_mm(two_cm_m) <= two_cm_bow_limit_mm


def test_box_sentence_names_the_guard_centre() -> None:
    embodiment = _embodiment(box_m=0.05)
    cx, cy, cz = embodiment.box_guard.center_m
    assert f"({cx:.3f}, {cy:.3f}, {cz:.3f}) m" in embodiment.info.docs


def test_missing_splice_point_is_an_error() -> None:
    embodiment = _embodiment()
    with pytest.raises(ValueError, match="ur7e docs changed"):
        embodiment._capx_docs("other text", "")


def test_tracking_sentence_matches_the_settle_constants() -> None:
    from inspect_robots_ur7e_capx.embodiment import (
        settle_timeout_s,
        settle_tolerance_deg,
    )

    docs = " ".join(_embodiment().info.docs.split())
    assert f"within {settle_tolerance_deg:g} deg of it" in docs
    assert f"at most {settle_timeout_s:g} s" in docs
    assert "1.3 deg short" not in docs


def test_reply_sentence_names_the_stop_words_and_markup() -> None:
    from inspect_robots_capx.policy import _CONTROL_WORD

    docs = " ".join(_embodiment().info.docs.split())
    assert "plain Python only" in docs
    assert "`<invoke>`" in docs
    for word in ("FINISH", "GIVE_UP"):
        assert f"{word}" in docs
        assert _CONTROL_WORD.fullmatch(word)


def test_workspace_sentence_gives_the_floor_in_millimetres() -> None:
    """The floor is printed to the millimetre and z = 0 is not the table.

    The ``ur7e`` sentence rounds z to centimetres (-0.027 would read
    -0.03, below the real floor) and calls z = 0 the table surface.
    """
    docs = " ".join(_embodiment().info.docs.split())
    assert f"z {capx_z_m[0]:.3f}..{capx_z_m[1]:.2f} m" in docs
    assert "z = 0 is the table" not in docs
    assert docs.count("Workspace:") == 1


def test_fingertip_sentence_matches_the_constants() -> None:
    """TCP-to-fingertip offset and the fingertip clearance at the floor."""
    docs = " ".join(_embodiment().info.docs.split())
    assert f"send TCP z = h - {tcp_beyond_fingertip_m:.3f}" in docs
    clearance_mm = (capx_z_m[0] + tcp_beyond_fingertip_m - mat_z_m) * 1000
    assert clearance_mm > 0
    assert f"about {clearance_mm:.0f} mm above it" in docs


def test_floor_follows_tcp_z_low() -> None:
    """``-E tcp_z_low`` moves the floor in the notes too."""
    raised_floor_m = 0.05
    docs = " ".join(_embodiment(tcp_z_low=raised_floor_m).info.docs.split())
    assert f"z {raised_floor_m:.3f}..{capx_z_m[1]:.2f} m" in docs


calibration_file = "docs/calibration/realsense_camera_to_base.json"
rotation_tolerance = 1e-9
# Rotations to round-trip: identity, the tool-down home, half turns about
# each axis (w = 0) and an arbitrary one.
half_turns_wxyz = (
    [0.0, 1.0, 0.0, 0.0],
    [0.0, 0.0, 1.0, 0.0],
    [0.0, 0.0, 0.0, 1.0],
)
arbitrary_wxyz = [0.3, -0.5, 0.7, 0.4]


def _calibrated(**kwargs) -> Ur7eCapxEmbodiment:
    from pathlib import Path

    path = Path(__file__).resolve().parents[3] / calibration_file
    return _embodiment(extrinsics_file=str(path), **kwargs)


def test_quaternion_round_trips_through_the_rotation() -> None:
    home_rotation = tcp_pose(home, _embodiment().workspace.tcp_offset_m)[:3, :3]
    cases = [np.eye(3), home_rotation]
    cases += [
        pose_from_wxyz_xyz(q, np.zeros(3))[:3, :3]
        for q in (*half_turns_wxyz, arbitrary_wxyz)
    ]
    for rotation in cases:
        quaternion = wxyz_from_rotation(rotation)
        back = pose_from_wxyz_xyz(quaternion, np.zeros(3))[:3, :3]
        assert np.allclose(back, rotation, atol=rotation_tolerance)
        assert quaternion[0] >= 0


def test_grasp_sentence_gives_the_home_quaternion_and_axes() -> None:
    embodiment = _embodiment()
    rotation = tcp_pose(home, embodiment.workspace.tcp_offset_m)[:3, :3]
    quaternion = wxyz_from_rotation(rotation)
    text = "[" + ", ".join(f"{v:.4f}" for v in quaternion) + "]"
    docs = " ".join(embodiment.info.docs.split())
    assert f"quaternion_wxyz {text}" in docs
    # The CaP-X home points the tool down with TCP x along base +y.
    assert "TCP x along base +y, y along base +x, z along base -z" in docs
    # GraspNet off (policy.py): nothing about its Franka poses.
    assert "plan_grasp" not in docs
    assert "Franka" not in docs
    assert "close along the TCP x axis" in docs


def test_calibration_accuracy_is_stated_only_when_calibrated() -> None:
    uncalibrated = " ".join(_embodiment().info.docs.split())
    calibrated = " ".join(_calibrated().info.docs.split())
    accuracy = (
        f"{calibration_check_mean_mm:.1f} mm from the arm's own position on"
        f" average and at most {calibration_check_max_mm:.1f} mm"
    )
    assert accuracy not in uncalibrated
    assert accuracy in calibrated


def test_occlusion_sentence_names_the_camera_end() -> None:
    docs = " ".join(_embodiment().info.docs.split())
    assert f"y below about {occluding_tcp_y_m:.2f}" in docs


def test_look_aside_pose_is_named_and_inside_the_box() -> None:
    docs = " ".join(_embodiment().info.docs.split())
    x, y, z = look_aside_tcp_m
    assert f"hid the top {home_hidden_top_mm:.0f} mm" in docs
    assert f"{home_hidden_beyond_cm:.0f} cm beyond the home TCP" in docs
    assert f"({x:.2f}, {y:.2f}, {z:.2f}) m" in docs
    assert capx_x_m[0] <= x <= capx_x_m[1]
    assert capx_y_m[0] <= y <= capx_y_m[1]
    assert capx_z_m[0] <= z <= capx_z_m[1]


def test_finger_clearance_follows_the_open_width() -> None:
    docs = " ".join(_embodiment().info.docs.split())
    side_mm = (hand_e_open_width_m - reference_object_width_m) / 2 * 1000
    assert f"about {hand_e_open_width_m * 1000:.0f} mm apart" in docs
    assert f"about {side_mm:.0f} mm on each side" in docs


def test_slant_sentence_needs_the_calibration() -> None:
    uncalibrated = " ".join(_embodiment().info.docs.split())
    calibrated = " ".join(_calibrated().info.docs.split())
    # The RealSense sits on the -y side of the table and looks along +y.
    slant = "looks along base +y at a slant"
    assert slant not in uncalibrated
    assert slant in calibrated
    assert f"up to {top_face_median_lean_mm:.0f} mm toward the camera" in (
        calibrated
    )
    assert "(base -y)" in calibrated
    band = f"within {top_face_band_m * 1000:.0f} mm of it"
    assert "95th percentile of the object's point heights" in calibrated
    assert band in calibrated
    assert f"within {top_face_midpoint_error_mm:.0f} mm of where" in calibrated
