# Purpose: issue #61, README hero (user request 2026-12-18): the passing
# C3 trial 7 (Opus 5.5, base +y) as a GIF from the RealSense frames the
# episode recorded at 20 Hz; the ceiling cameras hide the cube under the
# arm. Frames exist only while actions run, so the LLM's pauses are cut
# and the motion plays at 1x. The last still is the RealSense frame after
# the run with the cube's start outlined. No robot.
#   .venv/bin/python claude_test/make_c3_readme_gif.py
# ruff: noqa: E501 (claude_test waiver)
import json
import subprocess
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

repo_dir = Path(__file__).resolve().parents[1]
run_dir = repo_dir / "docs/verification/2026-12-18_capx_C3_pick/trial07"
out_path = run_dir / "c3_opus_trial07.gif"
font_file = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
step_hz = 20
gif_fps = 5
caption_h = 64
first_hold_s = 1.0
last_hold_s = 3.0
orange_low, orange_high = (3, 150, 120), (18, 255, 255)


def caption(width, lines):
    image = Image.new("RGB", (width, caption_h), (20, 20, 20))
    draw = ImageDraw.Draw(image)
    draw.text(
        (10, 6),
        lines[0],
        font=ImageFont.truetype(font_file, 18),
        fill=(255, 220, 80),
    )
    draw.text(
        (10, 34),
        lines[1],
        font=ImageFont.truetype(font_file, 16),
        fill=(235, 235, 235),
    )
    return np.array(image)[:, :, ::-1]


def cube_box(image):
    """Bounding box of the largest orange blob (the cube on the mat)."""
    mask = cv2.inRange(
        cv2.cvtColor(image, cv2.COLOR_BGR2HSV), orange_low, orange_high
    )
    contours, _ = cv2.findContours(
        mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )
    return cv2.boundingRect(max(contours, key=cv2.contourArea))


def main():
    summary = json.loads((run_dir / "summary.json").read_text())
    before = cv2.imread(str(run_dir / "before_realsense.jpg"))
    after = cv2.imread(str(run_dir / "after_realsense.jpg"))
    video = cv2.VideoCapture(str(run_dir / "seen_realsense.mp4"))
    seen = []
    while True:
        ok, frame = video.read()
        if not ok:
            break
        seen.append(frame)
    seen = seen[:: step_hz // gif_fps]
    x, y, w, h = cube_box(before)
    cv2.rectangle(after, (x, y), (x + w, y + h), (255, 255, 255), 2)
    cv2.putText(
        after,
        "start",
        (x + w + 8, y + h),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.6,
        (255, 255, 255),
        2,
    )
    title = "Opus 5.5: pick the cube, lift 5 cm, move it 30 mm"
    running = "Claude's code running, 1x (LLM pauses cut)"
    result = (
        f"Done: cube {summary['cube_moved']['dy_mm']:+.1f} mm in base y, "
        f"{summary['usage']['llm_calls']} LLM calls, "
        f"{summary['seconds']:.0f} s in all"
    )
    width = before.shape[1]
    frames = [np.vstack([caption(width, (title, running)), f]) for f in seen]
    frames = [frames[0]] * int(first_hold_s * gif_fps) + frames
    last = np.vstack([caption(width, (title, result)), after])
    frames += [last] * int(last_hold_s * gif_fps)
    height = frames[0].shape[0]
    # Sensor noise would make every pixel change in every frame.
    palette = (
        "hqdn3d=6:6:30:30,split[a][b];"
        "[a]palettegen=max_colors=96:stats_mode=full[p];"
        "[b][p]paletteuse=dither=none:diff_mode=rectangle"
    )
    proc = subprocess.Popen(
        f"ffmpeg -loglevel error -y -f rawvideo -pix_fmt bgr24 -s {width}x{height} -r {gif_fps} -i -".split()
        + ["-filter_complex", palette, "-loop", "0", str(out_path)],
        stdin=subprocess.PIPE,
    )
    for frame in frames:
        proc.stdin.write(frame.tobytes())
    proc.stdin.close()
    if proc.wait():
        raise SystemExit("ffmpeg failed")
    print(
        f"{out_path.relative_to(repo_dir)}: {len(frames)} frames, "
        f"{len(frames) / gif_fps:.1f} s, {out_path.stat().st_size / 1024:.0f} KiB"
    )


if __name__ == "__main__":
    main()
