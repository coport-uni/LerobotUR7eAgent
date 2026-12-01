# Purpose: compare B09 pick-and-place trials (yellow lamp) by how close
# the gripper got to the lamp and how far the task progressed. Reads each
# trial folder written by verify_agent.py b09: transcript.txt (joint
# state at every LLM call -> TCP by FK), tcp.csv (50 Hz RTDE TCP, newer
# trials only), cli_log.txt (outcome) and the series' results.json (lamp
# pixel displacement in top_right). No robot access.
# Run: .venv/bin/python claude_test/analyze_b09.py OUT.md DIR [DIR ...]
import csv
import json
import math
import re
import sys
from pathlib import Path

import numpy as np
from inspect_robots_ur7e.kinematics import frame_points

# Lamp axis from the one physical grasp (B09 attempt 4 trial 2): the
# gripper closed on the lamp (reading 60.6, held through the lift) at
# TCP (0.518, 0.371) m. The earlier locate_lamp.py estimate (0.57, 0.40)
# was 6 cm off: hovering over the lamp and matching it in the oblique
# ceiling cameras suffers parallax. Earlier pushes moved the lamp by up
# to ~9 px in top_right between trials, about 1-2 cm.
lamp_xy = np.array([0.52, 0.37])
lamp_top_z = 0.15
near_xy_m = 0.03  # "over the lamp": TCP within 3 cm of the stem axis
approach_xy_m = 0.05
grasp_height_m = lamp_top_z + 0.03  # fingertips at or below stem top
gripper_close_target = 30.0  # a move_joints gripper target this low
gripper_empty_max = 10.0  # closed on nothing reads about 3.7
gripper_open_min = 90.0
gripper_steady_delta = 2.0
lamp_moved_px = 5.0
# List prices, USD per million tokens (claude-api skill, cached
# 2026-11-03). The agent caches with a bare {"type": "ephemeral"}, the
# 5-minute TTL: writes 1.25x input, reads 0.1x (0.05x on Sonnet 5.5).
usage_keys = (
    "input_tokens",
    "cache_creation_input_tokens",
    "cache_read_input_tokens",
    "output_tokens",
)
price_cards = {
    "claude-sonnet-5-5": [(None, (2.00, 2.50, 0.10, 10.00))],
    # Two rate cards chosen per request by prompt length.
    "claude-haiku-5-5": [
        (100_000, (0.10, 0.125, 0.01, 0.50)),
        (None, (0.50, 0.625, 0.05, 2.50)),
    ],
}
# The log keeps only trial totals, so the per-request prompt length for
# a two-card model is estimated: prompts grow linearly from the first
# request (system prompt, tools, first observation, about this many
# tokens, B02) to the last.
first_prompt_tokens = 3_500


def trial_cost(model, usage):
    """Return (estimate, low, high) USD for one trial's token totals."""
    cards = price_cards[model]
    totals = [usage.get(k, 0) for k in usage_keys]

    def priced(card):
        return sum(n * price / 1e6 for n, price in zip(totals, card))

    if len(cards) == 1:
        cost = priced(cards[0][1])
        return cost, cost, cost
    low, high = priced(cards[0][1]), priced(cards[-1][1])
    calls = max(usage.get("llm_calls", 1), 1)
    prompt_total = sum(totals[:3])
    growth = (
        2
        * max(prompt_total - calls * first_prompt_tokens, 0)
        / max(calls * (calls - 1), 1)
    )
    prompts = [first_prompt_tokens + growth * k for k in range(calls)]
    limit = cards[0][0]
    share_high = sum(p for p in prompts if p > limit) / sum(prompts)
    return low + share_high * (high - low), low, high


# top_right: +y moves the image point down (+v), -y up (probe moves).
image_v_sign = {"+y": 1.0, "-y": -1.0}


