"""``ur7e_capx`` policy: the stock ``capx`` policy with UR7e defaults.

Only defaults change; every ``-P`` option of ``--policy capx`` still
applies and overrides them:

* ``camera``: the RealSense, whose depth the embodiment aligns.
* ``max_speed_frac``: 0.09, the value ``ur7e_agent`` uses since B03
  (0.1 gave servoJ tracking peaks above the 9 deg/s bound).
* ``pyroki_url``: the local UR7e IK server (``ur7e-ik-server``).
* ``sam3_url``: read from ``CAPX_SAM3_URL`` so the GPU host address
  stays out of the public repository.

Contact-GraspNet is switched off (user decision 2026-12-18: Opus and
Sonnet never called it in C3, Haiku used only its finger direction once,
and its poses were never tried as they are with the Hand-E). The stock
policy still offers ``plan_grasp``, so ``reset`` takes it out of the
system prompt and the code namespace. To bring it back, uncomment the
lines marked ``GraspNet off`` here, in ``embodiment.py``, the
``claude_test`` scripts and ``perception/*.sh``, and drop
``remove_plan_grasp``.

It also records the LLM calls and token counts of each trial in the
log as ``llm_usage``, like ``ur7e_agent`` does; the stock ``capx``
0.4.0 keeps neither, and spec C1 records the cost of every run (R7).
And it marks the last action of each motion chunk so the embodiment
settles there before the next observation (``settle_meta_key``).

A reply the provider blocks (``content_filter``) is requested once more
before the trial fails (user decision 2026-12-17, spec C1: one block in
each 12-run series, always on a first reply, never with motion). The
retry counts as an LLM call and as ``content_filter_retries`` in the
usage record.

Ceiling-camera images reach the LLM downscaled to ``ceiling_image_width``
pixels wide (``-P ceiling_image_width``, 0 keeps them whole); the
RealSense image stays whole. Spec C3 trial 1 (2026-12-18): every turn
added three 1280 x 720 HikVision PNGs (about 2 MB each in base64) and the
RealSense to the conversation, and the 9th request was refused with HTTP
413 (request too large). At 480 px a turn adds about 0.9 MB with top_mid
and the RealSense, so 30 calls stay under the 32 MB request limit.
"""

import dataclasses
import os
import re
from typing import Any

import cv2
from inspect_robots.scene import Scene
from inspect_robots.types import ActionChunk, Observation
from inspect_robots_agent._llm import ContentFilteredError
from inspect_robots_capx.policy import CapxPolicy

from .embodiment import camera_name, settle_meta_key

default_max_speed_frac = 0.09
default_ceiling_image_width = 480
default_ik_url = "http://127.0.0.1:8116"
url_environment = {
    "sam3_url": "CAPX_SAM3_URL",
    # GraspNet off: "graspnet_url": "CAPX_GRASPNET_URL",
}


# The stock helper docs give plan_grasp one heading line and an indented
# description, followed by the next helper's heading.
plan_grasp_docs = re.compile(r"^plan_grasp\(.*\n(?:    .*\n)+", re.MULTILINE)


def remove_plan_grasp(prompt: str) -> str:
    """The system prompt without the ``plan_grasp`` helper.

    Raises:
        ValueError: If the stock prompt no longer has exactly one such
            entry, so a plugin update cannot bring the helper back
            unnoticed.
    """
    text, count = plan_grasp_docs.subn("", prompt)
    if count != 1 or "plan_grasp" in text:
        raise ValueError(
            "capx helper docs changed: cannot take plan_grasp out of the"
            " system prompt; update remove_plan_grasp"
        )
    return text


