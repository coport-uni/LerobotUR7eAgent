"""Inspect Robots embodiment ``ur7e`` around LeRobot's ``ur7e_follower``.

Every motion, including the agent's, goes through
``Ur7eFollower.send_action`` (spec 3.1), so the joint-limit clip, the
1 deg per tick step clip and the command-gap watchdog of Phase 1 stay
in force under every guard above them.
"""

import math
import os
import time
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import numpy.typing as npt
from inspect_robots import (
    Action,
    ActionSemantics,
    Box,
    CameraSpec,
    EmbodimentBase,
    EmbodimentInfo,
    HealthCheck,
    HealthReport,
    Observation,
    ObservationSpace,
    Scene,
    StateField,
    StateSpec,
    StepResult,
)
from inspect_robots.conformance import DeviceSlot
from inspect_robots.embodiment import SELF_PACED
from inspect_robots.guard import GuardContribution
from lerobot.cameras.opencv import OpenCVCameraConfig
from lerobot.robots import make_robot_from_config
from lerobot_robot_ur7e import Ur7eFollower, Ur7eFollowerConfig

from .workspace import Workspace, WorkspaceGuard

joint_labels = tuple(f"joint{index}" for index in range(1, 7))
dim_labels = (*joint_labels, "gripper")
state_key = "joint_pos"

# User decision 2026-12-01: home is the bench pose, the declared range
# is home +/-45 deg, which the agent turns into 9 deg/s
# (max_speed_frac 0.1 of the range per second).
default_home_deg = "27.30,-92.27,-72.03,-81.83,91.21,2.84"
default_range_deg = 45.0
hardware_limit_deg = 360.0
bound_decimals = 2
gripper_low, gripper_high = 0.0, 100.0
# Declared gripper step per tick. Without it the agent paces the gripper
# like a joint (0.0045 of its range per tick), so a full opening took
# 214 ticks and broke the 10 s per-call cap (B09 attempt 1). 5 per tick
# opens it in about a second, close to the Hand-E's own speed.
gripper_max_step = 5.0

control_hz = 20.0
# The main RTSP stream. The 640 x 480 sub stream is the same 16:9 view
# squeezed into 4:3, which distorts directions for the agent.
camera_height, camera_width = 720, 1280
# Moving home is a controller moveJ, kept slow (about 11 deg/s).
home_speed_rad_s = 0.2
home_accel_rad_s2 = 0.5
home_tolerance_deg = 0.5
# After a stop is released, the rest of the interrupted move is dropped
# (held) until the agent's next call, recognised by this gap between
# steps (it thinks for seconds; a move or sleep steps every 50 ms).
new_call_gap_s = 1.0
# Then the arm slews to the commanded pose no faster than the agent's
# own speed (ur7e_agent max_speed_frac 0.09 of the range per second),
# not at the follower's 20 deg/s catch-up, since the agent's held
# setpoint for joints it did not name is still the pre-stop target.
resume_speed_frac = 0.09
robot_mode_running = 7
safety_mode_normal = 1
health_rtde_hz = 125.0

docs_template = """\
UR7e 6-axis arm with a Robotiq Hand-E gripper, mounted on a table.
Joints, base to tool: joint1 base (positive = counter-clockwise seen
from above), joint2 shoulder, joint3 elbow, joint4 wrist 1, joint5
wrist 2, joint6 wrist 3 (tool roll). Angles are absolute degrees; the
state `joint_pos` is [joint1..joint6, gripper].
Gripper: 0 = closed, 100 = fully open (about 50 mm stroke).
Home pose: {home}. Each joint may move +/-{span:.0f} deg from home.
Workspace: the tool tip must stay inside x {ws.x_low:.2f}..{ws.x_high:.2f},
y {ws.y_low:.2f}..{ws.y_high:.2f}, z {ws.z_low:.2f}..{ws.z_high:.2f} m in
the base frame (z = 0 is the table surface); elbow and wrists stay
above z {ws.arm_z_low:.2f} m. Moves that leave it are refused before
they start. At home the tool tip is near x 0.59,
y 0.16, z 0.48 m.
Cameras: top_left, top_right and top_mid are fixed ceiling cameras
looking down at the table; none is on the wrist. In top_left, a
positive joint1 move swings the arm towards the top of the image.
Stops: a collision or excess force puts the controller in a protective
stop; the arm then ignores commands. A `controller:` line under the
state reports it and whether it was released. After a release the arm
holds where it stopped until your next call, then moves at the normal
speed.
Tracking: the readback trails the setpoint by about 0.15 s (about
1.3 deg right after a full-speed move); sleep 1 s before judging
whether a move arrived instead of commanding it again.
"""


