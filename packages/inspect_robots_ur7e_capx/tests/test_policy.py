"""The ``ur7e_capx`` policy: LLM usage record (R7) and settle marks (C1)."""

import json
import types

import httpx
import numpy as np
import pytest
from inspect_robots.scene import Scene
from inspect_robots.types import Action, ActionChunk, Observation, Termination
from inspect_robots_agent._llm import ContentFilteredError
from inspect_robots_capx.policy import CapxPolicy
from inspect_robots_ur7e_capx.embodiment import camera_name, settle_meta_key
from inspect_robots_ur7e_capx.policy import (
    Ur7eCapxPolicy,
    default_ceiling_image_width,
    default_ik_url,
    remove_plan_grasp,
    ur7e_capx_policy,
)

model = "anthropic/claude-sonnet-5-5"
call_usage = {"prompt_tokens": 1200, "completion_tokens": 80}
calls = 2


def chat_reply(request: httpx.Request) -> httpx.Response:
    """A chat completion that answers FINISH with fixed counters."""
    return httpx.Response(
        200,
        json={
            "choices": [
                {"message": {"role": "assistant", "content": "FINISH"}}
            ],
            "usage": call_usage,
        },
    )


def make_policy(**kwargs) -> Ur7eCapxPolicy:
    return ur7e_capx_policy(
        model=model,
        transport=httpx.MockTransport(chat_reply),
        env={"ANTHROPIC_API_KEY": "test-key"},
        **kwargs,
    )


def complete_twice(policy: Ur7eCapxPolicy) -> None:
    for _ in range(calls):
        policy._client.complete([{"role": "user", "content": "hi"}], [])
        policy._calls_used += 1


def test_defaults() -> None:
    policy = make_policy()
    assert isinstance(policy, Ur7eCapxPolicy)
    assert policy.config.pyroki_url == default_ik_url


def test_usage_reaches_the_record() -> None:
    policy = make_policy()
    complete_twice(policy)
    record = types.SimpleNamespace(metadata={})
    policy.on_trial_end(record, "/unused", "run")
    usage = record.metadata["llm_usage"]
    assert usage["llm_calls"] == calls
    assert usage["input_tokens"] == calls * call_usage["prompt_tokens"]
    assert usage["output_tokens"] == calls * call_usage["completion_tokens"]
    json.dumps(record.metadata)


def test_reset_clears_the_totals() -> None:
    policy = make_policy()
    complete_twice(policy)
    policy.reset(Scene(id="next", instruction="raise the gripper"))
    assert policy.usage_totals == {}
    record = types.SimpleNamespace(metadata={})
    policy.on_trial_end(record, "/unused", "run")
    assert "llm_usage" not in record.metadata


def test_last_motion_action_is_marked_to_settle(monkeypatch) -> None:
    policy = make_policy()
    motion = ActionChunk(
        actions=[Action(data=np.zeros(7)) for _ in range(3)], control_hz=20.0
    )
    monkeypatch.setattr(CapxPolicy, "act", lambda self, obs: motion)
    chunk = policy.act(Observation())
    assert [a.meta.get(settle_meta_key) for a in chunk.actions] == [
        None,
        None,
        True,
    ]


def test_terminal_hold_is_not_marked(monkeypatch) -> None:
    policy = make_policy()
    hold = ActionChunk(
        actions=[Action(data=np.zeros(7))],
        control_hz=20.0,
        terminal=Termination("done"),
    )
    monkeypatch.setattr(CapxPolicy, "act", lambda self, obs: hold)
    assert policy.act(Observation()) is hold


def filtered_once() -> httpx.MockTransport:
    """The first reply is blocked by the provider, the second answers."""
    replies = iter(
        ["content_filter", "stop", "content_filter", "content_filter"]
    )

    def reply(request: httpx.Request) -> httpx.Response:
        finish = next(replies)
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {"role": "assistant", "content": "FINISH"},
                        "finish_reason": finish,
                    }
                ],
                "usage": call_usage,
            },
        )

    return httpx.MockTransport(reply)


def test_a_blocked_reply_is_requested_once_more() -> None:
    policy = ur7e_capx_policy(
        model=model,
        transport=filtered_once(),
        env={"ANTHROPIC_API_KEY": "test-key"},
    )
    message = policy._client.complete([{"role": "user", "content": "hi"}], [])
    assert message.content == "FINISH"
    assert policy._calls_used == 1
    assert policy.usage_totals["content_filter_retries"] == 1
    with pytest.raises(ContentFilteredError):
        policy._client.complete([{"role": "user", "content": "hi"}], [])


ceiling_shape = (720, 1280, 3)
realsense_shape = (480, 640, 3)


def _observation() -> Observation:
    return Observation(
        images={
            "top_mid": np.zeros(ceiling_shape, dtype=np.uint8),
            camera_name: np.zeros(realsense_shape, dtype=np.uint8),
        }
    )


def test_ceiling_images_are_scaled_for_the_llm() -> None:
    shrunk = make_policy().shrink_images(_observation())
    width = default_ceiling_image_width
    height = round(ceiling_shape[0] * width / ceiling_shape[1])
    assert shrunk.images["top_mid"].shape == (height, width, 3)
    assert shrunk.images[camera_name].shape == realsense_shape


def test_zero_width_keeps_the_images() -> None:
    observation = _observation()
    assert (
        make_policy(ceiling_image_width=0).shrink_images(observation)
        is observation
    )


def test_negative_width_is_refused() -> None:
    with pytest.raises(ValueError, match="ceiling_image_width"):
        make_policy(ceiling_image_width=-1)


def test_plan_grasp_is_neither_offered_nor_callable() -> None:
    policy = make_policy()
    policy._sandbox = types.SimpleNamespace(
        _namespace={},
        reset=lambda: policy._sandbox._namespace.update(
            plan_grasp=object(), segment=object()
        ),
    )
    policy.reset(Scene(id="one", instruction="raise the gripper"))
    prompt = policy._messages[0]["content"]
    assert "plan_grasp" not in prompt
    # The helpers around it stay documented and bound.
    assert "segment(text: str)" in prompt
    assert "solve_ik(position" in prompt
    assert set(policy._sandbox._namespace) == {"segment"}


def test_changed_helper_docs_are_an_error() -> None:
    with pytest.raises(ValueError, match="plan_grasp"):
        remove_plan_grasp("segment(text: str) -> list[dict]\n    Segment.\n")
