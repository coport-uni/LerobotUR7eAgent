"""Issue #51: the lowered CaP-X floor is enforced and reported exactly.

The IK server passes the workspace refusal text to the model, so the
bound it names must be the real floor, not a rounded one.
"""

import numpy as np
from inspect_robots_ur7e_capx.embodiment import (
    capx_workspace,
    capx_z_m,
    default_capx_home_deg,
)
from inspect_robots_ur7e_capx.ik import Ur7eIk, tcp_pose

home = np.array([float(v) for v in default_capx_home_deg.split(",")])
below_floor_m = 0.010
above_floor_m = 0.001
# No joint bounds and no workspace: only the box under test may refuse.
unbounded_deg = 360.0


def _joints_at_height(z_m: float) -> np.ndarray:
    """Joints for the home TCP moved straight down to ``z_m``."""
    workspace = capx_workspace()
    target = tcp_pose(home, workspace.tcp_offset_m)
    target[2, 3] = z_m
    solver = Ur7eIk(
        [-unbounded_deg] * len(home),
        [unbounded_deg] * len(home),
        tcp_offset_m=workspace.tcp_offset_m,
    )
    return solver.solve(target, home)


def test_refusal_names_the_floor_to_the_millimetre() -> None:
    joints = _joints_at_height(capx_z_m[0] - below_floor_m)
    reason = capx_workspace().violation(joints)
    assert reason is not None
    assert f"[{capx_z_m[0]:.3f}, {capx_z_m[1]:.3f}] m" in reason


def test_just_above_the_floor_is_allowed() -> None:
    joints = _joints_at_height(capx_z_m[0] + above_floor_m)
    assert capx_workspace().violation(joints) is None
