# Purpose: issue #61, README hero (user request 2026-12-17): the passing
# Opus 5.5 C1 run "+x 3 cm" (xplus3_r1) as a GIF, built from the same
# captioned frames as make_c1_video.py (thinking at 8x, motion at 1x,
# fence area already blurred in motion.mp4). No robot.
#   .venv/bin/python claude_test/make_c1_readme_gif.py
# ruff: noqa: E501 (claude_test waiver)
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_c1_video as video  # noqa: E402

gif_width = 960
gif_fps = 10
out_path = video.root / "xplus3_r1" / "c1_opus_xplus3.gif"


def main():
    frames = video.clip_frames("Opus 5.5", video.root / "xplus3_r1")
    h, w = frames[0].shape[:2]
    palette = (
        f"fps={gif_fps},scale={gif_width}:-1:flags=lanczos,split[a][b];"
        "[a]palettegen=max_colors=128[p];[b][p]paletteuse=dither=bayer"
    )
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
            str(video.video_fps),
            "-i",
            "-",
            "-filter_complex",
            palette,
            "-loop",
            "0",
            str(out_path),
        ],
        stdin=subprocess.PIPE,
    )
    for frame in frames:
        proc.stdin.write(frame.tobytes())
    proc.stdin.close()
    proc.wait()
    size_kib = out_path.stat().st_size / 1024
    print(
        f"{out_path.relative_to(video.repo_dir)}: {len(frames)} frames, "
        f"{len(frames) / video.video_fps:.1f} s, {size_kib:.0f} KiB"
    )


if __name__ == "__main__":
    main()
