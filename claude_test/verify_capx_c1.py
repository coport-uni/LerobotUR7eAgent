# Purpose: spec C1 (issue #58), `capx` inside the 50 mm box: the LLM
# (Sonnet 5.5, user decision 2026-12-17) writes Python that moves the real
# UR7e through `inspect-robots run --policy ur7e_capx --embodiment
# ur7e_capx -E box_m=0.05`. Four instructions x 3 runs, every target at
# least 20 mm inside the +/-50 mm box around the CaP-X home TCP.
# Each run: home (embodiment reset, no gate), before frames (3 HikVision +
# RealSense colour and depth), the CLI in a pty with the readiness gate
# answered, an RTDE csv and a 3-camera mp4 during the run, after frames,
# then the verdict from RTDE: TCP displacement within 5 mm per axis of
# the instruction, no box-guard abort, and the trial ends with done.
# Records (spec 5.1 R1-R5, R7) into docs/verification/<date>_capx_C1_box/
# <run>/: console in cli_log.txt, before/after jpgs, depth npz and png,
# motion.mp4, realsense.mp4 (stored frames), rtde.csv, turns.md (code,
# stdout and stderr per turn), usage.json, inspect_log.json, summary.json;
# results.json collects every run.
# THIS SCRIPT MOVES THE ROBOT AND SPENDS ANTHROPIC API CREDIT.
#   (set -a; . ./.env; set +a; .venv/bin/python claude_test/verify_capx_c1.py --dry)
#   (set -a; . ./.env; set +a; .venv/bin/python claude_test/verify_capx_c1.py)
# ruff: noqa: E501 (claude_test waiver)
import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import cv2
import numpy as np
from rtde_receive import RTDEReceiveInterface
from verify_agent import (
    Cameras,
    Sampler,
    bin_dir,
    camera_lag_margin_s,
    comment_text,
    frames_moved,
    gate_text,
    log_summary,
    verdict_text,
)
from verify_keyboard_teleop import PtyProcess, repo_dir, robot_ip, today

# C1_MODEL switches the model for a series (user decision 2026-12-17:
# one series on Opus 5.5 after three on Sonnet 5.5).
model = os.environ.get("C1_MODEL", "anthropic/claude-sonnet-5-5")
box_m = 0.05
tolerance_mm = 5.0
repeats = 3
max_llm_calls = 10
max_steps = 1200
run_timeout_s = 600.0
ik_port = 8116
extrinsics_file = repo_dir / "docs/calibration/realsense_camera_to_base.json"
out_root = repo_dir / "docs" / "verification" / f"{today}_capx_C1_box"
# List prices, USD per million tokens (input, cache read, cache write,
# output); the estimate uses whatever counters the chat endpoint returns.
list_prices = {
    "anthropic/claude-sonnet-5-5": {
        "input": 2.0,
        "cache_read": 0.10,
        "cache_write": 2.5,
        "output": 10.0,
    },
    "anthropic/claude-opus-5-5": {
        "input": 4.0,
        "cache_read": 0.20,
        "cache_write": 5.0,
        "output": 20.0,
    },
    # Prompts up to 100K tokens; five times this beyond.
    "anthropic/claude-haiku-5-5": {
        "input": 0.10,
        "cache_read": 0.01,
        "cache_write": 0.125,
        "output": 0.50,
    },
}
price_per_mtok = list_prices[model]
# (key, instruction, expected TCP displacement in base mm)
instructions = (
    ("up3", "gripper를 3 cm 위로 올려라.", (0.0, 0.0, 30.0)),
    ("down2", "gripper를 2 cm 아래로 내려라.", (0.0, 0.0, -20.0)),
    (
        "xplus3",
        "gripper를 base 좌표계 +x 방향으로 3 cm 옮겨라.",
        (30.0, 0.0, 0.0),
    ),
    (
        "yminus2_up2",
        "gripper를 base 좌표계 -y 방향으로 2 cm, 위로 2 cm 옮겨라.",
        (0.0, -20.0, 20.0),
    ),
)
dry_instruction = (
    "dry",
    "카메라 영상과 관절 상태를 확인하고, 로봇을 움직이지 말고 끝내라.",
    (0.0, 0.0, 0.0),
)
ansi = re.compile(r"\x1b\[[0-9;?]*[a-zA-Z]")


