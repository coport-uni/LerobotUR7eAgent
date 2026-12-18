"""Analytic inverse kinematics of the UR7e at the Hand-E tip.

The ``capx`` policy's ``solve_ik`` helper expects a server that turns a
tool pose into joint targets for ``move_to_joints``. CaP-X uses PyRoKi
with a URDF and answers in radians at the URDF's end link; this module
answers in degrees at the controller TCP (the Hand-E tip), because that
is what the ``ur7e`` action space and the workspace guard use.

The closed-form solution gives up to eight joint sets per pose. Each is
polished with a few Gauss-Newton steps on the forward kinematics, so
rounding in the closed form does not leave millimetre errors, and the
set nearest the seed that respects the joint bounds and the workspace
box is returned.
"""

import math
from collections.abc import Sequence

import numpy as np
import numpy.typing as npt
from inspect_robots_ur7e.kinematics import (
    default_tcp_offset_m,
    dh_a,
    dh_alpha,
    dh_d,
    joint_count,
)
from inspect_robots_ur7e.workspace import Workspace

full_turn = 2.0 * math.pi
# Closed-form branches are rejected when the pose they reproduce misses
# the target by more than this after polishing.
position_tolerance_m = 1e-4
orientation_tolerance_rad = math.radians(0.01)
polish_steps = 8
# Below this |sin(theta5)| the wrist is singular and theta6 is free.
wrist_singular_eps = 1e-6
jacobian_step_rad = 1e-6
quaternion_norm_floor = 1e-9


class IkError(ValueError):
    """No acceptable joint solution for the requested pose."""


def _dh(theta: float, index: int) -> npt.NDArray[np.float64]:
    cos_t, sin_t = math.cos(theta), math.sin(theta)
    cos_a, sin_a = math.cos(dh_alpha[index]), math.sin(dh_alpha[index])
    return np.array(
        [
            [cos_t, -sin_t * cos_a, sin_t * sin_a, dh_a[index] * cos_t],
            [sin_t, cos_t * cos_a, -cos_t * sin_a, dh_a[index] * sin_t],
            [0.0, sin_a, cos_a, dh_d[index]],
            [0.0, 0.0, 0.0, 1.0],
        ]
    )


def _tool(tcp_offset_m: Sequence[float]) -> npt.NDArray[np.float64]:
    tool = np.eye(4)
    tool[:3, 3] = tcp_offset_m
    return tool


def flange_pose(joints_rad: npt.ArrayLike) -> npt.NDArray[np.float64]:
    """Base-to-flange transform for six joint angles in radians."""
    transform = np.eye(4)
    for index, theta in enumerate(np.asarray(joints_rad, dtype=np.float64)):
        transform = transform @ _dh(float(theta), index)
    return transform


def tcp_pose(
    joints_deg: npt.ArrayLike,
    tcp_offset_m: Sequence[float] = default_tcp_offset_m,
) -> npt.NDArray[np.float64]:
    """Base-to-TCP transform for six joint angles in degrees.

    Args:
        joints_deg: Six joint angles in degrees, J1 first; extra
            trailing values (the gripper) are ignored.
        tcp_offset_m: TCP position in the flange frame, metres.

    Returns:
        4 x 4 homogeneous transform in the robot base frame.
    """
    joints = np.radians(np.asarray(joints_deg, dtype=np.float64))
    return flange_pose(joints[:joint_count]) @ _tool(tcp_offset_m)


