"""Spec A3: the UR7e IK solver and its CaP-X-compatible HTTP server."""

import math
import threading
from collections.abc import Iterator

import numpy as np
import pytest
from inspect_robots_capx._servers import PyrokiClient
from inspect_robots_ur7e.embodiment import default_range_deg
from inspect_robots_ur7e.kinematics import frame_points
from inspect_robots_ur7e.workspace import Workspace
from inspect_robots_ur7e_capx.embodiment import default_capx_home_deg
from inspect_robots_ur7e_capx.ik import (
    IkError,
    Ur7eIk,
    pose_error,
    pose_from_wxyz_xyz,
    tcp_pose,
)
from inspect_robots_ur7e_capx.ik_server import build_server, joint_bounds

home = [float(v) for v in default_capx_home_deg.split(",")]
random_poses = 2000
max_position_error_m = 1e-4  # spec A3: under 0.1 mm
max_orientation_error_deg = 0.01  # spec A3: under 0.01 degree
seed_tolerance_deg = 1e-3
step_m = 0.05  # the 50 mm box of spec A4 / C1
arm_dof = 6
request_timeout_s = 5.0


def _rotation_to_wxyz(rotation: np.ndarray) -> np.ndarray:
    w = math.sqrt(max(0.0, 1.0 + np.trace(rotation))) / 2.0
    x = math.copysign(
        math.sqrt(
            max(0.0, 1 + rotation[0, 0] - rotation[1, 1] - rotation[2, 2])
        )
        / 2,
        rotation[2, 1] - rotation[1, 2],
    )
    y = math.copysign(
        math.sqrt(
            max(0.0, 1 - rotation[0, 0] + rotation[1, 1] - rotation[2, 2])
        )
        / 2,
        rotation[0, 2] - rotation[2, 0],
    )
    z = math.copysign(
        math.sqrt(
            max(0.0, 1 - rotation[0, 0] - rotation[1, 1] + rotation[2, 2])
        )
        / 2,
        rotation[1, 0] - rotation[0, 1],
    )
    return np.array([w, x, y, z])


def test_forward_matches_existing_kinematics() -> None:
    rng = np.random.default_rng(1)
    for _ in range(50):
        joints = rng.uniform(-180, 180, 6)
        np.testing.assert_allclose(
            tcp_pose(joints)[:3, 3], frame_points(joints)[-1], atol=1e-12
        )


def test_round_trip_recovers_pose_and_seed() -> None:
    rng = np.random.default_rng(0)
    solver = Ur7eIk([-360.0] * 6, [360.0] * 6)
    worst_position, worst_angle = 0.0, 0.0
    for _ in range(random_poses):
        joints = rng.uniform(-180, 180, 6)
        target = tcp_pose(joints)
        solved = solver.solve(target, joints)
        position, angle = pose_error(tcp_pose(solved), target)
        worst_position = max(worst_position, position)
        worst_angle = max(worst_angle, angle)
        np.testing.assert_allclose(solved, joints, atol=seed_tolerance_deg)
    print(
        f"{random_poses} poses: worst {worst_position * 1000:.6f} mm, "
        f"{math.degrees(worst_angle):.6f} deg"
    )
    assert worst_position < max_position_error_m
    assert math.degrees(worst_angle) < max_orientation_error_deg


def test_nearest_branch_is_chosen() -> None:
    solver = Ur7eIk([-360.0] * 6, [360.0] * 6)
    target = tcp_pose(home)
    assert len(solver.candidates(target)) >= 2
    np.testing.assert_allclose(
        solver.solve(target, home), home, atol=seed_tolerance_deg
    )


def test_out_of_reach_and_out_of_workspace_are_refused() -> None:
    lower, upper = joint_bounds(home, default_range_deg)
    solver = Ur7eIk(lower, upper, Workspace())
    far = pose_from_wxyz_xyz([1, 0, 0, 0], [2.0, 0.0, 0.5])
    with pytest.raises(IkError, match="out of reach"):
        solver.solve(far, home)
    below_table = tcp_pose(home).copy()
    below_table[2, 3] = 0.02
    with pytest.raises(IkError, match="none allowed"):
        solver.solve(below_table, home)


@pytest.fixture()
def server_url() -> Iterator[str]:
    server = build_server("127.0.0.1", 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()


@pytest.mark.parametrize("axis", [0, 1, 2])
@pytest.mark.parametrize("sign", [1, -1])
def test_plugin_client_reaches_50mm_targets(
    server_url: str, axis: int, sign: int
) -> None:
    client = PyrokiClient(server_url, request_timeout_s=request_timeout_s)
    start = tcp_pose(home)
    target = start.copy()
    target[axis, 3] += sign * step_m
    joints = client.solve_ik(
        target[:3, 3], _rotation_to_wxyz(target[:3, :3]), arm_dof
    )
    position, angle = pose_error(tcp_pose(joints), target)
    assert position < max_position_error_m
    assert math.degrees(angle) < max_orientation_error_deg
    assert np.max(np.abs(joints - np.asarray(home))) < default_range_deg
    client.close()


def test_plugin_client_sees_refusal_reason(server_url: str) -> None:
    client = PyrokiClient(server_url, request_timeout_s=request_timeout_s)
    with pytest.raises(ConnectionError, match="UR7e IK"):
        client.solve_ik(np.array([2.0, 0.0, 0.5]), np.array([1, 0, 0, 0]), 6)
    client.close()


def test_box_option_refuses_targets_beyond_the_box() -> None:
    server = build_server("127.0.0.1", 0, box_m=step_m)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_address[1]}"
    client = PyrokiClient(url, request_timeout_s=request_timeout_s)
    start = tcp_pose(home)
    quaternion = _rotation_to_wxyz(start[:3, :3])
    try:
        inside = start[:3, 3] + np.array([0.04, 0.0, 0.0])
        client.solve_ik(inside, quaternion, arm_dof)
        outside = start[:3, 3] + np.array([0.0, 0.0, 0.06])
        with pytest.raises(ConnectionError, match="test box"):
            client.solve_ik(outside, quaternion, arm_dof)
    finally:
        client.close()
        server.shutdown()
        server.server_close()
