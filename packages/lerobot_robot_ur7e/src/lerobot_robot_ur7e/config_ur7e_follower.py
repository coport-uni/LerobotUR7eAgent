"""Configuration of the ``ur7e_follower`` LeRobot robot."""

from dataclasses import dataclass, field

from lerobot.cameras import CameraConfig
from lerobot.robots.config import RobotConfig

joint_count = 6
joint_names = tuple(f"joint{i}" for i in range(1, joint_count + 1))

# UR7e hardware range is +/-360 deg on every joint. These defaults only
# stop wrap-around; the cell's working range is still to be measured
# (spec 5.1) and must be passed explicitly for real work.
hardware_limit_deg = 360.0


@RobotConfig.register_subclass("ur7e_follower")
@dataclass(kw_only=True)
class Ur7eFollowerConfig(RobotConfig):
    """Settings for one UR7e driven through URRobotController.

    Attributes:
        ip_address: Controller address. Required.
        rtde_frequency: RTDE rate in Hz. 125 Hz is stable on the bench
            controller; 500 Hz drops the stream after about 1.5 s.
        control_hz: Rate at which ``send_action`` is called, in Hz.
        polyscope_x: PolyScope X program naming. The bench runs
            PolyScope 5.25.2, so False.
        use_ext_urcap: Reach the controller through the External
            Control URCap. Its port is closed on the bench, so False.
        joint_limits_lower: Software joint limits in degrees.
        joint_limits_upper: Software joint limits in degrees.
        max_relative_target: Largest joint change per step in degrees,
            applied against the previous command.
        max_start_error: Largest allowed difference in degrees between
            the first action after connecting and the measured pose.
        servo_lookahead: servoJ lookahead time in seconds, 0.03 to 0.2.
        servo_gain: servoJ proportional gain, 100 to 2000.
        command_timeout_s: Without an action for this long the servo
            stops and the robot holds its pose.
        gripper_enabled: Use the Robotiq Hand-E.
        auto_recover: Unlock a protective stop automatically. Off by
            default: the operator should inspect the cause first. Only
            a stop the controller reports as ``PROTECTIVE_STOP`` is
            unlocked, never an emergency or safeguard stop.
        max_recoveries: Most automatic unlocks per connection; 0 (the
            default, user decision 2026-12-01) means no limit, every
            unlock is only counted in ``stop_report``. A positive value
            leaves a stop that keeps recurring for the operator.
        cameras: LeRobot camera configs, keyed by the short camera
            name used in observations (for example ``top_left``).
        camera_max_age_ms: Oldest camera frame ``get_observation``
            accepts, in milliseconds. When the servo watchdog stops the
            robot, ur_rtde holds the Python GIL for about 500 ms while
            it drops the control script (measured 2026-12-17, issue
            #60), so the camera threads miss frames; LeRobot's 500 ms
            default then fails the next observation.
        lock_dir: Directory of the per-robot lock file that lets only
            one follower on this host hold the robot at a time.
    """

    ip_address: str
    rtde_frequency: float = 125.0
    control_hz: float = 20.0
    polyscope_x: bool = False
    use_ext_urcap: bool = False

    joint_limits_lower: list[float] = field(
        default_factory=lambda: [-hardware_limit_deg] * joint_count
    )
    joint_limits_upper: list[float] = field(
        default_factory=lambda: [hardware_limit_deg] * joint_count
    )
    # 1 deg per 50 ms step is 20 deg/s; conservative until measured.
    max_relative_target: float = 1.0
    max_start_error: float = 5.0

    # Values verified on the bench by URRobotController V6.
    servo_lookahead: float = 0.1
    servo_gain: float = 300.0
    command_timeout_s: float = 0.5

    gripper_enabled: bool = True
    auto_recover: bool = False
    max_recoveries: int = 0
    cameras: dict[str, CameraConfig] = field(default_factory=dict)
    camera_max_age_ms: int = 1000
    lock_dir: str = "/tmp"

    def __post_init__(self) -> None:
        super().__post_init__()
        for name in ("joint_limits_lower", "joint_limits_upper"):
            if len(getattr(self, name)) != joint_count:
                raise ValueError(f"{name} must have {joint_count} values")
        for lower, upper in zip(
            self.joint_limits_lower, self.joint_limits_upper, strict=True
        ):
            if lower >= upper:
                raise ValueError(
                    f"joint limit lower {lower} must be below upper {upper}"
                )
        for name in (
            "control_hz",
            "max_relative_target",
            "max_start_error",
            "command_timeout_s",
            "camera_max_age_ms",
        ):
            if getattr(self, name) <= 0.0:
                raise ValueError(f"{name} must be positive")
