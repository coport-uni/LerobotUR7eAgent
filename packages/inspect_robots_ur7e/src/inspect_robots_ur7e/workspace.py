"""Workspace box check (safety layer 3 of spec 3.5).

Two independent users of the same check:

* :class:`WorkspacePreCheck` vets a whole ``move_joints`` call before
  any waypoint runs, so an out-of-box target is refused with the robot
  still at rest and the model gets the reason as a tool error.
* :class:`WorkspaceGuard` reviews every single action in the guard
  chain, so any policy (not only the agent) is stopped at the boundary.
"""

from dataclasses import dataclass
from typing import Any

import numpy as np
import numpy.typing as npt
from inspect_robots import Action
from inspect_robots.errors import SafetyAbort

from .kinematics import default_tcp_offset_m, frame_points, joint_count

# Frames 3-6 (elbow, wrists) must also stay above the table; frames 1
# and 2 sit on the base and never move vertically.
first_checked_frame = 2


@dataclass(frozen=True)
class Workspace:
    """Axis-aligned TCP box in the robot base frame, metres.

    ``z_low`` bounds the TCP (the gripper tip); ``arm_z_low`` is the
    lowest height any elbow or wrist frame may reach. Both are measured
    from the table surface the base stands on, so ``z_low = 0`` lets the
    tip reach the table while the arm keeps its clearance.
    """

    x_low: float = 0.30
    x_high: float = 0.85
    y_low: float = -0.15
    y_high: float = 0.45
    z_low: float = 0.10
    z_high: float = 0.70
    arm_z_low: float = 0.10
    tcp_offset_m: tuple[float, float, float] = default_tcp_offset_m

    def violation(self, joints_deg: npt.ArrayLike) -> str | None:
        """Explain why a joint pose leaves the box, or return None.

        Args:
            joints_deg: Six joint angles in degrees (extra trailing
                values such as the gripper are ignored).

        Returns:
            A one-line reason, or None when the pose is inside.
        """
        joints = np.asarray(joints_deg, dtype=np.float64)[:joint_count]
        points = frame_points(joints, self.tcp_offset_m)
        tcp = points[-1]
        bounds = (
            ("x", tcp[0], self.x_low, self.x_high),
            ("y", tcp[1], self.y_low, self.y_high),
            ("z", tcp[2], self.z_low, self.z_high),
        )
        for axis, value, low, high in bounds:
            if not low <= value <= high:
                return (
                    f"TCP {axis}={value:.3f} m outside the workspace box "
                    f"[{low:.2f}, {high:.2f}] m"
                )
        lowest = float(points[first_checked_frame:-1, 2].min())
        if lowest < self.arm_z_low:
            return (
                f"an arm joint would reach z={lowest:.3f} m, below the "
                f"{self.arm_z_low:.2f} m table clearance"
            )
        return None


class WorkspacePreCheck:
    """Agent ``pre_check`` hook: refuse a move whose path leaves the box."""

    def __init__(self, workspace: Workspace | None = None) -> None:
        self.workspace = workspace or Workspace()

    def __call__(self, waypoints: npt.NDArray[np.float64]) -> str | None:
        """Check every waypoint of one move call.

        Args:
            waypoints: Array ``(steps, 7)`` of absolute targets in
                degrees (joints) and percent (gripper).

        Returns:
            None to allow the move, else the reason it was refused.
        """
        for index, row in enumerate(waypoints):
            reason = self.workspace.violation(row)
            if reason is not None:
                return (
                    f"waypoint {index + 1}/{len(waypoints)}: {reason}; "
                    "choose a target inside the workspace"
                )
        return None


class WorkspaceGuard:
    """Guard-chain backstop: abort the run on an out-of-box action."""

    def __init__(self, workspace: Workspace | None = None) -> None:
        self.workspace = workspace or Workspace()

    def review(self, action: Action, store: dict[str, Any]) -> Action:
        """Pass an in-box action through unchanged, else abort.

        Raises:
            SafetyAbort: If the action's pose leaves the workspace.
        """
        reason = self.workspace.violation(action.data)
        if reason is not None:
            raise SafetyAbort(f"ur7e workspace guard: {reason}")
        return action
