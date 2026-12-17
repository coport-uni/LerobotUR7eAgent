"""The follower passes its camera frame-age limit to every camera read.

Issue #60: the servo watchdog stop holds the GIL for about 500 ms, so
LeRobot's default 500 ms limit failed A08 at 1280x720.
"""

import pytest
from lerobot_robot_ur7e import Ur7eFollower, Ur7eFollowerConfig
from lerobot_robot_ur7e.config_ur7e_follower import joint_count

bench_address = "192.0.2.1"
stall_ms = 534
watchdog_stall_ms = 503


class FakeDriver:
    """Driver stand-in that reports a fixed pose and gripper."""

    def joints(self) -> list[float]:
        return [0.0] * joint_count

    def gripper_position(self) -> int:
        return 0


class FakeCamera:
    """Camera whose latest frame is ``age_ms`` old, like OpenCVCamera."""

    is_connected = True

    def __init__(self, age_ms: float):
        self.age_ms = age_ms
        self.max_ages: list[int] = []

    def read_latest(self, max_age_ms: int = 500):
        self.max_ages.append(max_age_ms)
        if self.age_ms > max_age_ms:
            raise TimeoutError(f"latest frame is too old: {self.age_ms} ms")
        return "frame"


def make_follower(camera: FakeCamera, **overrides) -> Ur7eFollower:
    config = Ur7eFollowerConfig(ip_address=bench_address, **overrides)
    follower = Ur7eFollower(config)
    follower.cameras = {"top_left": camera}
    follower.driver = FakeDriver()
    return follower


def test_default_limit_outlasts_the_watchdog_stall():
    camera = FakeCamera(age_ms=stall_ms)
    follower = make_follower(camera)
    assert follower.config.camera_max_age_ms > watchdog_stall_ms
    assert follower.get_observation()["top_left"] == "frame"
    assert camera.max_ages == [follower.config.camera_max_age_ms]


def test_configured_limit_is_used():
    camera = FakeCamera(age_ms=stall_ms)
    follower = make_follower(camera, camera_max_age_ms=watchdog_stall_ms)
    with pytest.raises(TimeoutError):
        follower.get_observation()
    assert camera.max_ages == [watchdog_stall_ms]


def test_limit_must_be_positive():
    with pytest.raises(ValueError, match="camera_max_age_ms"):
        Ur7eFollowerConfig(ip_address=bench_address, camera_max_age_ms=0)
