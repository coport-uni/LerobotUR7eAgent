"""LeRobot ``Robot`` for the UR7e, wrapping URRobotController.

Joint targets arrive as absolute degrees at ``control_hz`` and are
streamed to the controller with servoJ. Every limit check lives here so
that VLA policies, teleoperation and the LLM agent pass the same checks
(spec section 2.1, principle 2).
"""

import fcntl
import logging
import math
import os
import sys
import time
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import TextIO

from lerobot.cameras import make_cameras_from_configs
from lerobot.lerobot_types import RobotAction, RobotObservation
from lerobot.robots.robot import Robot
from lerobot.utils.decorators import (
    check_if_already_connected,
    check_if_not_connected,
)
from URRobotController import (
    ConnectionFailedError,
    ModeConflictError,
    MotionError,
    ProgramError,
    ProtectiveStopError,
    URRobotController,
    WorkCellError,
)

from .config_ur7e_follower import Ur7eFollowerConfig, joint_names

logger = logging.getLogger(__name__)

# Hand-E calibrated end stops (URRobotController V3): POS 3 is fully
# open and POS 249 fully closed. gripper.pos maps 100 -> 3, 0 -> 249.
gripper_raw_open = 3
gripper_raw_closed = 249
gripper_percent_max = 100.0

# A repeated warning is logged at most this often.
warning_interval_s = 2.0
# An unlock the controller refused is retried at most this often; the
# Dashboard answers each attempt, so retrying every 50 ms tick would
# flood it while the operator inspects the cell.
unlock_retry_interval_s = 1.0
# The only safety status an automatic unlock may release. Emergency and
# safeguard stops need a person at the cell.
unlockable_status = "PROTECTIVE_STOP"
# A stop kills the control script before RTDE raises its stop flag, so
# a servoJ refused in that gap is checked against the flag this long.
stop_confirm_timeout_s = 0.5
stop_confirm_poll_s = 0.02


@dataclass
class StopReport:
    """What the follower knows about controller stops this connection.

    Attributes:
        active: A stop blocks motion right now.
        status: Last safety status read from the Dashboard while
            stopped, such as ``Safetystatus: PROTECTIVE_STOP``; empty
            until the first stop.
        stops: Stops seen since connecting (each counted once).
        recoveries: Stops this follower unlocked automatically.
        note: One-line account of the last stop event, for logs and
            for an LLM policy that only sees readbacks.
    """

    active: bool = False
    status: str = ""
    stops: int = 0
    recoveries: int = 0
    note: str = ""


class StartPoseError(ValueError):
    """The first action after connecting is too far from the robot."""


class RobotBusyError(ConnectionError):
    """Another follower on this host holds the robot."""


