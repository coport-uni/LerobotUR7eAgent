# Purpose: issue #29. Turns the one passing B09 trial (attempt 4 cont,
# trial 2: 752 s, three ceiling cameras side by side at 10 fps) into
#   - b09_pass_1min.mp4: 1920x1080, about 60 s, for a presentation; each
#     scene is sped up to a few seconds and captioned in one line;
#   - b09_pass.gif: a short GIF of the same scenes for the README.
# Scene boundaries come from the 50 Hz RTDE log (tcp.csv) and the
# agent's moves in transcript.txt (motion bursts matched in order).
# Text sizes: 18 pt on a full-screen 1080p slide is 36 px, so no video
# text is smaller than 36 px; the GIF's text is at least 24 px (18 pt
# at 96 dpi) at GitHub's ~830 px README column width.
# No robot access. Run: .venv/bin/python claude_test/make_b09_video.py
import subprocess
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

repo_dir = Path(__file__).resolve().parents[1]
trial_dir = (
    repo_dir
    / "docs/verification"
    / "2026-12-01_B09_agent_pick_place_attempt4_calls80_recover_cont"
    / "trial02"
)
source = trial_dir / "trial02.mp4"
bold_font = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
plain_font = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
# The video starts about 1 s after the RTDE log (ffmpeg start-up plus
# the camera path lag); measured by matching motion bursts.
video_offset_s = 0.8
source_fps = 10.0
camera_names = ("top_left", "top_mid", "top_right")
run_s = 752.0

# (RTDE start s, RTDE end s, seconds on screen, caption)
scenes = [
    (0, 18, 3.0, "Start at home: the agent looks at the three cameras"),
    (18, 45, 4.0, "Opens the gripper and turns toward the lamp"),
    (60, 165, 5.5, "Reaches out and lowers the arm to learn the geometry"),
    (170, 330, 7.0, "Fingers touch the lamp: protective stop, auto-unlocked"),
    (330, 470, 6.0, "Lines up over the neck, steps down 3 cm at a time"),
    (470, 542, 5.0, "Closes the gripper on the neck: it holds at 60 % open"),
    (542, 584, 5.0, "Lifts the lamp 3-5 cm off the table"),
    (584, 600, 4.0, "Turns joint 1 by +2.2 deg: the lamp moves toward +y"),
    (600, 645, 5.0, "Lowers the lamp back onto the table"),
    (645, 712, 4.5, "Opens the gripper to release it"),
    (712, 752, 5.0, "Lifts away: lamp upright, about 23 mm to the left"),
]
title_s, end_s = 3.0, 4.0

# Video layout (1920x1080): caption band, three 624x468 views, footer.
video_size = (1920, 1080)
video_fps = 30
view_size = (624, 468)
view_gap = 24
views_top = 250
caption_px = 54
small_px = 40  # every other text, still above 36 px
# GIF layout: three 400x300 views under a 72 px caption band; 36 px
# text shows at about 25 px in an 830 px README column.
gif_view = (400, 300)
gif_band = 72
gif_text_px = 36
gif_fps = 8
gif_scenes = range(4, len(scenes))
gif_seconds = 2.2


def font(path, size):
    return ImageFont.truetype(path, size)


def put(draw, xy, text, face, colour):
    draw.text(xy, text, fill=colour, font=face)


def speed_text(scene):
    start, end, shown, _ = scene
    return f"x{(end - start) / shown:.0f} speed"


def clock(seconds):
    return f"{int(seconds // 60)}:{int(seconds % 60):02d}"


class SourceReader:
    """Sequential reader: frames are only ever asked for in order."""

    def __init__(self, path):
        self.cap = cv2.VideoCapture(str(path))
        self.index, self.frame = -1, None

    def at(self, rtde_s):
        wanted = int(round((rtde_s + video_offset_s) * source_fps))
        while self.index < wanted:
            ok, frame = self.cap.read()
            if not ok:
                break
            self.index, self.frame = self.index + 1, frame
        return self.frame


def split_views(frame):
    width = frame.shape[1] // 3
    return [
        cv2.cvtColor(frame[:, i * width : (i + 1) * width], cv2.COLOR_BGR2RGB)
        for i in range(3)
    ]


def card(lines):
    image = Image.new("RGB", video_size, (17, 17, 17))
    draw = ImageDraw.Draw(image)
    y = 380
    for text, size, colour in lines:
        face = font(bold_font, size)
        width = draw.textlength(text, font=face)
        put(draw, ((video_size[0] - width) / 2, y), text, face, colour)
        y += int(size * 1.6)
    return np.asarray(image)