def port_open(port):
    with socket.socket() as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def start_ik_server(log_path):
    """The UR7e IK server with the same box, unless one already runs."""
    if port_open(ik_port):
        print(
            f"IK server already on {ik_port}; using it (box assumed {box_m} m)"
        )
        return None
    log = open(log_path, "w")
    proc = subprocess.Popen(
        [str(bin_dir / "ur7e-ik-server"), "--box-m", str(box_m)],
        stdout=log,
        stderr=subprocess.STDOUT,
    )
    deadline = time.monotonic() + 20
    while not port_open(ik_port):
        if proc.poll() is not None or time.monotonic() > deadline:
            raise RuntimeError(f"IK server did not start; see {log_path}")
        time.sleep(0.2)
    print(f"IK server started on {ik_port} with --box-m {box_m}")
    return proc


def go_home():
    """CaP-X home through the embodiment itself (no gate), then release."""
    from inspect_robots import Scene
    from inspect_robots.registry import resolve

    embodiment = resolve(
        "embodiment", "ur7e_capx", operator_gate=False, hikvision=""
    )
    try:
        embodiment.reset(Scene(id="home", instruction=None))
    finally:
        embodiment.close()


def realsense_snapshot(out_dir, label):
    """RealSense colour, aligned depth (npz) and a coloured depth png."""
    from inspect_robots_ur7e_capx.realsense import RealSenseCamera

    camera = RealSenseCamera()
    camera.connect()
    try:
        frame = camera.read()
        k = camera.intrinsics
    finally:
        camera.disconnect()
    color = cv2.cvtColor(frame.color, cv2.COLOR_RGB2BGR)
    depth = frame.depth_m()
    cv2.imwrite(str(out_dir / f"{label}_realsense.jpg"), color)
    np.savez_compressed(out_dir / f"depth_{label}.npz", depth=depth, K=k)
    shown = np.clip((depth - 0.3) / 0.6, 0, 1)
    coloured = cv2.applyColorMap(
        (255 * (1 - shown)).astype(np.uint8), cv2.COLORMAP_JET
    )
    coloured[depth <= 0] = 0
    cv2.imwrite(str(out_dir / f"depth_{label}.png"), coloured)
    return cv2.cvtColor(color, cv2.COLOR_BGR2GRAY)


def tcp_pose(receive):
    """TCP position (m) and rotation matrix from the controller."""
    pose = np.array(receive.getActualTCPPose())
    return pose[:3], cv2.Rodrigues(pose[3:])[0]


def rotation_between_deg(first, second):
    relative = second @ first.T
    cosine = np.clip((np.trace(relative) - 1) / 2, -1.0, 1.0)
    return float(np.degrees(np.arccos(cosine)))


class StackRecorder:
    """The three ceiling cameras side by side into one mp4.

    Frames come from the `Cameras` reader threads, which reopen a device
    the CLI's embodiment reopens; ffmpeg reading the devices itself
    stopped with VIDIOC_DQBUF errors then (C1 dry run).
    """

    view = (480, 270)
    fps = 10
    order = ("top_left", "top_mid", "top_right")

    def __init__(self, cams, path):
        self.cams, self.running, self.frames = cams, True, 0
        width = self.view[0] * len(self.order)
        self.proc = subprocess.Popen(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-y",
                "-f",
                "rawvideo",
                "-pix_fmt",
                "bgr24",
                "-s",
                f"{width}x{self.view[1]}",
                "-r",
                str(self.fps),
                "-i",
                "-",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "30",
                "-pix_fmt",
                "yuv420p",
                str(path),
            ],
            stdin=subprocess.PIPE,
        )
        self.thread = threading.Thread(target=self._loop)
        self.thread.start()

    def _loop(self):
        period = 1.0 / self.fps
        next_time = time.monotonic()
        while self.running:
            with self.cams.lock:
                frames = [self.cams.latest[name] for name in self.order]
            row = np.hstack([cv2.resize(f, self.view) for f in frames])
            self.proc.stdin.write(row.tobytes())
            self.frames += 1
            next_time += period
            time.sleep(max(0.0, next_time - time.monotonic()))

    def stop(self):
        self.running = False
        self.thread.join(timeout=5)
        self.proc.stdin.close()
        self.proc.wait(timeout=60)
        return self.frames


