"""``ur7e_capx`` policy: the stock ``capx`` policy with UR7e defaults.

Only defaults change; every ``-P`` option of ``--policy capx`` still
applies and overrides them:

* ``camera``: the RealSense, whose depth the embodiment aligns.
* ``max_speed_frac``: 0.09, the value ``ur7e_agent`` uses since B03
  (0.1 gave servoJ tracking peaks above the 9 deg/s bound).
* ``pyroki_url``: the local UR7e IK server (``ur7e-ik-server``).
* ``sam3_url`` / ``graspnet_url``: read from ``CAPX_SAM3_URL`` and
  ``CAPX_GRASPNET_URL`` so the GPU host address stays out of the
  public repository.
"""

import os
from typing import Any

from inspect_robots_capx.policy import CapxPolicy

from .embodiment import camera_name

default_max_speed_frac = 0.09
default_ik_url = "http://127.0.0.1:8116"
url_environment = {
    "sam3_url": "CAPX_SAM3_URL",
    "graspnet_url": "CAPX_GRASPNET_URL",
}


def ur7e_capx_policy(**kwargs: Any) -> CapxPolicy:
    """Registry factory for ``--policy ur7e_capx``.

    Args:
        **kwargs: The ``-P key=value`` options of ``--policy capx``.

    Returns:
        A ``CapxPolicy`` with the UR7e defaults filled in.
    """
    kwargs.setdefault("camera", camera_name)
    kwargs.setdefault("max_speed_frac", default_max_speed_frac)
    kwargs.setdefault("pyroki_url", default_ik_url)
    for key, variable in url_environment.items():
        if key not in kwargs and os.environ.get(variable):
            kwargs[key] = os.environ[variable]
    return CapxPolicy(**kwargs)
