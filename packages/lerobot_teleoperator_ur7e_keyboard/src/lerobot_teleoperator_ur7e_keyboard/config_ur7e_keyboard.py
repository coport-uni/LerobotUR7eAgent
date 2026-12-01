"""Configuration of the ``ur7e_keyboard`` teleoperator."""

from dataclasses import dataclass

from lerobot.teleoperators.config import TeleoperatorConfig

# Step sizes selectable with "[" and "]", spec 2.6: 0.1 to 10 deg.
step_choices_deg = (0.1, 0.2, 0.5, 1.0, 2.0, 5.0, 10.0)


@TeleoperatorConfig.register_subclass("ur7e_keyboard")
@dataclass(kw_only=True)
class Ur7eKeyboardConfig(TeleoperatorConfig):
    """Settings for the terminal keyboard teleoperator.

    Attributes:
        ip_address: UR7e controller address. Read once at connect, over
            a read-only RTDE client, to start from the measured pose
            (lerobot-teleoperate sends no robot feedback).
        rtde_frequency: RTDE rate in Hz for that read.
        step_deg: Initial joint step per key press, one of
            ``step_choices_deg``.
        gripper_step: gripper.pos change per key press (0 to 100).
        gripper_enabled: Emit ``gripper.pos``. Must match the robot.
    """

    ip_address: str
    rtde_frequency: float = 125.0
    step_deg: float = 1.0
    gripper_step: float = 5.0
    gripper_enabled: bool = True

    def __post_init__(self) -> None:
        if self.step_deg not in step_choices_deg:
            raise ValueError(
                f"step_deg must be one of {step_choices_deg}, got "
                f"{self.step_deg}"
            )
        if self.gripper_step <= 0.0:
            raise ValueError("gripper_step must be positive")