def cli_argv(instruction, log_dir):
    return [
        str(bin_dir / "inspect-robots"),
        "run",
        "--instruction",
        instruction,
        "--policy",
        "ur7e_capx",
        "-P",
        f"model={model}",
        "-P",
        f"max_llm_calls={max_llm_calls}",
        "--embodiment",
        "ur7e_capx",
        "-E",
        f"box_m={box_m}",
        "-E",
        f"extrinsics_file={extrinsics_file}",
        "--max-steps",
        str(max_steps),
        "--log-dir",
        str(log_dir),
        "--store-frames",
    ]


def run_cli(out_dir, argv, judge):
    """One attended CLI trial: gate, verdict from `judge()`, comment."""
    session = PtyProcess(argv, out_dir / "cli_log.txt")
    answered = {"gate": False, "verdict": False, "comment": False}
    verdict = None
    deadline = time.monotonic() + run_timeout_s
    while time.monotonic() < deadline and session.proc.poll() is None:
        text = session.output.decode(errors="replace")
        if not answered["gate"] and gate_text in text:
            answered["gate"] = True
            session.type_keys("\r", 1)
        elif not answered["verdict"] and verdict_text in text:
            answered["verdict"] = True
            verdict = judge()
            session.type_keys({True: "y", False: "n"}[verdict] + "\r", 1)
        elif (
            answered["verdict"]
            and not answered["comment"]
            and comment_text in text.split(verdict_text)[-1]
        ):
            answered["comment"] = True
            session.type_keys("\r", 1)
        time.sleep(0.2)
    timed_out = session.proc.poll() is None
    if timed_out:
        session.type_keys("\x03", 1)
        session.proc.wait(timeout=30)
    return {
        "exit": session.proc.returncode,
        "gate": answered["gate"],
        "verdict_asked": answered["verdict"],
        "timed_out": timed_out,
    }


def write_turns(out_dir, log_path):
    """Code, stdout and stderr per LLM turn from the logged transcript."""
    data = json.loads(Path(log_path).read_text())
    lines, turns, replies = [], 0, []
    for sample in data.get("samples", []):
        for transcript in sample.get("policy_transcripts", []) or []:
            for message in transcript or []:
                role, content = message.get("role"), message.get("content")
                if isinstance(content, list):
                    content = "\n".join(
                        part.get("text", "[image omitted]")
                        if isinstance(part, dict)
                        else str(part)
                        for part in content
                    )
                if role == "assistant":
                    turns += 1
                    replies.append((content or "").strip())
                    lines.append(
                        f"## Turn {turns}: model\n\n```text\n{content}\n```\n"
                    )
                else:
                    lines.append(f"### {role}\n\n```text\n{content}\n```\n")
    (out_dir / "turns.md").write_text("\n".join(lines))
    return turns, replies


def guard_events(log_path):
    """Guard changes and errors the rollout logged.

    An ``approval`` event with ``modified`` is an action a guard changed
    (with ``guards`` naming which); an ``error`` event is an abort such as
    the box guard's SafetyAbort.
    """
    data = json.loads(Path(log_path).read_text())
    modified, errors, approvals = [], [], 0
    for sample in data.get("samples", []):
        for trial in sample.get("events", []) or []:
            for event in trial or []:
                kind, body = event.get("kind"), event.get("data") or {}
                if kind == "approval":
                    approvals += 1
                    if body.get("modified"):
                        modified.append(
                            {
                                "t": event.get("t"),
                                "guards": body.get("guards"),
                                "detail": body.get("detail"),
                            }
                        )
                elif kind == "error":
                    errors.append({"t": event.get("t"), **body})
    return {"approvals": approvals, "modified": modified, "errors": errors}