def parse_transcript(path):
    text = path.read_text(errors="replace")
    body = text.split("policy transcripts:", 1)[-1]
    observations, calls = [], []
    for block in body.split("Current observation.")[1:]:
        state = re.search(r"state\[joint_pos\]: (.*)", block)
        if state:
            values = [float(v.split("=")[1]) for v in state.group(1).split()]
            observations.append(values)
        for tool, args in re.findall(r"-> (\w+)\((\{.*\})\)", block):
            try:
                calls.append((len(observations), tool, json.loads(args)))
            except json.JSONDecodeError:
                calls.append((len(observations), tool, {}))
    return observations, calls


def tcp_from_csv(path):
    with open(path) as handle:
        rows = list(csv.DictReader(handle))
    t = np.array([float(r["t_s"]) for r in rows])
    xyz = np.array([[float(r[k]) for k in ("x_m", "y_m", "z_m")] for r in rows])
    return t, xyz


def proximity(xyz):
    horizontal = np.hypot(*(xyz[:, :2] - lamp_xy).T)
    index = int(np.argmin(horizontal))
    top = np.array([*lamp_xy, lamp_top_z])
    return {
        "min_xy_m": float(horizontal[index]),
        "z_at_min_xy_m": float(xyz[index, 2]),
        "min_3d_to_stem_top_m": float(
            np.min(np.linalg.norm(xyz - top, axis=1))
        ),
        "low_and_near": bool(
            np.any((horizontal < near_xy_m) & (xyz[:, 2] < grasp_height_m))
        ),
        "near": bool(np.any(horizontal < approach_xy_m)),
    }


def analyze(trial_dir, series):
    observations, calls = parse_transcript(trial_dir / "transcript.txt")
    obs_xyz = (
        np.array([frame_points(o[:6])[-1] for o in observations])
        if observations
        else np.zeros((0, 3))
    )
    usage_path = trial_dir / "usage.json"
    usage = json.loads(usage_path.read_text()) if usage_path.exists() else {}
    result = {
        "trial": trial_dir.name,
        "llm_calls": usage.get("llm_calls", len(observations)),
        "tokens": sum(v for k, v in usage.items() if k.endswith("tokens")),
        "usage": {k: usage.get(k, 0) for k in usage_keys},
    }
    log_path = trial_dir / "inspect_log.json"
    model = "claude-sonnet-5-5"
    if log_path.exists():
        log = json.loads(log_path.read_text())
        model = log.get("eval", {}).get("policy_config", {}).get("model", model)
    result["model"] = model
    result["cost_usd"], result["cost_low"], result["cost_high"] = trial_cost(
        model, usage
    )
    if len(obs_xyz):
        result["obs"] = proximity(obs_xyz)
    csv_path = trial_dir / "tcp.csv"
    if csv_path.exists():
        t, xyz = tcp_from_csv(csv_path)
        result["rtde"] = proximity(xyz)
        horizontal = np.hypot(*(xyz[:, :2] - lamp_xy).T)
        dt = np.diff(t, prepend=t[0])
        result["rtde"]["seconds_low_and_near"] = float(
            np.sum(dt[(horizontal < near_xy_m) & (xyz[:, 2] < grasp_height_m)])
        )
    # Gripper closed on the lamp: after a closing target, two readings in
    # a row that agree (not still moving), sit between empty-closed and
    # open, with the TCP within approach distance of the stem.
    grasped = False
    for index, tool, args in calls:
        target = (args.get("targets") or {}).get("gripper")
        closing = target is not None and target <= gripper_close_target
        if tool != "move_joints" or not closing:
            continue
        for k in range(index, min(index + 3, len(observations) - 1)):
            first, second = observations[k][6], observations[k + 1][6]
            steady = abs(first - second) < gripper_steady_delta
            held = gripper_empty_max < second < gripper_open_min
            near = np.hypot(*(obs_xyz[k + 1][:2] - lamp_xy)) < approach_xy_m
            if steady and held and near:
                grasped = True
    result["grasped"] = grasped
    cli = (trial_dir / "cli_log.txt").read_text(errors="replace")
    plain = re.sub(r"\x1b\[[0-9;?]*[a-zA-Z]", "", cli)
    outcome = re.findall(r"outcome: ([a-z ]+)", plain)
    result["outcome"] = outcome[-1].strip() if outcome else "interrupted"
    row = series.get(int(trial_dir.name[-2:]), {})
    result["direction"] = row.get("direction")
    delta = row.get("lamp_delta_px")
    result["lamp_delta_px"] = delta
    moved = delta is not None and math.hypot(*delta) > lamp_moved_px
    result["lamp_moved"] = moved
    result["lamp_moved_right_way"] = bool(
        moved
        and row.get("direction") in image_v_sign
        and np.sign(delta[1]) == image_v_sign[row["direction"]]
    )
    result["seconds"] = row.get("seconds")
    best = result.get("rtde") or result.get("obs") or {}
    result["stages"] = {
        "1 approached (<5 cm)": best.get("near", False),
        "2 over and low (<3 cm, z<0.18)": best.get("low_and_near", False),
        "3 closed on the lamp": grasped,
        "4 lamp moved": moved,
        "5 moved the right way": result["lamp_moved_right_way"],
        "6 reported done": result["outcome"] == "reported done",
    }
    # Consecutive stages from the first, so a later stage reached by
    # accident (e.g. done without moving the lamp) does not count.
    reached = 0
    for value in result["stages"].values():
        if not value:
            break
        reached += 1
    result["stage_reached"] = reached
    return result


