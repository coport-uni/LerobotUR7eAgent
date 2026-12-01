"""``ur7e_agent`` policy: the stock LLM agent plus the workspace check.

inspect-robots-agent accepts a motion ``pre_check`` only as a Python
callable, which ``-P`` flags cannot carry. This factory builds the
same ``LLMAgentPolicy`` with :class:`WorkspacePreCheck` installed, so
``--policy ur7e_agent`` behaves exactly like ``--policy agent`` except
that moves leaving the workspace box are refused before they start.
"""

from typing import Any

from inspect_robots_agent.policy import LLMAgentPolicy

from .workspace import WorkspacePreCheck

# User decision 2026-12-01 after B03: the stock 0.1 (9 deg/s on a 90 deg
# range) gave 9.14 deg/s instantaneous peaks from servoJ tracking
# ripple; 0.09 commands 8.1 deg/s so peaks stay under the 9 deg/s bound.
default_max_speed_frac = 0.09


def ur7e_agent_policy(**kwargs: Any) -> LLMAgentPolicy:
    """Registry factory for ``--policy ur7e_agent``.

    Args:
        **kwargs: The ``-P key=value`` options of ``--policy agent``;
            ``max_speed_frac`` defaults to ``default_max_speed_frac``.

    Returns:
        An ``LLMAgentPolicy`` with the workspace pre-check.
    """
    kwargs.setdefault("max_speed_frac", default_max_speed_frac)
    return LLMAgentPolicy(pre_check=WorkspacePreCheck(), **kwargs)