class Ur7eFollower(Robot):
    """UR7e as a position-action LeRobot robot.

    Observation: ``joint1.pos`` .. ``joint6.pos`` in degrees,
    ``gripper.pos`` 0 closed to 100 open, and one RGB image per camera
    under its short name. Action: the same joint and gripper keys as
    absolute targets. The TCP pose is not observed, keeping the state
    vector 7-dimensional; read it with :meth:`get_tcp_pose`.
    """

    config_class = Ur7eFollowerConfig
    name = "ur7e_follower"
    # hold() stops the servo; the UR controller then holds the pose.
    supports_command_hold = True

    def __init__(self, config: Ur7eFollowerConfig):
        super().__init__(config)
        self.config = config
        self.cameras = make_cameras_from_configs(config.cameras)
        self.driver: URRobotController | None = None
        self._last_command_deg: list[float] | None = None
        self._first_action = True
        self._last_joints_deg: list[float] | None = None
        self._last_gripper_percent = 0.0
        self._last_warning: dict[str, float] = {}
        self.stop_report = StopReport()
        self._last_unlock_attempt = 0.0
        self._lock_file: TextIO | None = None

    # -- features -------------------------------------------------------

    @property
    def _motors_ft(self) -> dict[str, type]:
        features = {f"{name}.pos": float for name in joint_names}
        if self.config.gripper_enabled:
            features["gripper.pos"] = float
        return features

    @property
    def _cameras_ft(self) -> dict[str, tuple]:
        return {
            name: (cfg.height, cfg.width, 3)
            for name, cfg in self.config.cameras.items()
        }

    @cached_property
    def observation_features(self) -> dict[str, type | tuple]:
        return {**self._motors_ft, **self._cameras_ft}

    @cached_property
    def action_features(self) -> dict[str, type]:
        return self._motors_ft

    # -- lifecycle ------------------------------------------------------

    @property
    def is_connected(self) -> bool:
        return self.driver is not None and all(
            cam.is_connected for cam in self.cameras.values()
        )

    @property
    def is_calibrated(self) -> bool:
        # Absolute encoders; there is nothing to calibrate.
        return True

    def calibrate(self) -> None:
        """Nothing to do: the UR7e has absolute joint encoders."""

    def configure(self) -> None:
        """Nothing to do: limits are applied in :meth:`send_action`."""

    @check_if_already_connected
    def connect(self, calibrate: bool = True) -> None:
        """Connect the controller, the gripper and the cameras.

        RTDE control is taken lazily on the first action, so connecting
        does not take the robot from the pendant.

        Args:
            calibrate: Ignored; kept for the ``Robot`` interface.

        Raises:
            RobotBusyError: If another follower on this host (a
                ``lerobot-*`` tool or the LLM agent) holds the robot.
                Only one may own RTDE control (spec 2.2), and a second
                control client would cut off the first mid-motion, so
                the newcomer is refused before it opens any connection.
            ModeConflictError: If the pendant is in local control.
            ConnectionFailedError: If RTDE or the Dashboard is down.
        """
        self._lock_file = self._take_robot_lock()
        try:
            self._connect_driver()
        except BaseException:
            self._release_robot_lock()
            raise
        logger.info("%s connected", self)

    def _take_robot_lock(self) -> TextIO:
        """Hold this robot's lock file for the life of the connection.

        ``flock`` is released by the kernel when the process exits, so a
        crashed run never leaves the robot locked.
        """
        lock_path = (
            Path(self.config.lock_dir)
            / f"ur7e_follower_{self.config.ip_address}.lock"
        )
        handle = lock_path.open("a+")
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            handle.seek(0)
            owner = handle.read().strip() or "an unknown process"
            handle.close()
            raise RobotBusyError(
                f"{self.config.ip_address} is held by another "
                f"ur7e_follower ({owner}); only one may drive the robot, "
                "stop that one first"
            ) from None
        handle.seek(0)
        handle.truncate()
        handle.write(f"pid {os.getpid()}, {Path(sys.argv[0]).name}")
        handle.flush()
        return handle

    def _release_robot_lock(self) -> None:
        if self._lock_file is not None:
            fcntl.flock(self._lock_file, fcntl.LOCK_UN)
            self._lock_file.close()
            self._lock_file = None

    def _connect_driver(self) -> None:
        driver = URRobotController(
            self.config.ip_address,
            rtde_frequency=self.config.rtde_frequency,
            use_ext_urcap=self.config.use_ext_urcap,
            polyscope_x=self.config.polyscope_x,
            gripper_enabled=self.config.gripper_enabled,
            camera_enabled=False,
            command_timeout=self.config.command_timeout_s,
        )
        driver.connect()
        try:
            if not driver.remote_control():
                raise ModeConflictError(
                    "the robot is in local control; switch the pendant "
                    "to Remote Control",
                    interface="dashboard",
                    response=driver.operational_mode(),
                )
            if self.config.gripper_enabled:
                # Skips the finger-moving reset when already activated.
                driver.gripper_activate()
            for cam in self.cameras.values():
                cam.connect()
        except BaseException:
            driver.disconnect()
            raise

        self.driver = driver
        self._last_joints_deg = self._read_joints_deg()
        self._last_command_deg = list(self._last_joints_deg)
        self._first_action = True
        self.stop_report = StopReport()
        if self.config.gripper_enabled:
            self._last_gripper_percent = self._read_gripper_percent()

    @check_if_not_connected
    def disconnect(self) -> None:
        """Stop the servo and release the controller and cameras."""
        assert self.driver is not None
        try:
            self.driver.disconnect()
        finally:
            self.driver = None
            for cam in self.cameras.values():
                if cam.is_connected:
                    cam.disconnect()
            self._release_robot_lock()
        logger.info("%s disconnected", self)

    # -- observation ----------------------------------------------------

    @check_if_not_connected
    def get_observation(self) -> RobotObservation:
        """Read joints, gripper and camera frames.

        A failed read returns the last good value and logs a
        rate-limited warning, so one dropped RTDE packet does not end a
        control loop (spec 2.2).

        Returns:
            Dict keyed as :attr:`observation_features`.
        """
        obs: RobotObservation = {}
        try:
            self._last_joints_deg = self._read_joints_deg()
        except (WorkCellError, RuntimeError) as exc:
            self._warn("joints", f"joint read failed, reusing last: {exc}")
        assert self._last_joints_deg is not None
        for name, value in zip(joint_names, self._last_joints_deg, strict=True):
            obs[f"{name}.pos"] = value

        if self.config.gripper_enabled:
            try:
                self._last_gripper_percent = self._read_gripper_percent()
            except (WorkCellError, RuntimeError) as exc:
                self._warn("gripper", f"gripper read failed, reusing: {exc}")
            obs["gripper.pos"] = self._last_gripper_percent

        for name, cam in self.cameras.items():
            obs[name] = cam.read_latest(
                max_age_ms=self.config.camera_max_age_ms
            )
        return obs

    # -- action ---------------------------------------------------------

    @check_if_not_connected
    def send_action(self, action: RobotAction) -> RobotAction:
        """Clip a joint target and stream it to the robot.

        Order (spec 2.2): protective stop check, start-pose check on
        the first action, joint-limit clip, per-step clip against the
        previous command, servoJ, then the gripper target.

        Args:
            action: ``jointN.pos`` targets in degrees and optionally
                ``gripper.pos`` 0 to 100.

        Returns:
            The action actually sent. During a protective stop nothing
            is sent and the measured pose is returned.

        Raises:
            StartPoseError: If the first action is more than
                ``max_start_error`` from the measured pose.
            KeyError: If a joint key is missing.
        """
        assert self.driver is not None
        target = [float(action[f"{name}.pos"]) for name in joint_names]
        if not all(math.isfinite(value) for value in target):
            raise ValueError(f"non-finite joint target: {target}")

        if self._protective_stop_active():
            return self._measured_action()

        if self._first_action:
            self._check_start_pose(target)

        clipped = self._clip_to_limits(target)
        sent = self._clip_step(clipped)

        try:
            self.driver.servo_j(
                [math.radians(value) for value in sent],
                1.0 / self.config.control_hz,
                self.config.servo_lookahead,
                self.config.servo_gain,
            )
        except ProtectiveStopError:
            return self._measured_action()
        except MotionError:
            if not self._stop_confirmed():
                raise
            self._protective_stop_active()
            return self._measured_action()
        self._first_action = False
        self._last_command_deg = sent

        result: RobotAction = {
            f"{name}.pos": value for name, value in zip(joint_names, sent)
        }
        if self.config.gripper_enabled and "gripper.pos" in action:
            percent = min(
                gripper_percent_max, max(0.0, float(action["gripper.pos"]))
            )
            self.driver.gripper_set_target(self._percent_to_raw(percent))
            result["gripper.pos"] = percent
        return result

    def hold(self) -> None:
        """Stop streaming; the controller holds the current pose."""
        if self.driver is not None:
            self.driver.servo_stop()
            self._last_command_deg = self._read_joints_deg()

    # -- helpers --------------------------------------------------------

    def get_tcp_pose(self) -> list[float]:
        """Return the measured TCP pose, metres then rotation vector."""
        assert self.driver is not None
        return self.driver.tcp_pose()

    def _read_joints_deg(self) -> list[float]:
        assert self.driver is not None
        return [math.degrees(value) for value in self.driver.joints()]

    def _read_gripper_percent(self) -> float:
        assert self.driver is not None
        return self._raw_to_percent(self.driver.gripper_position())

    @staticmethod
    def _raw_to_percent(raw: int) -> float:
        span = gripper_raw_closed - gripper_raw_open
        percent = (gripper_raw_closed - raw) / span * gripper_percent_max
        return min(gripper_percent_max, max(0.0, percent))

    @staticmethod
    def _percent_to_raw(percent: float) -> int:
        span = gripper_raw_closed - gripper_raw_open
        return round(gripper_raw_closed - percent / gripper_percent_max * span)

    def _measured_action(self) -> RobotAction:
        # Read fresh: a caller that never asks for observations (a
        # teleoperator) would otherwise get the pose from connect().
        joints = self._read_joints_deg()
        result: RobotAction = {
            f"{name}.pos": value for name, value in zip(joint_names, joints)
        }
        if self.config.gripper_enabled:
            result["gripper.pos"] = self._last_gripper_percent
        return result

    def _protective_stop_active(self) -> bool:
        """Report a stop, unlocking it first when auto_recover allows.

        While stopped, the Dashboard safety status is re-read once per
        ``unlock_retry_interval_s`` (it trails the RTDE flag, so the
        first read waits one interval). Only ``PROTECTIVE_STOP`` is
        unlocked; a positive ``max_recoveries`` caps the unlocks per
        connection, 0 only counts them.
        """
        assert self.driver is not None
        report = self.stop_report
        try:
            self.driver.check_protective_stop()
            if report.active:
                self._resume_after_outside_release()
            return False
        except ProtectiveStopError:
            pass
        except ConnectionFailedError as exc:
            self._warn("stop-check", f"stop check failed: {exc}")
            return True
        now = time.monotonic()
        if not report.active:
            report.active = True
            report.stops += 1
            report.status = ""
            report.note = "controller stop; reading its safety status"
            logger.warning("%s: %s", self, report.note)
            self._last_unlock_attempt = now
        if now - self._last_unlock_attempt >= unlock_retry_interval_s:
            self._last_unlock_attempt = now
            report.status = self._read_safety_status()
            if self._unlock(report):
                return False
        self._warn("stop", f"stop active ({report.note}); action not sent")
        return True

    def _unlock(self, report: StopReport) -> bool:
        """Unlock when allowed; otherwise say why in ``report.note``."""
        assert self.driver is not None
        cap = self.config.max_recoveries
        if unlockable_status not in report.status.upper():
            report.note = f"not unlocked: {report.status} needs the operator"
            return False
        if not self.config.auto_recover:
            report.note = (
                f"{report.status}; auto_recover is off, the operator must "
                "release it"
            )
            return False
        if cap > 0 and report.recoveries >= cap:
            report.note = (
                f"{report.status}; {cap} automatic unlocks used, the "
                "operator must release it"
            )
            return False
        try:
            self.driver.unlock_protective_stop()
        except ProgramError as exc:
            report.note = f"{report.status}; unlock refused, retrying"
            self._warn("unlock", f"auto unlock refused: {exc}")
            return False
        self._last_command_deg = self._read_joints_deg()
        report.active = False
        report.recoveries += 1
        report.note = (
            f"protective stop unlocked automatically (#{report.recoveries})"
        )
        logger.warning("%s: %s", self, report.note)
        return True

    def _resume_after_outside_release(self) -> None:
        # Released elsewhere (the pendant). The stop killed the control
        # script, so drop the dead interface; the next servoJ takes
        # control again. Clip from where the arm stopped, not from the
        # last target before the stop.
        assert self.driver is not None
        try:
            self.driver.release_motion()
        except WorkCellError as exc:
            self._warn("release", f"dropping control failed: {exc}")
        self._last_command_deg = self._read_joints_deg()
        report = self.stop_report
        report.active = False
        report.note = "the stop was released by the operator"
        logger.warning("%s: %s", self, report.note)

    def _stop_confirmed(self) -> bool:
        assert self.driver is not None
        deadline = time.monotonic() + stop_confirm_timeout_s
        while True:
            try:
                self.driver.check_protective_stop()
            except ProtectiveStopError:
                return True
            if time.monotonic() >= deadline:
                return False
            time.sleep(stop_confirm_poll_s)

    def _read_safety_status(self) -> str:
        assert self.driver is not None
        try:
            return self.driver.safety_status().strip()
        except (ConnectionFailedError, ProgramError) as exc:
            return f"safety status unreadable: {exc}"

    def _check_start_pose(self, target: list[float]) -> None:
        measured = self._read_joints_deg()
        errors = [abs(t - m) for t, m in zip(target, measured, strict=True)]
        worst = max(errors)
        if worst > self.config.max_start_error:
            joint = joint_names[errors.index(worst)]
            raise StartPoseError(
                f"first action is {worst:.2f} deg from the robot at "
                f"{joint} (max_start_error {self.config.max_start_error})"
            )
        self._last_command_deg = measured

    def _clip_to_limits(self, target: list[float]) -> list[float]:
        clipped = [
            min(upper, max(lower, value))
            for value, lower, upper in zip(
                target,
                self.config.joint_limits_lower,
                self.config.joint_limits_upper,
                strict=True,
            )
        ]
        if clipped != target:
            self._warn("limits", f"target clipped to joint limits: {clipped}")
        return clipped

    def _clip_step(self, target: list[float]) -> list[float]:
        assert self._last_command_deg is not None
        cap = self.config.max_relative_target
        sent = [
            previous + min(cap, max(-cap, value - previous))
            for value, previous in zip(
                target, self._last_command_deg, strict=True
            )
        ]
        if sent != target:
            self._warn("step", "target clipped by max_relative_target")
        return sent

    def _warn(self, key: str, message: str) -> None:
        now = time.monotonic()
        if now - self._last_warning.get(key, 0.0) >= warning_interval_s:
            self._last_warning[key] = now
            logger.warning("%s: %s", self, message)