def _as_bool(value: bool | str) -> bool:
    # -E key=value arrives as text; "false" must not read as True.
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    return bool(value)


def _parse_joints(text: str, name: str = "home_deg") -> list[float]:
    values = [float(part) for part in text.split(",")]
    if len(values) != len(joint_labels):
        raise ValueError(
            f"{name} needs {len(joint_labels)} comma-separated values, "
            f"got {len(values)}"
        )
    return values


class Ur7eEmbodiment(EmbodimentBase):
    """Real UR7e as an Inspect Robots embodiment.

    The constructor touches no hardware (``inspect-robots doctor``
    builds and closes it); the robot is connected in :meth:`reset`.

    Args:
        ip_address: Robot controller address.
        home_deg: Six comma-separated home joint angles in degrees.
        range_deg: Declared travel either side of home, per joint.
        top_left: Video device of the top-left camera.
        top_right: Video device of the top-right camera.
        top_mid: Video device of the top-middle camera.
        operator_gate: Ask the operator to confirm before moving home.
        tcp_z_low: Lowest TCP height above the table, metres. 0.10 by
            default; lowered for grasping (B09, user decision). Pass the
            same value to ``ur7e_agent`` with ``-P tcp_z_low=...``.
        robot_id: LeRobot calibration id of the follower.
        auto_recover: Unlock a protective stop and continue (the
            follower's ``auto_recover``); off by default, so a stop
            waits for the operator.
        max_recoveries: Most automatic unlocks per trial; 0 (default)
            means no limit, each unlock is counted and reported.
        joint_limits_lower: Six comma-separated follower joint limits
            in degrees, the same ``joint_limits_lower`` a LeRobot tool
            takes, so both paths can share one limit (spec C03). Empty
            keeps the follower default.
        joint_limits_upper: As ``joint_limits_lower``, upper limits.
    """

    DEVICE_SLOTS = (
        DeviceSlot("top_left", "v4l2", "top-left ceiling camera"),
        DeviceSlot("top_right", "v4l2", "top-right ceiling camera"),
        DeviceSlot("top_mid", "v4l2", "top-middle ceiling camera"),
    )

    def __init__(
        self,
        ip_address: str = "192.168.1.238",
        home_deg: str = default_home_deg,
        range_deg: float = default_range_deg,
        top_left: str = "/dev/video18",
        top_right: str = "/dev/video19",
        top_mid: str = "/dev/video20",
        operator_gate: bool = True,
        robot_id: str = "bench",
        tcp_z_low: float = 0.10,
        auto_recover: bool = False,
        max_recoveries: int = 0,
        joint_limits_lower: str = "",
        joint_limits_upper: str = "",
    ) -> None:
        self.home_deg = _parse_joints(str(home_deg))
        self.workspace = self._make_workspace(float(tcp_z_low))
        reason = self.workspace.violation(self.home_deg)
        if reason is not None:
            raise ValueError(f"home pose outside the workspace: {reason}")
        self.ip_address = ip_address
        self.operator_gate = operator_gate
        self.camera_devices = {
            "top_left": top_left,
            "top_right": top_right,
            "top_mid": top_mid,
        }
        self.robot_config = Ur7eFollowerConfig(
            ip_address=ip_address,
            id=robot_id,
            control_hz=control_hz,
            auto_recover=_as_bool(auto_recover),
            max_recoveries=int(max_recoveries),
            **{
                name: _parse_joints(str(text), name)
                for name, text in (
                    ("joint_limits_lower", joint_limits_lower),
                    ("joint_limits_upper", joint_limits_upper),
                )
                if str(text).strip()
            },
            cameras={
                name: OpenCVCameraConfig(
                    index_or_path=Path(device),
                    width=camera_width,
                    height=camera_height,
                    fps=int(control_hz),
                    backend=cv2.CAP_V4L2,
                )
                for name, device in self.camera_devices.items()
            },
        )
        self.robot: Ur7eFollower | None = None
        self._session: Any = None
        self._next_tick: float | None = None
        self._stops_seen = 0
        self._stop_hold = False
        self._slewing = False
        self._last_sent: npt.NDArray[np.float64] | None = None
        self._last_step_time: float | None = None

        span = float(range_deg)
        self.resume_step_deg = 2.0 * span * resume_speed_frac / control_hz
        # Rounded so a bound the agent reads back (e.g. -137.27) is
        # inside it, not 1e-14 outside (B05 first run).
        low = [
            round(max(-hardware_limit_deg, h - span), bound_decimals)
            for h in self.home_deg
        ]
        high = [
            round(min(hardware_limit_deg, h + span), bound_decimals)
            for h in self.home_deg
        ]
        home_text = ", ".join(f"{h:.1f}" for h in self.home_deg)
        self.info = EmbodimentInfo(
            name="ur7e",
            action_space=Box(
                shape=(len(dim_labels),),
                low=np.array([*low, gripper_low]),
                high=np.array([*high, gripper_high]),
                semantics=ActionSemantics(
                    control_mode="joint_pos",
                    gripper="continuous",
                    frame="base",
                    dim_labels=dim_labels,
                    max_step=(*(None,) * len(joint_labels), gripper_max_step),
                ),
            ),
            observation_space=ObservationSpace(
                cameras=tuple(
                    CameraSpec(name, camera_height, camera_width)
                    for name in self.camera_devices
                ),
                state=StateSpec(
                    (StateField(state_key, (len(dim_labels),), unit="deg"),)
                ),
            ),
            control_hz=control_hz,
            is_simulated=False,
            capabilities=frozenset({SELF_PACED}),
            docs=docs_template.format(
                home=home_text, span=span, ws=self.workspace
            ),
        )

    # -- optional hooks ------------------------------------------------

    def _make_workspace(self, tcp_z_low: float) -> Workspace:
        """The TCP box for this embodiment; subclasses may narrow it."""
        return Workspace(z_low=tcp_z_low)

    def connect_operator_session(self, session: Any) -> None:
        """Keep the CLI's operator session for the readiness gate."""
        self._session = session

    def contribute_guards(self, action_space: Box) -> GuardContribution:
        """Add the workspace box as a per-action backstop guard."""
        return GuardContribution(
            guards=(("ur7e-workspace", WorkspaceGuard(self.workspace)),)
        )

    def health(self) -> HealthReport:
        """Check the controller state and the camera devices."""
        from rtde_receive import RTDEReceiveInterface

        checks = []
        try:
            receive = RTDEReceiveInterface(self.ip_address, health_rtde_hz)
            try:
                robot_mode = receive.getRobotMode()
                safety_mode = receive.getSafetyMode()
            finally:
                receive.disconnect()
            checks.append(
                HealthCheck(
                    "robot running",
                    robot_mode == robot_mode_running,
                    f"robot mode {robot_mode}",
                )
            )
            checks.append(
                HealthCheck(
                    "safety normal",
                    safety_mode == safety_mode_normal,
                    f"safety mode {safety_mode}",
                )
            )
        except RuntimeError as exc:
            checks.append(HealthCheck("rtde reachable", False, str(exc)))
        for name, device in self.camera_devices.items():
            checks.append(
                HealthCheck(f"camera {name}", os.path.exists(device), device)
            )
        return HealthReport(checks=tuple(checks))

    # -- protocol ------------------------------------------------------

    def reset(self, scene: Scene, *, seed: int | None = None) -> Observation:
        """Connect, confirm with the operator, move home, observe.

        Args:
            scene: The trial's scene; its instruction is passed on.
            seed: Unused; the real cell cannot be reseeded.

        Returns:
            The first observation at the home pose.
        """
        if self.robot is None:
            robot = make_robot_from_config(self.robot_config)
            robot.connect()
            self.robot = robot
        self._confirm_ready()
        self._move_home()
        self._next_tick = None
        self._stops_seen = self.robot.stop_report.stops
        self._stop_hold = self._slewing = False
        self._last_sent = None
        self._last_step_time = None
        return self._observe(scene.instruction)

    def step(self, action: Action) -> StepResult:
        """Send one absolute target and wait out the 20 Hz tick.

        Args:
            action: Seven values, joints in degrees and gripper 0-100.

        Returns:
            The observation after the tick; ``info["sent"]`` is the
            target actually streamed after the follower's clipping.
        """
        assert self.robot is not None, "reset() first"
        data = self._after_stop(np.asarray(action.data, dtype=np.float64))
        command = {
            f"{label}.pos": float(value)
            for label, value in zip(dim_labels, data, strict=True)
        }
        self._wait_tick()
        sent = self.robot.send_action(command)
        self._last_sent = data
        self._last_step_time = time.monotonic()
        streamed = [float(sent[f"{label}.pos"]) for label in dim_labels]
        return StepResult(
            observation=self._observe(None), info={"sent": streamed}
        )

    def close(self) -> None:
        """Stop streaming and release the robot."""
        if self.robot is not None:
            try:
                self.robot.hold()
            finally:
                self.robot.disconnect()
                self.robot = None

    # -- helpers -------------------------------------------------------

    def _confirm_ready(self) -> None:
        if not self.operator_gate:
            return
        prompt = (
            "UR7e: clear the cell, keep the e-stop in reach, then press "
            "Enter to move home and start: "
        )
        if self._session is not None:
            self._session.gate(prompt)
        else:
            input(prompt)

    def _move_home(self) -> None:
        assert self.robot is not None and self.robot.driver is not None
        # End any servo session (moveJ refuses to run inside one).
        self.robot.hold()
        joints = self.robot.get_observation()
        error = max(
            abs(joints[f"{label}.pos"] - target)
            for label, target in zip(joint_labels, self.home_deg, strict=True)
        )
        if error > home_tolerance_deg:
            self.robot.driver.move_j(
                [math.radians(value) for value in self.home_deg],
                speed=home_speed_rad_s,
                accel=home_accel_rad_s2,
            )
        # Re-anchor the follower's step clip on the measured pose.
        self.robot.hold()

    def _wait_tick(self) -> None:
        # Never send two targets less than one period apart: the agent
        # sizes each waypoint for exactly one period, so catching up
        # after a late tick would exceed its speed limit (B03).
        period = 1.0 / control_hz
        if self._next_tick is not None:
            delay = self._next_tick - time.monotonic()
            if delay > 0:
                time.sleep(delay)
        self._next_tick = time.monotonic() + period

    def _observe(self, instruction: str | None) -> Observation:
        assert self.robot is not None
        raw = self.robot.get_observation()
        state = np.array(
            [float(raw[f"{label}.pos"]) for label in dim_labels],
            dtype=np.float64,
        )
        return Observation(
            images={name: raw[name] for name in self.camera_devices},
            state={state_key: state},
            instruction=instruction,
            extra=self._stop_extra(),
        )

    def _after_stop(
        self, target: npt.NDArray[np.float64]
    ) -> npt.NDArray[np.float64]:
        """Hold, then slew, after a controller stop (see constants)."""
        assert self.robot is not None
        report = self.robot.stop_report
        if report.active or report.stops != self._stops_seen:
            self._stops_seen = report.stops
            self._stop_hold, self._slewing = True, False
        if self._last_sent is None:
            return target
        if self._stop_hold:
            gap = time.monotonic() - (self._last_step_time or 0.0)
            if report.active or gap < new_call_gap_s:
                held = self._measured_state()
                held[-1] = self._last_sent[-1]
                return held
            self._stop_hold, self._slewing = False, True
            self._last_sent = self._measured_state()
        if self._slewing:
            joints = slice(0, len(joint_labels))
            step = target[joints] - self._last_sent[joints]
            limited = np.clip(step, -self.resume_step_deg, self.resume_step_deg)
            if np.array_equal(step, limited):
                self._slewing = False
            target = target.copy()
            target[joints] = self._last_sent[joints] + limited
        return target

    def _measured_state(self) -> npt.NDArray[np.float64]:
        # Joints only (no camera read); the gripper slot is filled by
        # the caller from the last command.
        assert self.robot is not None and self.robot.driver is not None
        joints = np.degrees(self.robot.driver.joints())
        gripper = 0.0 if self._last_sent is None else self._last_sent[-1]
        return np.array([*joints, gripper], dtype=np.float64)

    def _stop_extra(self) -> dict[str, Any]:
        # The agent renders extra["motion_report"]["lines"] under the
        # state. Without it a stop only shows as frozen readbacks, which
        # the B09 agent took for a thermal hold.
        assert self.robot is not None
        report = self.robot.stop_report
        if report.stops == 0:
            return {}
        if report.active:
            line = (
                "controller: STOPPED; motion commands are not executed "
                f"until it is released. {report.note}."
            )
        else:
            line = (
                f"controller: {report.stops} stop(s) this trial, "
                f"{report.recoveries} unlocked automatically; now "
                f"running. Last event: {report.note}. The rest of the "
                "move that was interrupted was dropped. A protective "
                "stop usually means the arm pushed against something: "
                "back off, and name all six joints (targets near the "
                "readback) in the next move_joints, because joints you "
                "leave out still hold the pre-stop target."
            )
        return {"motion_report": {"lines": [line]}}
