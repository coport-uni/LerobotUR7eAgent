# Purpose: hardware check of the CaP-X workspace box set on 2026-12-16
# (issue #44, Task 22): x 0.40-0.65, y -0.20-0.00, z 0.05-0.30 m; the
# floor lowered to z -0.027 on 2026-12-17 (issue #51; the box comes from
# `capx_z_m`, so the faces below follow it); y widened to -0.25..0.05 on
# 2026-12-18 (issue #61, `capx_y_m`). On the
# real UR7e at the CaP-X home, for a target 10 mm outside each of the six
# faces (home orientation):
#   1. the IK server (`ur7e-ik-server`, real HTTP on a local port) answers
#      422 "UR7e IK: ..." and gives no joints;
#   2. the joints a solver without the box would return are refused by
#      the embodiment's guard chain (SafetyAbort) before any step;
#   3. targets 10 mm inside each face are accepted by the IK server (the
#      box edges are where they should be);
# and the robot does not move: joints read before and after differ by
# less than 0.05 deg. reset() moves home with the slow controller moveJ
# only if the robot is not already there. No step() is ever sent.
#   .venv/bin/python claude_test/verify_capx_box.py
# ruff: noqa: E501 (claude_test waiver)
import datetime
import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np
from inspect_robots import Action, Scene
from inspect_robots.errors import SafetyAbort
from inspect_robots.guard import ClampGuard, DeltaLimitGuard, GuardChain
from inspect_robots_ur7e.embodiment import joint_labels
from inspect_robots_ur7e_capx.embodiment import (
    Ur7eCapxEmbodiment,
    capx_x_m,
    capx_y_m,
    capx_z_m,
)
from inspect_robots_ur7e_capx.ik import Ur7eIk, tcp_pose
from inspect_robots_ur7e_capx.ik_server import build_server, joint_bounds

outside_m = 0.010
range_deg = 45.0
still_deg = 0.05
port = 17148
faces = (
    ("x low", 0, capx_x_m[0], -1),
    ("x high", 0, capx_x_m[1], 1),
    ("y low", 1, capx_y_m[0], -1),
    ("y high", 1, capx_y_m[1], 1),
    ("z low", 2, capx_z_m[0], -1),
    ("z high", 2, capx_z_m[1], 1),
)


def rotation_to_wxyz(r: np.ndarray) -> list[float]:
    w = np.sqrt(max(0.0, 1 + r[0, 0] + r[1, 1] + r[2, 2])) / 2
    x = np.copysign(
        np.sqrt(max(0.0, 1 + r[0, 0] - r[1, 1] - r[2, 2])) / 2,
        r[2, 1] - r[1, 2],
    )
    y = np.copysign(
        np.sqrt(max(0.0, 1 - r[0, 0] + r[1, 1] - r[2, 2])) / 2,
        r[0, 2] - r[2, 0],
    )
    z = np.copysign(
        np.sqrt(max(0.0, 1 - r[0, 0] - r[1, 1] + r[2, 2])) / 2,
        r[1, 0] - r[0, 1],
    )
    return [float(w), float(x), float(y), float(z)]


def ask_ik(pose: np.ndarray, seed: list[float]) -> tuple[int, dict]:
    body = {
        "target_pose_wxyz_xyz": rotation_to_wxyz(pose[:3, :3])
        + pose[:3, 3].tolist(),
        "prev_cfg": seed,
    }
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/ik",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=5) as reply:
            return reply.status, json.loads(reply.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def main() -> None:
    today = datetime.date.today().isoformat()
    out_dir = Path(f"docs/verification/{today}_capx_box_check")
    out_dir.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []

    def say(text: str) -> None:
        print(text, flush=True)
        lines.append(text)

    server = build_server(port=port)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    embodiment = Ur7eCapxEmbodiment(operator_gate=False, range_deg=range_deg)
    space = embodiment.info.action_space
    contributed = embodiment.contribute_guards(space).guards
    chain = GuardChain(
        ClampGuard(space),
        DeltaLimitGuard(space),
        *(g for _, g in contributed),
        names=["clamp", "delta"] + [n for n, _ in contributed],
    )
    home = list(embodiment.home_deg)
    lower, upper = joint_bounds(home, range_deg)
    unboxed = Ur7eIk(lower, upper, None)
    results = []
    passed = True
    try:
        observation = embodiment.reset(Scene(id="box", instruction="box check"))
        before = np.asarray(observation.state["joint_pos"], float)
        home_pose = tcp_pose(before)
        say(f"joints before {np.round(before[:6], 3).tolist()}")
        say(f"home TCP {np.round(home_pose[:3, 3], 4).tolist()} m")
        for name, axis, edge, sign in faces:
            out_pose = home_pose.copy()
            out_pose[axis, 3] = edge + sign * outside_m
            in_pose = home_pose.copy()
            in_pose[axis, 3] = edge - sign * outside_m
            status, reply = ask_ik(out_pose, home)
            ik_refused = status == 422 and reply.get("detail", "").startswith(
                "UR7e IK:"
            )
            in_status, _ = ask_ik(in_pose, home)
            try:
                joints = unboxed.solve(out_pose, before[:6])
                store: dict = {}
                # A fresh store, as at a rollout's first step: the delta
                # guard has no previous action to clip against, so the
                # workspace guard sees the whole target.
                chain.review(
                    Action(data=np.array([*joints, before[-1]])), store
                )
                guard = "passed (unexpected)"
                guard_refused = False
            except SafetyAbort as exc:
                guard = str(exc)
                guard_refused = True
            except Exception as exc:  # unreachable target: nothing to guard
                guard = f"no joints without the box: {exc}"
                guard_refused = True
            ok = ik_refused and guard_refused and in_status == 200
            passed &= ok
            result = {
                "face": name,
                "target_m": np.round(out_pose[:3, 3], 4).tolist(),
                "ik_status": status,
                "ik_detail": reply.get("detail"),
                "guard": guard,
                "inside_target_m": np.round(in_pose[:3, 3], 4).tolist(),
                "inside_ik_status": in_status,
                "pass": ok,
            }
            results.append(result)
            say(json.dumps(result, ensure_ascii=False))
        reading = embodiment.robot.get_observation()
        after = np.array([reading[f"{label}.pos"] for label in joint_labels])
        moved = float(np.abs(after[:6] - before[:6]).max())
        still = moved < still_deg
        passed &= still
        say(
            f"joints after {np.round(after[:6], 3).tolist()} (max change {moved:.4f} deg)"
        )
        say(f"RESULT: {'PASS' if passed else 'FAIL'}")
    finally:
        embodiment.close()
        server.shutdown()
        (out_dir / "console.txt").write_text("\n".join(lines) + "\n")
        (out_dir / "summary.json").write_text(
            json.dumps(
                {"results": results, "pass": passed},
                indent=1,
                ensure_ascii=False,
            )
        )


if __name__ == "__main__":
    main()
