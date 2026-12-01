"""Terminal keyboard teleoperator for the UR7e.

Keys are read from the controlling terminal (stdin), not from an input
device, so the teleoperator works over SSH and under Wayland alike. One
key press moves one joint target by the current step; the output is an
absolute target in the ``ur7e_follower`` action format, and the robot
class applies every limit.
"""

import logging
import math
import os
import select
import socket
import sys
import termios
import threading
import tty
from typing import Any

from lerobot.lerobot_types import RobotAction
from lerobot.teleoperators.teleoperator import Teleoperator
from lerobot.utils.decorators import (
    check_if_already_connected,
    check_if_not_connected,
)
from rtde_receive import RTDEReceiveInterface

from .config_ur7e_keyboard import Ur7eKeyboardConfig, step_choices_deg

logger = logging.getLogger(__name__)

joint_names = tuple(f"joint{i}" for i in range(1, 7))

# Key -> (joint index, direction). Row 1 raises, row 2 lowers.
joint_keys = {
    "q": (0, 1),
    "a": (0, -1),
    "w": (1, 1),
    "s": (1, -1),
    "e": (2, 1),
    "d": (2, -1),
    "r": (3, 1),
    "f": (3, -1),
    "t": (4, 1),
    "g": (4, -1),
    "y": (5, 1),
    "h": (5, -1),
}
gripper_open_key = "u"
gripper_close_key = "j"
step_down_key = "["
step_up_key = "]"

help_text = """ur7e_keyboard: q/a J1  w/s J2  e/d J3  r/f J4  t/g J5  y/h J6
               u/j gripper open/close   [ / ] step   Ctrl-C quit"""

# Hand-E calibrated end stops, as in lerobot_robot_ur7e: POS 3 open
# (gripper.pos 100), POS 249 closed (gripper.pos 0).
gripper_port = 63352
gripper_raw_open = 3
gripper_raw_closed = 249
gripper_percent_max = 100.0
gripper_timeout_s = 2.0
poll_s = 0.05


class Ur7eKeyboard(Teleoperator):
    """Absolute joint targets driven by single key presses."""

    config_class = Ur7eKeyboardConfig
    name = "ur7e_keyboard"

    def __init__(self, config: Ur7eKeyboardConfig):
        super().__init__(config)
        self.config = config
        self.step_deg = config.step_deg
        self._target: list[float] | None = None
        self._gripper = 0.0
        self._keys: list[str] = []
        self._keys_lock = threading.Lock()
        self._reader: threading.Thread | None = None
        self._stop = threading.Event()
        self._saved_tty: list | None = None
        self._connected = False

    @property
    def action_features(self) -> dict:
        features = {f"{name}.pos": float for name in joint_names}
        if self.config.gripper_enabled:
            features["gripper.pos"] = float
        return features

    @property
    def feedback_features(self) -> dict:
        return {}

    @property
    def is_connected(self) -> bool:
        return self._connected

    @property
    def is_calibrated(self) -> bool:
        return True

    def calibrate(self) -> None:
        """Nothing to calibrate for a keyboard."""

    def configure(self) -> None:
        """Nothing to configure."""

    @check_if_already_connected
    def connect(self, calibrate: bool = True) -> None:
        """Read the robot pose once and start listening to the terminal.

        The start pose is measured, never a constant (spec 2.6), so the
        first action equals where the robot already is.

        Args:
            calibrate: Ignored; kept for the ``Teleoperator`` interface.
        """
        receive = RTDEReceiveInterface(
            self.config.ip_address, self.config.rtde_frequency
        )
        try:
            self._target = [math.degrees(q) for q in receive.getActualQ()]
        finally:
            receive.disconnect()
        if self.config.gripper_enabled:
            self._gripper = self._read_gripper_percent()

        fd = sys.stdin.fileno()
        if os.isatty(fd):
            self._saved_tty = termios.tcgetattr(fd)
            # cbreak, not raw: Ctrl-C still raises KeyboardInterrupt.
            tty.setcbreak(fd)
        self._stop.clear()
        self._reader = threading.Thread(
            target=self._read_loop, args=(fd,), name="keyboard", daemon=True
        )
        self._reader.start()
        self._connected = True
        print(help_text, file=sys.stderr, flush=True)
        logger.info(
            "%s start pose %s, gripper %.1f",
            self,
            [round(v, 3) for v in self._target],
            self._gripper,
        )

    @check_if_not_connected
    def get_action(self) -> RobotAction:
        """Apply the keys pressed since the last call.

        Returns:
            Absolute ``jointN.pos`` targets in degrees and
            ``gripper.pos`` 0 to 100.
        """
        with self._keys_lock:
            keys, self._keys = self._keys, []
        assert self._target is not None
        for key in keys:
            self._apply(key)
        action: RobotAction = {
            f"{name}.pos": value
            for name, value in zip(joint_names, self._target, strict=True)
        }
        if self.config.gripper_enabled:
            action["gripper.pos"] = self._gripper
        return action

    def send_feedback(self, feedback: dict[str, Any]) -> None:
        """Re-anchor the targets on a robot observation, if given.

        lerobot-teleoperate in LeRobot 0.7.0 never calls this for
        non-humanoid robots; other callers may.
        """
        if all(f"{name}.pos" in feedback for name in joint_names):
            self._target = [float(feedback[f"{n}.pos"]) for n in joint_names]
        if "gripper.pos" in feedback:
            self._gripper = float(feedback["gripper.pos"])

    @check_if_not_connected
    def disconnect(self) -> None:
        """Stop listening and restore the terminal."""
        self._stop.set()
        if self._reader is not None:
            self._reader.join(timeout=1.0)
        if self._saved_tty is not None:
            termios.tcsetattr(
                sys.stdin.fileno(), termios.TCSADRAIN, self._saved_tty
            )
            self._saved_tty = None
        self._connected = False

    def _apply(self, key: str) -> None:
        assert self._target is not None
        if key in joint_keys:
            index, direction = joint_keys[key]
            self._target[index] += direction * self.step_deg
        elif key == gripper_open_key:
            self._gripper = min(
                gripper_percent_max, self._gripper + self.config.gripper_step
            )
        elif key == gripper_close_key:
            self._gripper = max(0.0, self._gripper - self.config.gripper_step)
        elif key in (step_down_key, step_up_key):
            position = step_choices_deg.index(self.step_deg)
            position += 1 if key == step_up_key else -1
            position = min(len(step_choices_deg) - 1, max(0, position))
            self.step_deg = step_choices_deg[position]
            print(f"step {self.step_deg} deg", file=sys.stderr, flush=True)

    def _read_loop(self, fd: int) -> None:
        while not self._stop.is_set():
            ready, _, _ = select.select([fd], [], [], poll_s)
            if not ready:
                continue
            data = os.read(fd, 64)
            if not data:
                return
            text = data.decode(errors="ignore").lower()
            with self._keys_lock:
                self._keys.extend(text)

    def _read_gripper_percent(self) -> float:
        """Read the Hand-E position once over the URCap socket."""
        with socket.create_connection(
            (self.config.ip_address, gripper_port), timeout=gripper_timeout_s
        ) as sock:
            sock.sendall(b"GET POS\n")
            reply = sock.recv(64).decode(errors="replace").split()
        if len(reply) != 2 or reply[0] != "POS":
            raise RuntimeError(f"unexpected gripper reply {reply!r}")
        span = gripper_raw_closed - gripper_raw_open
        percent = (gripper_raw_closed - int(reply[1])) / span * 100.0
        return min(gripper_percent_max, max(0.0, percent))