def guard_clean(guard_lines, events):
    """No guard changed an action and none aborted the run.

    A PolicyError (content filter, repeated code failures) ends the run
    too, but it is the model failing, not a guard violation; it shows up
    in the finish check instead (C1 xplus3 r2 and r3).
    """
    aborted = any(
        re.search(r"box guard|SafetyAbort|safety abort", g, re.I)
        for g in guard_lines
    ) or any(e.get("type") == "SafetyAbort" for e in events.get("errors", []))
    return not aborted and not events.get("modified")


def model_failures(out_dir):
    """Turns whose reply was not plain Python or a bare stop word."""
    text = (
        (out_dir / "turns.md").read_text()
        if (out_dir / "turns.md").exists()
        else ""
    )
    replies = [
        p.split("```text\n", 1)[1].split("\n```", 1)[0]
        for p in text.split("## Turn ")[1:]
    ]
    markup = sum(
        "<invoke" in r or "<parameter" in r or "placeholder>" in r
        for r in replies
    )
    wordy_stop = sum(
        r.strip().endswith(("FINISH", "GIVE_UP"))
        and r.strip() not in ("FINISH", "GIVE_UP")
        for r in replies
    )
    return {
        "turns": len(replies),
        "tool_markup_turns": markup,
        "text_before_stop_turns": wordy_stop,
    }


def rescore():
    """Recompute the checks of every saved run from its files (no robot)."""
    results = []
    for path in sorted(out_root.glob("*_r*/summary.json")):
        summary = json.loads(path.read_text())
        events = guard_events(path.parent / "inspect_log.json")
        summary["guard_events"] = events
        summary["checks"]["no_guard_violation"] = guard_clean(
            summary["guard_lines"], events
        )
        summary["model_failures"] = model_failures(path.parent)
        summary["policy_errors"] = [
            e["message"]
            for e in events["errors"]
            if e.get("type") != "SafetyAbort"
        ]
        summary["pass"] = all(summary["checks"].values())
        path.write_text(json.dumps(summary, indent=2, ensure_ascii=False))
        results.append(summary)
        print(
            f"{summary['run']:16s} {'PASS' if summary['pass'] else 'FAIL'} {summary['checks']} {summary['model_failures']} {summary['policy_errors']}"
        )
    (out_root / "results.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False)
    )


def cost_usd(usage):
    cache_read = usage.get("cache_read_input_tokens", 0)
    cache_write = usage.get("cache_creation_input_tokens", 0)
    fresh = usage.get("input_tokens", 0) - cache_read - cache_write
    return (
        fresh * price_per_mtok["input"]
        + cache_read * price_per_mtok["cache_read"]
        + cache_write * price_per_mtok["cache_write"]
        + usage.get("output_tokens", 0) * price_per_mtok["output"]
    ) / 1e6


def save_seen_realsense(log_dir, out_dir):
    """The RealSense frames the LLM received, one jpg per observation.

    The CLI holds the RealSense during the run, so it cannot be filmed
    then; `--store-frames` keeps the frame of every observation.
    """
    frames = sorted(Path(log_dir).rglob("*~realsense_*.npy"))
    for frame_path in frames:
        step = frame_path.stem.rsplit("_", 1)[-1]
        image = np.load(frame_path)[..., :3]
        cv2.imwrite(
            str(out_dir / f"seen_realsense_{step}.jpg"),
            cv2.cvtColor(image, cv2.COLOR_RGB2BGR),
        )
    return len(frames)