def pose_from_wxyz_xyz(
    quaternion_wxyz: npt.ArrayLike, position: npt.ArrayLike
) -> npt.NDArray[np.float64]:
    """Build a 4 x 4 transform from a w-x-y-z quaternion and a position.

    Raises:
        IkError: If the quaternion has (near) zero length.
    """
    w, x, y, z = np.asarray(quaternion_wxyz, dtype=np.float64)
    norm = math.sqrt(w * w + x * x + y * y + z * z)
    if norm < quaternion_norm_floor:
        raise IkError("quaternion has zero length")
    w, x, y, z = w / norm, x / norm, y / norm, z / norm
    pose = np.eye(4)
    pose[:3, :3] = [
        [1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
        [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
        [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)],
    ]
    pose[:3, 3] = np.asarray(position, dtype=np.float64)
    return pose


def wxyz_from_rotation(rotation: npt.ArrayLike) -> npt.NDArray[np.float64]:
    """The w-x-y-z unit quaternion of a 3 x 3 rotation matrix.

    Uses the largest of the four candidate divisors, so it stays exact
    near half turns, where the tool-down poses of the UR7e lie (w = 0).
    Of the two equal quaternions it returns the one with w >= 0; when w
    is zero, the one whose largest component is positive.
    """
    r = np.asarray(rotation, dtype=np.float64)
    trace = r[0, 0] + r[1, 1] + r[2, 2]
    candidates = (trace, r[0, 0], r[1, 1], r[2, 2])
    largest = int(np.argmax(candidates))
    if largest == 0:
        s = 2.0 * math.sqrt(1.0 + trace)
        q = [
            s / 4,
            (r[2, 1] - r[1, 2]) / s,
            (r[0, 2] - r[2, 0]) / s,
            (r[1, 0] - r[0, 1]) / s,
        ]
    elif largest == 1:
        s = 2.0 * math.sqrt(1.0 + r[0, 0] - r[1, 1] - r[2, 2])
        q = [
            (r[2, 1] - r[1, 2]) / s,
            s / 4,
            (r[0, 1] + r[1, 0]) / s,
            (r[0, 2] + r[2, 0]) / s,
        ]
    elif largest == 2:
        s = 2.0 * math.sqrt(1.0 + r[1, 1] - r[0, 0] - r[2, 2])
        q = [
            (r[0, 2] - r[2, 0]) / s,
            (r[0, 1] + r[1, 0]) / s,
            s / 4,
            (r[1, 2] + r[2, 1]) / s,
        ]
    else:
        s = 2.0 * math.sqrt(1.0 + r[2, 2] - r[0, 0] - r[1, 1])
        q = [
            (r[1, 0] - r[0, 1]) / s,
            (r[0, 2] + r[2, 0]) / s,
            (r[1, 2] + r[2, 1]) / s,
            s / 4,
        ]
    quaternion = np.array(q) / np.linalg.norm(q)
    lead = (
        quaternion[0]
        if abs(quaternion[0]) > quaternion_norm_floor
        else (quaternion[int(np.argmax(np.abs(quaternion)))])
    )
    return quaternion if lead >= 0 else -quaternion


def pose_error(
    reached: npt.NDArray[np.float64], target: npt.NDArray[np.float64]
) -> tuple[float, float]:
    """Position (m) and rotation-angle (rad) difference of two poses."""
    position = float(np.linalg.norm(reached[:3, 3] - target[:3, 3]))
    relative = reached[:3, :3].T @ target[:3, :3]
    cos_angle = (np.trace(relative) - 1.0) / 2.0
    angle = math.acos(min(1.0, max(-1.0, float(cos_angle))))
    return position, angle


def _closed_form(target_flange: npt.NDArray[np.float64]) -> list[list[float]]:
    """Up to eight joint sets (radians) reaching a flange pose.

    Follows the standard decomposition for the UR DH chain: theta1 from
    the wrist-centre circle, theta5 and theta6 from the flange
    orientation, then the planar shoulder-elbow triangle for theta2 and
    theta3, and theta4 from what is left.
    """
    d4, d6 = dh_d[3], dh_d[5]
    a2, a3 = dh_a[1], dh_a[2]
    wrist = target_flange @ np.array([0.0, 0.0, -d6, 1.0])
    radius = math.hypot(wrist[0], wrist[1])
    if radius < abs(d4):
        return []
    psi = math.atan2(wrist[1], wrist[0])
    phi = math.acos(d4 / radius)
    position = target_flange[:3, 3]
    inverse = np.linalg.inv(target_flange)
    solutions = []
    for theta1 in (psi + phi + math.pi / 2, psi - phi + math.pi / 2):
        s1, c1 = math.sin(theta1), math.cos(theta1)
        cos5 = (position[0] * s1 - position[1] * c1 - d4) / d6
        if abs(cos5) > 1.0:
            continue
        for theta5 in (math.acos(cos5), -math.acos(cos5)):
            s5 = math.sin(theta5)
            if abs(s5) < wrist_singular_eps:
                theta6 = 0.0
            else:
                theta6 = math.atan2(
                    (-inverse[1, 0] * s1 + inverse[1, 1] * c1) / s5,
                    (inverse[0, 0] * s1 - inverse[0, 1] * c1) / s5,
                )
            t01 = _dh(theta1, 0)
            t46 = _dh(theta5, 4) @ _dh(theta6, 5)
            t14 = np.linalg.inv(t01) @ target_flange @ np.linalg.inv(t46)
            p13 = t14 @ np.array([0.0, -d4, 0.0, 1.0])
            p13x, p13y = p13[0], p13[1]
            reach = math.hypot(p13x, p13y)
            cos3 = (reach * reach - a2 * a2 - a3 * a3) / (2.0 * a2 * a3)
            if abs(cos3) > 1.0:
                continue
            for theta3 in (math.acos(cos3), -math.acos(cos3)):
                theta2 = -math.atan2(p13y, -p13x) + math.asin(
                    a3 * math.sin(theta3) / reach
                )
                t13 = _dh(theta2, 1) @ _dh(theta3, 2)
                t34 = np.linalg.inv(t13) @ t14
                theta4 = math.atan2(t34[1, 0], t34[0, 0])
                solutions.append(
                    [theta1, theta2, theta3, theta4, theta5, theta6]
                )
    return solutions


def _polish(
    joints_rad: npt.NDArray[np.float64],
    target_flange: npt.NDArray[np.float64],
) -> npt.NDArray[np.float64]:
    """Refine a near solution with Gauss-Newton steps on six pose errors."""
    joints = joints_rad.copy()
    for _ in range(polish_steps):
        reached = flange_pose(joints)
        error = _twist(reached, target_flange)
        if (
            np.linalg.norm(error[:3]) < position_tolerance_m / 10
            and np.linalg.norm(error[3:]) < orientation_tolerance_rad / 10
        ):
            break
        jacobian = np.empty((6, joint_count))
        for column in range(joint_count):
            nudged = joints.copy()
            nudged[column] += jacobian_step_rad
            jacobian[:, column] = (
                _twist(reached, flange_pose(nudged)) / jacobian_step_rad
            )
        joints = joints + np.linalg.lstsq(jacobian, error, rcond=None)[0]
    return joints


def _twist(
    current: npt.NDArray[np.float64], target: npt.NDArray[np.float64]
) -> npt.NDArray[np.float64]:
    """Six-vector (dx, dy, dz, rx, ry, rz) from ``current`` to ``target``."""
    relative = current[:3, :3].T @ target[:3, :3]
    cos_angle = min(1.0, max(-1.0, (np.trace(relative) - 1.0) / 2.0))
    angle = math.acos(cos_angle)
    if angle < 1e-12:
        rotation = np.zeros(3)
    else:
        axis = np.array(
            [
                relative[2, 1] - relative[1, 2],
                relative[0, 2] - relative[2, 0],
                relative[1, 0] - relative[0, 1],
            ]
        ) / (2.0 * math.sin(angle))
        rotation = current[:3, :3] @ (axis * angle)
    return np.concatenate([target[:3, 3] - current[:3, 3], rotation])


def _nearest_turn(value: float, reference: float) -> float:
    """Add whole turns to ``value`` to bring it nearest ``reference``."""
    return value + full_turn * round((reference - value) / full_turn)


class Ur7eIk:
    """Pose-to-joints solver bounded by joint limits and the workspace.

    Args:
        lower_deg: Six lowest allowed joint angles, degrees.
        upper_deg: Six highest allowed joint angles, degrees.
        workspace: Box the TCP and arm must stay inside; None skips
            the check.
        tcp_offset_m: TCP position in the flange frame, metres.
    """

    def __init__(
        self,
        lower_deg: Sequence[float],
        upper_deg: Sequence[float],
        workspace: Workspace | None = None,
        tcp_offset_m: Sequence[float] = default_tcp_offset_m,
    ) -> None:
        self.lower_deg = np.asarray(lower_deg, dtype=np.float64)
        self.upper_deg = np.asarray(upper_deg, dtype=np.float64)
        if self.lower_deg.shape != (joint_count,) or (
            self.upper_deg.shape != (joint_count,)
        ):
            raise ValueError(f"joint bounds need {joint_count} values each")
        self.workspace = workspace
        self.tcp_offset_m = tuple(float(v) for v in tcp_offset_m)
        self._tool_inverse = np.linalg.inv(_tool(self.tcp_offset_m))

    def candidates(
        self, target_tcp: npt.NDArray[np.float64]
    ) -> list[npt.NDArray[np.float64]]:
        """All polished closed-form solutions in radians (unwrapped)."""
        target_flange = target_tcp @ self._tool_inverse
        found = []
        for raw in _closed_form(target_flange):
            joints = _polish(np.asarray(raw), target_flange)
            position, angle = pose_error(flange_pose(joints), target_flange)
            if position <= position_tolerance_m and (
                angle <= orientation_tolerance_rad
            ):
                found.append(joints)
        return found

    def solve(
        self,
        target_tcp: npt.NDArray[np.float64],
        seed_deg: Sequence[float],
    ) -> npt.NDArray[np.float64]:
        """Joint angles (degrees) reaching ``target_tcp``, nearest the seed.

        Args:
            target_tcp: 4 x 4 base-to-TCP target.
            seed_deg: Six reference joint angles in degrees, usually the
                current or previous configuration.

        Returns:
            Six joint angles in degrees.

        Raises:
            IkError: If no solution exists, or none is inside the joint
                bounds and the workspace.
        """
        seed = np.asarray(seed_deg, dtype=np.float64)[:joint_count]
        raw = self.candidates(target_tcp)
        if not raw:
            raise IkError("pose is out of reach of the UR7e")
        reasons = []
        best: npt.NDArray[np.float64] | None = None
        best_distance = math.inf
        for joints_rad in raw:
            joints = np.degrees(
                [
                    _nearest_turn(float(value), math.radians(reference))
                    for value, reference in zip(joints_rad, seed, strict=True)
                ]
            )
            outside = np.flatnonzero(
                (joints < self.lower_deg) | (joints > self.upper_deg)
            )
            if outside.size:
                index = int(outside[0])
                reasons.append(
                    f"joint{index + 1}={joints[index]:.1f} deg outside "
                    f"[{self.lower_deg[index]:.1f}, "
                    f"{self.upper_deg[index]:.1f}]"
                )
                continue
            if self.workspace is not None:
                reason = self.workspace.violation(joints)
                if reason is not None:
                    reasons.append(reason)
                    continue
            distance = float(np.max(np.abs(joints - seed)))
            if distance < best_distance:
                best, best_distance = joints, distance
        if best is None:
            detail = "; ".join(sorted(set(reasons)))
            raise IkError(f"{len(raw)} solution(s), none allowed: {detail}")
        return best
