# Purpose: issue #70, README hero (user request 2026-12-22): the passing
# Opus 5.5 bottle trial 3 (A->B, 2026-12-21 series) as a GIF from the
# RealSense step frames the episode recorded at 20 Hz (seen_realsense.mp4
# packs them at 10 fps). Frames exist only while actions run, so the LLM's
# pauses are cut and the motion plays at 1x. The last still is the
# RealSense frame after the run (arm aside) with the bottle's start
# outlined from the SAM3 mask. No robot. Lifetime: while the README uses it.
#   .venv/bin/python claude_test/make_bottle_readme_gif.py
# ruff: noqa: E501 (claude_test waiver)
import json
import subprocess
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

repo_dir = Path(__file__).resolve().parents[1]
run_dir = repo_dir / "docs/verification/2026-12-21_capx_bottle_opus/trial03"
out_path = run_dir / "bottle_opus_trial03.gif"
font_file = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
step_hz = 20
gif_fps = 5
caption_h = 64
first_hold_s = 1.0
last_hold_s = 3.0
# The SAM3 overlay paints the bottle mask pure green over the frame.
mask_green_low, mask_green_high = (45, 120, 120), (75, 255, 255)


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


def bottle_contour(masks_image):
    """Outline of the largest green blob (the bottle mask before the run)."""
    mask = cv2.inRange(
        cv2.cvtColor(masks_image, cv2.COLOR_BGR2HSV),
        mask_green_low,
        mask_green_high,
    )
    contours, _ = cv2.findContours(
        mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )
    return max(contours, key=cv2.contourArea)


def main():
    summary = json.loads((run_dir / "summary.json").read_text())
    after = cv2.imread(str(run_dir / "after_realsense.jpg"))
    masks = cv2.imread(str(run_dir / "before_masks.jpg"))
    video = cv2.VideoCapture(str(run_dir / "seen_realsense.mp4"))
    seen = []
    while True:
        ok, frame = video.read()
        if not ok:
            break
        seen.append(frame)
    seen = seen[:: step_hz // gif_fps]
    contour = bottle_contour(masks)
    cv2.drawContours(after, [contour], -1, (255, 255, 255), 2)
    x, y, w, h = cv2.boundingRect(contour)
    cv2.putText(
        after,
        "start",
        (x + w + 8, y + h // 2),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.6,
        (255, 255, 255),
        2,
    )
    title = "Opus 5.5: move the glass bottle into the empty mount"
    running = "Claude's code running, 1x (LLM pauses cut)"
    result = (
        f"Done: seated {summary['after_offsets'][summary['target']]['xy_mm']:.1f} mm "
        f"from the mount centre, {summary['usage']['llm_calls']} LLM calls, "
        f"{summary['seconds']:.0f} s in all"
    )
    width = after.shape[1]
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