class Ur7eCapxPolicy(CapxPolicy):
    """``capx`` that adds the trial's LLM usage to the log record.

    The totals sum the ``usage`` counters the chat client parses from
    every completion (``input_tokens`` includes cached input). They
    reach the log as ``record.metadata["llm_usage"]``, the key
    ``ur7e_agent`` uses, so one reader serves both policies.

    This relies on private names of ``CapxPolicy`` 0.4.0 (the chat
    client ``_client``, the call counter ``_calls_used``, ``_messages``
    and the ``_namespace`` of ``_sandbox``) and on
    ``ContentFilteredError`` from ``inspect_robots_agent._llm`` 0.30.0;
    both plugins are pinned in this repository (``external/inspect-robots``).
    """

    def __init__(
        self,
        ceiling_image_width: int = default_ceiling_image_width,
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        if int(ceiling_image_width) < 0:
            raise ValueError("ceiling_image_width must be >= 0")
        self.ceiling_image_width = int(ceiling_image_width)
        self.usage_totals: dict[str, int | float] = {}
        complete = self._client.complete

        def counted_complete(*args: Any, **options: Any) -> Any:
            try:
                message = complete(*args, **options)
            except ContentFilteredError:
                self._calls_used += 1
                self.usage_totals["content_filter_retries"] = (
                    self.usage_totals.get("content_filter_retries", 0) + 1
                )
                message = complete(*args, **options)
            for key, value in (message.usage or {}).items():
                self.usage_totals[key] = self.usage_totals.get(key, 0) + value
            return message

        self._client.complete = counted_complete  # type: ignore[method-assign]

    def act(self, observation: Observation) -> ActionChunk:
        """Stock ``act``, with the last motion action marked to settle.

        Terminal hold chunks (FINISH, GIVE_UP) are returned unchanged.
        """
        chunk = super().act(self.shrink_images(observation))
        if chunk.terminal is not None or not chunk.actions:
            return chunk
        actions = list(chunk.actions)
        last = actions[-1]
        actions[-1] = dataclasses.replace(
            last, meta={**dict(last.meta), settle_meta_key: True}
        )
        return dataclasses.replace(chunk, actions=actions)

    def shrink_images(self, observation: Observation) -> Observation:
        """The observation with ceiling images scaled to the set width.

        Only what the LLM and the code namespace see changes; the
        embodiment's frames, logged by the rollout, keep their size.
        """
        width = self.ceiling_image_width
        if width == 0:
            return observation
        images = {}
        for name, image in observation.images.items():
            if name == camera_name or image.shape[1] <= width:
                images[name] = image
                continue
            height = round(image.shape[0] * width / image.shape[1])
            images[name] = cv2.resize(
                image, (width, height), interpolation=cv2.INTER_AREA
            )
        return dataclasses.replace(observation, images=images)

    def reset(self, scene: Scene) -> None:
        """Start a trial without ``plan_grasp`` and with empty totals."""
        super().reset(scene)
        system = self._messages[0]
        system["content"] = remove_plan_grasp(system["content"])
        if self._sandbox is not None:
            del self._sandbox._namespace["plan_grasp"]
        self.usage_totals = {}

    def on_trial_end(self, record: Any, log_dir: str, run_id: str) -> None:
        """Write the trial's calls and token totals to the log record."""
        if self._calls_used:
            record.metadata["llm_usage"] = {
                "llm_calls": self._calls_used,
                **self.usage_totals,
            }


def ur7e_capx_policy(**kwargs: Any) -> Ur7eCapxPolicy:
    """Registry factory for ``--policy ur7e_capx``.

    Args:
        **kwargs: The ``-P key=value`` options of ``--policy capx``.

    Returns:
        A ``Ur7eCapxPolicy`` with the UR7e defaults filled in.
    """
    kwargs.setdefault("camera", camera_name)
    kwargs.setdefault("max_speed_frac", default_max_speed_frac)
    kwargs.setdefault("pyroki_url", default_ik_url)
    for key, variable in url_environment.items():
        if key not in kwargs and os.environ.get(variable):
            kwargs[key] = os.environ[variable]
    return Ur7eCapxPolicy(**kwargs)