def video_frame(frame, number, scene, rtde_s):
    image = Image.new("RGB", video_size, (17, 17, 17))
    draw = ImageDraw.Draw(image)
    put(
        draw,
        (48, 40),
        f"Step {number} / {len(scenes)}",
        font(plain_font, small_px),
        (160, 200, 255),
    )
    put(draw, (48, 110), scene[3], font(bold_font, caption_px), "white")
    for i, view in enumerate(split_views(frame)):
        x = i * (view_size[0] + view_gap)
        image.paste(Image.fromarray(view).resize(view_size), (x, views_top))
        put(
            draw,
            (x + 12, views_top + view_size[1] + 14),
            camera_names[i],
            font(plain_font, small_px),
            (190, 190, 190),
        )
    footer = 1080 - 120
    put(
        draw,
        (48, footer),
        f"{speed_text(scene)}   robot time {clock(rtde_s)} / {clock(run_s)}",
        font(bold_font, small_px),
        (255, 210, 90),
    )
    right = "Claude Sonnet 5.5 agent, real UR7e"
    face = font(plain_font, small_px)
    put(
        draw,
        (1920 - 48 - draw.textlength(right, font=face), footer),
        right,
        face,
        (190, 190, 190),
    )
    return np.asarray(image)


def gif_frame(frame, scene):
    width = gif_view[0] * 3
    image = Image.new("RGB", (width, gif_view[1] + gif_band), (17, 17, 17))
    draw = ImageDraw.Draw(image)
    put(
        draw,
        (14, (gif_band - gif_text_px) // 2 - 2),
        scene[3],
        font(bold_font, gif_text_px),
        "white",
    )
    for i, view in enumerate(split_views(frame)):
        image.paste(
            Image.fromarray(view).resize(gif_view), (i * gif_view[0], gif_band)
        )
    return np.asarray(image)


def encoder(path, size, fps):
    return subprocess.Popen(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            f"{size[0]}x{size[1]}",
            "-r",
            str(fps),
            "-i",
            "-",
            "-c:v",
            "libx264",
            "-preset",
            "slow",
            "-crf",
            "20",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(path),
        ],
        stdin=subprocess.PIPE,
    )


def make_video(path):
    proc = encoder(path, video_size, video_fps)
    title = card(
        [
            ("An LLM agent picks up a lamp and moves it", 64, "white"),
            (
                "Claude Sonnet 5.5 driving a real UR7e through LeRobot",
                44,
                (190, 190, 190),
            ),
            (
                "Inspect Robots ur7e_agent, B09 trial: 12.5 min shown in 1 min",
                40,
                (190, 190, 190),
            ),
        ]
    )
    for _ in range(int(title_s * video_fps)):
        proc.stdin.write(title.tobytes())
    reader = SourceReader(source)
    for number, scene in enumerate(scenes, 1):
        start, end, shown, _ = scene
        for k in range(int(shown * video_fps)):
            rtde_s = start + (end - start) * k / (shown * video_fps)
            image = video_frame(reader.at(rtde_s), number, scene, rtde_s)
            proc.stdin.write(image.tobytes())
    end_card = card(
        [
            ("Done: lamp moved about 23 mm, standing upright", 60, "white"),
            (
                "47 LLM calls, 5 protective stops unlocked, $0.92 API cost",
                44,
                (190, 190, 190),
            ),
            (
                "1 pass in 9 B09 trials (3 x 3: Sonnet 40 / Sonnet 80 / "
                "Haiku 80 calls)",
                40,
                (190, 190, 190),
            ),
        ]
    )
    for _ in range(int(end_s * video_fps)):
        proc.stdin.write(end_card.tobytes())
    proc.stdin.close()
    proc.wait()


def make_gif(path):
    # Intermediate H.264 file for the palette pass, kept out of the repo.
    staging = Path("/tmp") / f"{path.stem}.staging.mp4"
    size = (gif_view[0] * 3, gif_view[1] + gif_band)
    proc = encoder(staging, size, gif_fps)
    reader = SourceReader(source)
    for index in gif_scenes:
        scene = scenes[index]
        start, end, _, _ = scene
        frames = int(gif_seconds * gif_fps)
        for k in range(frames):
            rtde_s = start + (end - start) * k / frames
            proc.stdin.write(gif_frame(reader.at(rtde_s), scene).tobytes())
    proc.stdin.close()
    proc.wait()
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(staging),
            "-vf",
            "split[a][b];[a]palettegen=max_colors=128[p];"
            "[b][p]paletteuse=dither=bayer:bayer_scale=4",
            "-loop",
            "0",
            str(path),
        ],
        check=True,
    )


def check_caption_widths():
    """Every caption must fit on one line in the video and the GIF."""
    video_face = font(bold_font, caption_px)
    gif_face = font(bold_font, gif_text_px)
    for _, _, _, text in scenes:
        if video_face.getlength(text) > video_size[0] - 2 * 48:
            raise ValueError(f"caption too wide for the video: {text}")
        if gif_face.getlength(text) > gif_view[0] * 3 - 2 * 14:
            raise ValueError(f"caption too wide for the GIF: {text}")


def main():
    check_caption_widths()
    make_video(trial_dir / "b09_pass_1min.mp4")
    make_gif(trial_dir / "b09_pass.gif")
    for name in ("b09_pass_1min.mp4", "b09_pass.gif"):
        path = trial_dir / name
        size_mb = path.stat().st_size / 1e6
        print(f"{path.relative_to(repo_dir)}: {size_mb:.1f} MB")


if __name__ == "__main__":
    main()
