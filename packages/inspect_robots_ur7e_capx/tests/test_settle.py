"""Spec C1: after a capx chunk the embodiment holds the last target.

A fake robot stands in for the follower: its joints approach the target
one read at a time, so the loop's exit, timeout and stop paths can be
checked without hardware (the real-robot check is the C1 run itself).
"""

import types

import numpy as np
import pytest
from inspect_robots_ur7e_capx import embodiment as capx_embodiment
from inspect_robots_ur7e_capx.embodiment import (
    Ur7eCapxEmbodiment,
    settle_tolerance_deg,
)

target_deg = np.array([0.0, -93.0, -106.4, -70.9, 90.0, -180.0, 100.0])
start_offset_deg = 0.5
reads_to_arrive = 3


class FakeRobot:
    """Joints that close the gap to the target over a few reads."""

    def __init__(self, arrive_after: int | None, stopped: bool = False):
        self.reads = 0
        self.arrive_after = arrive_after
        self.sent: list[dict[str, float]] = []
        self.stop_report = types.SimpleNamespace(active=stopped)
        self.driver = types.SimpleNamespace(joints=self._joints)

    def _joints(self) -> np.ndarray:
        self.reads += 1
        arrived = self.arrive_after is not None and (
            self.reads >= self.arrive_after
        )
        offset = 0.0 if arrived else start_offset_deg
        return np.radians(target_deg[:6] + offset)

    def send_action(self, command: dict[str, float]) -> dict[str, float]:
        self.sent.append(command)
        return command


def settled(robot: FakeRobot) -> bool:
    embodiment = Ur7eCapxEmbodiment(hikvision="")
    embodiment.robot = robot
    embodiment._last_sent = target_deg.copy()
    return embodiment.settle()


def test_waits_until_the_joints_arrive() -> None:
    robot = FakeRobot(arrive_after=reads_to_arrive)
    assert settled(robot)
    assert len(robot.sent) == reads_to_arrive - 1
    assert robot.sent[-1]["joint4.pos"] == pytest.approx(target_deg[3])
    assert robot.sent[-1]["gripper.pos"] == pytest.approx(target_deg[6])


def test_gives_up_after_the_timeout(monkeypatch) -> None:
    monkeypatch.setattr(capx_embodiment, "settle_timeout_s", 0.2)
    robot = FakeRobot(arrive_after=None)
    assert not settled(robot)
    assert robot.sent


def test_does_not_command_during_a_controller_stop() -> None:
    robot = FakeRobot(arrive_after=None, stopped=True)
    assert not settled(robot)
    assert robot.sent == []


def test_tolerance_is_tighter_than_the_tracking_lag() -> None:
    assert settle_tolerance_deg < start_offset_deg
