# Purpose: issues #29 and #31. Turns the one passing B09 trial (attempt 4 cont,
# trial 2: 752 s, three ceiling cameras side by side at 10 fps) into
#   - b09_pass_1min.mp4: 1920x1080, about 60 s, for a presentation: only
#     the robot footage (no title or end card, user feedback), each scene
#     sped up to a few seconds under one short caption;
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
# The video starts about 1 s after the RTDE log (ffmpeg start-up plus
# the camera path lag); measured by matching motion bursts.
video_offset_s = 0.8
source_fps = 10.0

# (RTDE start s, RTDE end s, seconds on screen, caption)
scenes = [
    (0, 18, 4.0, "Looks at the scene"),
    (18, 45, 5.0, "Opens the gripper, turns to the lamp"),
    (60, 165, 6.0, "Reaches out to find the lamp"),
    (170, 330, 7.5, "Touches the lamp: stop, auto-unlocked"),
    (330, 470, 6.5, "Lines up over the lamp"),
    (470, 542, 5.5, "Grasps the lamp"),
    (542, 584, 5.5, "Lifts it"),
    (584, 600, 4.5, "Carries it to the left (+y)"),
    (600, 645, 5.5, "Sets it down"),
    (645, 712, 5.0, "Releases it"),
    (712, 752, 5.0, "Done: moved about 23 mm, upright"),
]

# Video layout (1920x1080): three 640x480 camera views, one centred
# caption line under them, the playback speed above them.
video_size = (1920, 1080)
video_fps = 30
view_size = (640, 480)
views_top = 190
caption_px = 72
caption_top = 770
speed_px = 40  # smallest text, still above 36 px
# GIF layout: three 400x300 views under an 80 px caption band; 44 px
# text shows at about 30 px in an 830 px README column.
gif_view = (400, 300)
gif_band = 80
gif_text_px = 44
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


def centred(draw, y, text, face, colour, width):
    x = (width - draw.textlength(text, font=face)) / 2
    put(draw, (x, y), text, face, colour)


def video_frame(frame, scene):
    image = Image.new("RGB", video_size, (17, 17, 17))
    draw = ImageDraw.Draw(image)
    for i, view in enumerate(split_views(frame)):
        image.paste(
            Image.fromarray(view).resize(view_size),
            (i * view_size[0], views_top),
        )
    face = font(bold_font, speed_px)
    text = speed_text(scene)
    put(
        draw,
        (video_size[0] - 48 - draw.textlength(text, font=face), 100),
        text,
        face,
        (255, 210, 90),
    )
    centred(
        draw,
        caption_top,
        scene[3],
        font(bold_font, caption_px),
        "white",
        video_size[0],
    )
    return np.asarray(image)


def gif_frame(frame, scene):
    width = gif_view[0] * 3
    image = Image.new("RGB", (width, gif_view[1] + gif_band), (17, 17, 17))
    draw = ImageDraw.Draw(image)
    centred(
        draw,
        (gif_band - gif_text_px) // 2 - 4,
        scene[3],
        font(bold_font, gif_text_px),
        "white",
        width,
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
    reader = SourceReader(source)
    for scene in scenes:
        start, end, shown, _ = scene
        for k in range(int(shown * video_fps)):
            rtde_s = start + (end - start) * k / (shown * video_fps)
            image = video_frame(reader.at(rtde_s), scene)
            proc.stdin.write(image.tobytes())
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
