# Purpose: issue #58, spec C1 highlight video (user request 2026-12-17):
# one passing "+x 3 cm" run by Sonnet 5.5 and one by Opus 5.5, the three
# ceiling cameras side by side (no RealSense: the CLI holds it during a
# run; user decision to leave it out). The time the LLM spends thinking
# plays at 8x, the arm motion (joint speed from rtde.csv) at 1x, under a
# caption with the model, the instruction and the measured result.
# Input is each run's motion.mp4 (fence area already blurred). No robot.
#   .venv/bin/python claude_test/make_c1_video.py
# ruff: noqa: E501 (claude_test waiver)
import csv
import json
import subprocess
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

repo_dir = Path(__file__).resolve().parents[1]
root = repo_dir / "docs/verification/2026-12-17_capx_C1_box"
clips = (
    ("Sonnet 5.5", root / "attempt4_sonnet_series3/xplus3_r1"),
    ("Opus 5.5", root / "xplus3_r1"),
)
out_path = root / "c1_sonnet_vs_opus.mp4"
instruction_en = 'Instruction: "move the gripper 3 cm in base +x"'
font_file = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
video_fps = 10.0
idle_speedup = 8
# Joint speed over a 0.2 s window; the 50 Hz readback noise alone reads
# above 0.05 deg/s sample to sample.
moving_speed_deg_s = 0.5
speed_window_s = 0.2
moving_margin_s = 0.5
caption_h = 120
end_hold_s = 2.0


def moving_windows(rtde_path):
    """(start, end) seconds where any joint moves faster than the bound."""
    rows = list(csv.DictReader(open(rtde_path)))
    t = np.array([float(r["t_s"]) for r in rows])
    q = np.array([[float(r[f"j{i}_deg"]) for i in range(1, 7)] for r in rows])
    lag = max(1, int(round(speed_window_s / np.median(np.diff(t)))))
    speed = np.abs(q[lag:] - q[:-lag]).max(axis=1) / (t[lag:] - t[:-lag])
    moving = t[lag:][speed > moving_speed_deg_s]
    windows = []
    for value in moving:
        if windows and value - windows[-1][1] < 1.0:
            windows[-1][1] = value
        else:
            windows.append([value, value])
    return [(a - moving_margin_s, b + moving_margin_s) for a, b in windows]


def caption(width, lines):
    image = Image.new("RGB", (width, caption_h), (20, 20, 20))
    draw = ImageDraw.Draw(image)
    big, small = (
        ImageFont.truetype(font_file, 40),
        ImageFont.truetype(font_file, 36),
    )
    draw.text((20, 12), lines[0], font=big, fill=(255, 220, 80))
    draw.text((20, 66), lines[1], font=small, fill=(235, 235, 235))
    return np.array(image)[:, :, ::-1]


def clip_frames(model, run_dir):
    summary = json.loads((run_dir / "summary.json").read_text())
    windows = moving_windows(run_dir / "rtde.csv")
    cap = cv2.VideoCapture(str(run_dir / "motion.mp4"))
    frames = []
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        frames.append(frame)
    width = frames[0].shape[1]
    dx = summary["displacement_mm"][0]
    error = float(np.linalg.norm(summary["error_mm"]))
    result = (
        f"Done: {dx:+.1f} mm in x, error {error:.1f} mm, "
        f"{summary['llm_turns']} LLM turns, {summary['seconds']:.0f} s"
    )
    title = f"{model}   {instruction_en}"
    out = []
    for index, frame in enumerate(frames):
        t = index / video_fps
        moving = any(a <= t <= b for a, b in windows)
        if not moving and index % idle_speedup:
            continue
        status = (
            "Arm moving (1x)"
            if moving
            else f"LLM writing code (x{idle_speedup})"
        )
        out.append(np.vstack([caption(width, (title, status)), frame]))
    last = np.vstack([caption(width, (title, result)), frames[-1]])
    out += [last] * int(end_hold_s * video_fps)
    return out


def main():
    frames = [
        f for model, run_dir in clips for f in clip_frames(model, run_dir)
    ]
    h, w = frames[0].shape[:2]
    proc = subprocess.Popen(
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
            f"{w}x{h}",
            "-r",
            str(video_fps),
            "-i",
            "-",
            "-c:v",
            "libx264",
            "-crf",
            "26",
            "-pix_fmt",
            "yuv420p",
            str(out_path),
        ],
        stdin=subprocess.PIPE,
    )
    for frame in frames:
        proc.stdin.write(frame.tobytes())
    proc.stdin.close()
    proc.wait()
    print(
        f"{out_path.relative_to(repo_dir)}: {len(frames)} frames, {len(frames) / video_fps:.1f} s, {w}x{h}"
    )


if __name__ == "__main__":
    main()
