# Purpose: issue #61: the operator worked beside the cell during the C3
# series and shows up at the edges of the ceiling views. Before the
# evidence goes to the public repository, pixelate those edge regions in
# every ceiling still, hold_frame.jpg and motion.mp4, the same way in
# every trial, and pack the seen_realsense_*.jpg step frames into
# seen_realsense.mp4. Originals are moved to ARCHIVE, never deleted. The
# arm, the mat and the cube lie outside the regions. No robot.
#   .venv/bin/python claude_test/redact_c3_evidence.py ARCHIVE FOLDER...
# ruff: noqa: E501 (claude_test waiver)
import shutil
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

view = (480, 270)
mosaic = 24
panels = ("top_left", "top_mid", "top_right")
# Stills that hold the three ceiling panels side by side: C3's hold frame
# and the bottle task's (issue #68) frame at the top of the lift.
row_stills = ("hold_frame.jpg", "lift_frame.jpg")
# (x0, y0, x1, y1) in a 480 x 270 view.
regions = {
    "top_left": ((295, 0, 480, 50), (360, 0, 480, 88)),
    "top_mid": ((0, 0, 102, 112), (412, 80, 480, 270), (325, 200, 480, 270)),
    "top_right": ((0, 165, 98, 270),),
}


def pixelate(image, name):
    height, width = image.shape[:2]
    sx, sy = width / view[0], height / view[1]
    for x0, y0, x1, y1 in regions[name]:
        a, b, c, d = (round(v) for v in (x0 * sx, y0 * sy, x1 * sx, y1 * sy))
        part = image[b:d, a:c]
        cells = (
            max(1, round((x1 - x0) / mosaic)),
            max(1, round((y1 - y0) / mosaic)),
        )
        small = cv2.resize(part, cells, interpolation=cv2.INTER_AREA)
        image[b:d, a:c] = cv2.resize(
            small, (c - a, d - b), interpolation=cv2.INTER_NEAREST
        )
    return image


def pixelate_row(image):
    for i, name in enumerate(panels):
        part = image[:, i * view[0] : (i + 1) * view[0]]
        part[:] = pixelate(part.copy(), name)
    return image


def stash(path, archive, root):
    target = archive / path.relative_to(root)
    if target.exists():
        raise SystemExit(f"{target} exists; already redacted?")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(path, target)
    return target


def redact_video(source, target):
    video = cv2.VideoCapture(str(source))
    fps = video.get(cv2.CAP_PROP_FPS)
    size = f"{view[0] * len(panels)}x{view[1]}"
    proc = subprocess.Popen(
        f"ffmpeg -loglevel error -y -f rawvideo -pix_fmt bgr24 -s {size} -r {fps} -i - -c:v libx264 -crf 30 -pix_fmt yuv420p".split()
        + [str(target)],
        stdin=subprocess.PIPE,
    )
    count = 0
    while True:
        ok, frame = video.read()
        if not ok:
            break
        proc.stdin.write(pixelate_row(np.ascontiguousarray(frame)).tobytes())
        count += 1
    proc.stdin.close()
    if proc.wait():
        raise SystemExit(f"ffmpeg failed for {target}")
    return count


def main():
    archive = Path(sys.argv[1])
    stills = videos = packed = 0
    for folder in map(Path, sys.argv[2:]):
        root = folder.parent
        for path in sorted(folder.rglob("*.jpg")):
            # "before_top_mid" and a bare "top_mid" both name a panel.
            name = (
                path.stem
                if path.stem in panels
                else path.stem.split("_", 1)[-1]
            )
            if path.name.startswith("seen_realsense_"):
                if not (path.parent / "seen_realsense.mp4").exists():
                    raise SystemExit(f"{path.parent}: pack the frames first")
                stash(path, archive, root)
                packed += 1
            elif name in panels or path.name in row_stills:
                source = stash(path, archive, root)
                image = cv2.imread(str(source))
                image = (
                    pixelate(image, name)
                    if name in panels
                    else pixelate_row(image)
                )
                cv2.imwrite(str(path), image, [cv2.IMWRITE_JPEG_QUALITY, 88])
                stills += 1
        for path in sorted(folder.rglob("motion.mp4")):
            redact_video(stash(path, archive, root), path)
            videos += 1
    print(
        f"{stills} stills, {videos} videos pixelated; {packed} step frames archived"
    )


if __name__ == "__main__":
    main()
