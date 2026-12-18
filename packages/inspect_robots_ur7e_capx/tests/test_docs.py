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
    capx_z_m,
    default_capx_home_deg,
    mat_z_m,
    tcp_beyond_fingertip_m,
)
from inspect_robots_ur7e_capx.ik import Ur7eIk, tcp_pose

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
