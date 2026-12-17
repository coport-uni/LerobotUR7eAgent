"""HTTP IK server speaking CaP-X's PyRoKi ``/ik`` protocol for the UR7e.

The ``capx`` policy sends ``{"target_pose_wxyz_xyz": [w, x, y, z, px,
py, pz], "prev_cfg": [...] | null}`` and reads ``joint_positions``. This
server answers in degrees at the Hand-E tip, inside the same joint
bounds (home +/- range) and workspace box as the ``ur7e_capx`` embodiment,
so a target the robot would refuse is refused here first, with the
reason in the HTTP 422 body that the policy shows the model.

``prev_cfg`` is the previous answer of the same trial; at a trial start
it is null and the home pose is the seed, because every trial starts at
home. Run with ``ur7e-ik-server`` (default 127.0.0.1:8116).
"""

import argparse
import json
import logging
from collections.abc import Sequence
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import numpy as np
from inspect_robots_ur7e.embodiment import (
    default_range_deg,
    hardware_limit_deg,
)
from inspect_robots_ur7e.kinematics import joint_count

from .embodiment import (
    StartBoxGuard,
    capx_workspace,
    capx_z_m,
    default_capx_home_deg,
)
from .ik import IkError, Ur7eIk, pose_from_wxyz_xyz, tcp_pose

default_host = "127.0.0.1"
default_port = 8116
pose_length = 7
logger = logging.getLogger(__name__)


def joint_bounds(
    home_deg: Sequence[float], range_deg: float
) -> tuple[list[float], list[float]]:
    """Joint bounds the ``ur7e`` embodiment declares: home +/- range."""
    lower = [max(-hardware_limit_deg, h - range_deg) for h in home_deg]
    upper = [min(hardware_limit_deg, h + range_deg) for h in home_deg]
    return lower, upper


def solve_request(
    body: dict[str, Any],
    solver: Ur7eIk,
    home_deg: Sequence[float],
    box: StartBoxGuard | None = None,
) -> dict[str, Any]:
    """Answer one ``/ik`` request body.

    Raises:
        IkError: If the body is malformed or no allowed solution exists.
    """
    pose = body.get("target_pose_wxyz_xyz")
    if not isinstance(pose, list) or len(pose) != pose_length:
        raise IkError(
            f"target_pose_wxyz_xyz needs {pose_length} numbers "
            "[w, x, y, z, px, py, pz]"
        )
    seed = body.get("prev_cfg") or list(home_deg)
    if len(seed) < joint_count:
        raise IkError(f"prev_cfg needs {joint_count} joint values")
    target = pose_from_wxyz_xyz(pose[:4], pose[4:])
    joints = solver.solve(target, [float(v) for v in seed[:joint_count]])
    if box is not None:
        reason = box.violation(joints)
        if reason is not None:
            raise IkError(reason)
    return {"joint_positions": [round(float(v), 6) for v in joints]}


def make_handler(
    solver: Ur7eIk,
    home_deg: Sequence[float],
    box: StartBoxGuard | None = None,
) -> type[BaseHTTPRequestHandler]:
    """Request handler class bound to one solver."""

    class IkHandler(BaseHTTPRequestHandler):
        def _reply(self, status: HTTPStatus, payload: dict[str, Any]) -> None:
            data = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:  # noqa: N802 (http.server API)
            if self.path == "/health":
                self._reply(HTTPStatus.OK, {"status": "ok"})
            else:
                self._reply(HTTPStatus.NOT_FOUND, {"detail": "not found"})

        def do_POST(self) -> None:  # noqa: N802 (http.server API)
            if self.path != "/ik":
                self._reply(HTTPStatus.NOT_FOUND, {"detail": "not found"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length) or b"{}")
                if not isinstance(body, dict):
                    raise IkError("request body must be a JSON object")
                self._reply(
                    HTTPStatus.OK, solve_request(body, solver, home_deg, box)
                )
            except (IkError, ValueError, TypeError) as exc:
                self._reply(
                    HTTPStatus.UNPROCESSABLE_ENTITY,
                    {"detail": f"UR7e IK: {exc}"},
                )

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            logger.info("%s %s", self.address_string(), format % args)

    return IkHandler


def build_server(
    host: str = default_host,
    port: int = default_port,
    home_deg: Sequence[float] | None = None,
    range_deg: float = default_range_deg,
    tcp_z_low: float = capx_z_m[0],
    box_m: float = 0.0,
) -> ThreadingHTTPServer:
    """Create (but do not start) the IK server.

    ``box_m`` > 0 also refuses targets whose TCP leaves +/-``box_m``
    around the home TCP, matching the embodiment's box guard, so such
    a target is refused before any motion instead of at the boundary.
    """
    home = list(
        home_deg
        if home_deg is not None
        else [float(v) for v in default_capx_home_deg.split(",")]
    )
    lower, upper = joint_bounds(home, range_deg)
    workspace = capx_workspace(tcp_z_low)
    solver = Ur7eIk(lower, upper, workspace)
    box = None
    if box_m > 0:
        center = tcp_pose(home, workspace.tcp_offset_m)[:3, 3]
        box = StartBoxGuard(center, box_m, workspace.tcp_offset_m)
    return ThreadingHTTPServer((host, port), make_handler(solver, home, box))


def main() -> None:
    """Command-line entry point ``ur7e-ik-server``."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", default=default_host)
    parser.add_argument("--port", type=int, default=default_port)
    parser.add_argument(
        "--home-deg",
        default=default_capx_home_deg,
        help="six comma-separated home joint angles, degrees",
    )
    parser.add_argument("--range-deg", type=float, default=default_range_deg)
    parser.add_argument("--tcp-z-low", type=float, default=capx_z_m[0])
    parser.add_argument(
        "--box-m",
        type=float,
        default=0.0,
        help="refuse TCP targets beyond this from the home TCP (0 = off)",
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    home = [float(v) for v in np.asarray(args.home_deg.split(","), float)]
    server = build_server(
        args.host,
        args.port,
        home,
        args.range_deg,
        args.tcp_z_low,
        args.box_m,
    )
    logger.info("UR7e IK server on %s:%d", args.host, args.port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