def one_run(receive, cams, run_name, instruction, expected_mm):
    out_dir = out_root / run_name
    out_dir.mkdir(parents=True, exist_ok=True)
    cams.out_dir = out_dir
    print(f"\n--- {run_name}: {instruction} (expected {expected_mm} mm)")
    go_home()
    time.sleep(1.0)
    start_xyz, start_rot = tcp_pose(receive)
    start_q = np.degrees(receive.getActualQ())
    before = cams.grab("before")
    rs_before = realsense_snapshot(out_dir, "before")
    log_dir = Path(
        f"/tmp/ur7e_capx_c1_logs/{run_name}_{time.strftime('%H%M%S')}"
    )
    log_dir.mkdir(parents=True, exist_ok=True)
    argv = cli_argv(instruction, log_dir)
    recorder = StackRecorder(cams, out_dir / "motion.mp4")
    sampler = Sampler()
    state = {}

    def judge():
        xyz, rot = tcp_pose(receive)
        state["end_xyz"], state["end_rot"] = xyz, rot
        displacement = (xyz - start_xyz) * 1000
        state["error"] = displacement - np.array(expected_mm)
        return bool(np.all(np.abs(state["error"]) <= tolerance_mm))

    started = time.monotonic()
    result = run_cli(out_dir, argv, judge)
    seconds = time.monotonic() - started
    time.sleep(camera_lag_margin_s)
    after = cams.grab("after")
    video_frames = recorder.stop()
    rows = sampler.stop()
    if "end_xyz" not in state:
        judge()
    rs_after = realsense_snapshot(out_dir, "after")
    with open(out_dir / "rtde.csv", "w") as csv:
        csv.write(
            "t_s,x_m,y_m,z_m,"
            + ",".join(f"j{i}_deg" for i in range(1, 7))
            + "\n"
        )
        for r in rows:
            values = [r[0] - rows[0][0], *r[3], *r[1]]
            csv.write(",".join(f"{v:.4f}" for v in values) + "\n")
    tcp = np.array([r[3] for r in rows])
    box_offsets_mm = (tcp - start_xyz) * 1000
    plain = ansi.sub("", (out_dir / "cli_log.txt").read_text(errors="replace"))
    outcome = re.findall(r"outcome: ([^\r\n]*)", plain)
    guard_lines = [
        line.strip()
        for line in plain.splitlines()
        if re.search(r"guard|SafetyAbort|safety abort", line, re.I)
        # The startup banner names the guard chain; it is not an event.
        and not line.strip().startswith("guardrails:")
    ]
    logs = sorted(log_dir.glob("*.json"))
    usage, turns, replies, events = {}, 0, [], {}
    if logs:
        shutil.copy(logs[-1], out_dir / "inspect_log.json")
        usage = log_summary(logs[-1])
        turns, replies = write_turns(out_dir, logs[-1])
        events = guard_events(logs[-1])
    (out_dir / "usage.json").write_text(json.dumps(usage, indent=2))
    seen_frames = save_seen_realsense(log_dir, out_dir)
    displacement = (state["end_xyz"] - start_xyz) * 1000
    rotation_deg = rotation_between_deg(start_rot, state["end_rot"])
    hik_moved = frames_moved("hikvision before->after", before, after)
    rs_change = float(np.mean(cv2.absdiff(rs_before, rs_after) > 25) * 100)
    final_reply = replies[-1] if replies else ""
    finished = bool(outcome) and "done" in outcome[-1].lower()
    within = bool(np.all(np.abs(state["error"]) <= tolerance_mm))
    no_guard = guard_clean(guard_lines, events)
    summary = {
        "run": run_name,
        "instruction": instruction,
        "model": model,
        "expected_mm": list(expected_mm),
        "displacement_mm": np.round(displacement, 2).tolist(),
        "error_mm": np.round(state["error"], 2).tolist(),
        "rotation_change_deg": round(rotation_deg, 3),
        "max_offset_from_start_mm": np.round(
            np.abs(box_offsets_mm).max(axis=0), 2
        ).tolist()
        if len(tcp)
        else None,
        "start_joints_deg": np.round(start_q, 3).tolist(),
        "end_joints_deg": np.round(
            np.degrees(receive.getActualQ()), 3
        ).tolist(),
        "outcome": outcome[-1] if outcome else None,
        "final_reply": final_reply[-200:],
        "llm_turns": turns,
        "usage": usage,
        "cost_usd_estimate": round(cost_usd(usage), 4),
        "guard_lines": guard_lines,
        "guard_events": events,
        "seconds": round(seconds, 1),
        "cli": result,
        "hikvision_moved": hik_moved,
        "realsense_changed_percent": round(rs_change, 2),
        "realsense_seen_frames": seen_frames,
        "motion_video_frames": video_frames,
        "safety_mode": receive.getSafetyMode(),
        "checks": {
            "within_5mm": within,
            "no_guard_violation": no_guard,
            "finished_done": finished,
        },
    }
    summary["model_failures"] = model_failures(out_dir)
    summary["policy_errors"] = [
        e["message"]
        for e in events.get("errors", [])
        if e.get("type") != "SafetyAbort"
    ]
    summary["pass"] = all(summary["checks"].values())
    (out_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False)
    )
    print(
        f"  displacement {summary['displacement_mm']} mm, error {summary['error_mm']} mm, "
        f"rotation {summary['rotation_change_deg']} deg, outcome {summary['outcome']}, "
        f"turns {turns}, usage {usage}, ~${summary['cost_usd_estimate']}, {summary['seconds']} s"
    )
    print(
        f"  guard lines: {guard_lines or 'none'}; realsense changed {rs_change:.2f}%"
    )
    print(
        f"  {run_name} {'PASS' if summary['pass'] else 'FAIL'} {summary['checks']}"
    )
    return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--dry", action="store_true", help="one run without motion"
    )
    parser.add_argument("--only", nargs="*", help="instruction keys to run")
    parser.add_argument("--repeats", type=int, default=repeats)
    parser.add_argument(
        "--first", type=int, default=1, help="first repeat number"
    )
    parser.add_argument(
        "--rescore",
        action="store_true",
        help="recompute checks from saved runs",
    )
    args = parser.parse_args()
    if args.rescore:
        rescore()
        return True
    if not os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit("ANTHROPIC_API_KEY is not set (load .env)")
    if os.environ.get("IP"):
        os.environ.setdefault(
            "CAPX_SAM3_URL", f"http://{os.environ['IP']}:17042"
        )
        # GraspNet off (see ur7e_capx policy.py):
        # os.environ.setdefault(
        #     "CAPX_GRASPNET_URL", f"http://{os.environ['IP']}:17044"
        # )
    out_root.mkdir(parents=True, exist_ok=True)
    ik = start_ik_server(out_root / "ik_server.log")
    receive = RTDEReceiveInterface(robot_ip, 125.0)
    cams = Cameras(out_root)
    results_path = out_root / "results.json"
    results = (
        json.loads(results_path.read_text()) if results_path.exists() else []
    )
    try:
        plan = (
            [dry_instruction]
            if args.dry
            else [i for i in instructions if not args.only or i[0] in args.only]
        )
        for number in range(
            args.first, args.first + (1 if args.dry else args.repeats)
        ):
            for key, text, expected in plan:
                summary = one_run(
                    receive, cams, f"{key}_r{number}", text, expected
                )
                results = [r for r in results if r["run"] != summary["run"]] + [
                    summary
                ]
                results_path.write_text(
                    json.dumps(results, indent=2, ensure_ascii=False)
                )
                if summary["safety_mode"] != 1:
                    print("robot not in normal safety mode; stopping")
                    return False
    finally:
        cams.close()
        receive.disconnect()
        if ik is not None:
            ik.terminate()
            ik.wait(timeout=10)
    passed = sum(r["pass"] for r in results if r["run"] != "dry_r1")
    total = sum(1 for r in results if r["run"] != "dry_r1")
    print(f"\nC1 runs recorded: {total}, pass {passed}")
    return all(r["pass"] for r in results)


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