def cost_text(r):
    if r["cost_low"] == r["cost_high"]:
        return f"{r['cost_usd']:.2f}"
    return (
        f"{r['cost_usd']:.3f} (est.; {r['cost_low']:.3f}-{r['cost_high']:.3f})"
    )


def moved_text(delta):
    return "-" if delta is None else f"{delta[0]:.1f}, {delta[1]:.1f}"


def main():
    out = Path(sys.argv[1])
    rows = []
    for directory in sys.argv[2:]:
        series_dir = Path(directory)
        series = {}
        results = series_dir / "results.json"
        if results.exists():
            series = {r["trial"]: r for r in json.loads(results.read_text())}
        for trial_dir in sorted(series_dir.glob("trial*")):
            if not (trial_dir / "transcript.txt").exists():
                continue
            rows.append((series_dir.name, analyze(trial_dir, series)))
    header = (
        "Series",
        "Model",
        "Trial",
        "Dir",
        "Outcome",
        "LLM calls",
        "s",
        "Input / cache write / cache read / output tokens",
        "API cost (USD)",
        "Closest xy to lamp (m)",
        "z there (m)",
        "Closest to stem top (m)",
        "Stage reached",
        "Lamp moved (px)",
    )
    lines = [
        "| " + " | ".join(header) + " |",
        "|" + "---|" * len(header),
    ]
    for series_name, r in rows:
        best = r.get("rtde") or r.get("obs") or {}
        source = "RTDE 50 Hz" if "rtde" in r else "per LLM call"
        u = r["usage"]
        lines.append(
            f"| {series_name} | {r['model'].removeprefix('claude-')} | "
            f"{r['trial']} | {r['direction']} | "
            f"{r['outcome']} | "
            f"{r['llm_calls']} | {r['seconds']} | "
            f"{u['input_tokens']:,} / {u['cache_creation_input_tokens']:,} / "
            f"{u['cache_read_input_tokens']:,} / {u['output_tokens']:,} | "
            f"{cost_text(r)} | "
            f"{best.get('min_xy_m', float('nan')):.3f} ({source}) | "
            f"{best.get('z_at_min_xy_m', float('nan')):.3f} | "
            f"{best.get('min_3d_to_stem_top_m', float('nan')):.3f} | "
            f"{r['stage_reached']} / 6 | "
            f"{moved_text(r['lamp_delta_px'])} |"
        )
    text = "\n".join(lines)
    print(text)
    for series_name, r in rows:
        print(
            f"\n{series_name}/{r['trial']}: "
            + ", ".join(
                f"{k}: {'yes' if v else 'no'}" for k, v in r["stages"].items()
            )
        )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text + "\n")
    (out.with_suffix(".json")).write_text(
        json.dumps(
            [{"series": s, **r} for s, r in rows], indent=2, default=float
        )
    )


if __name__ == "__main__":
    main()
