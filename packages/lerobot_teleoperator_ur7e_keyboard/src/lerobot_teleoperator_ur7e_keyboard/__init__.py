"""LeRobot plugin: registers the ``ur7e_keyboard`` terminal teleoperator."""

from .config_ur7e_keyboard import Ur7eKeyboardConfig
from .ur7e_keyboard import Ur7eKeyboard

__all__ = ["Ur7eKeyboard", "Ur7eKeyboardConfig"]
