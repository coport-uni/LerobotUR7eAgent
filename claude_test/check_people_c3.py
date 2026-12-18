# Purpose: issue #61, before committing the C3 evidence to the public
# repository: find every moment something other than the robot moved in a
# fixed-camera view, so a person can look at those frames. The ceiling
# stills and the panels of motion.mp4 are compared, at 480 x 270, with
# the median of all of them per camera; the area the arm sweeps and the
# regions redact_c3_evidence.py pixelates are left out. Writes contact sheets and hits.json; it decides nothing. (SAM3
# "person" was tried first: 2-8 s a frame, hours for 30 videos.) No robot.
#   .venv/bin/python claude_test/check_people_c3.py OUT_DIR FOLDER...
# ruff: noqa: E501 (claude_test waiver)
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from redact_c3_evidence import regions

panels = ("top_left", "top_mid", "top_right")
view = (480, 270)
samples_per_s = 2
diff_level = 30
min_blob_px = 60
# (x0, y0, x1, y1) swept by the arm in each 480 x 270 view.
arm_area = {
    "top_left": (185, 55, 395, 195),
    "top_mid": (140, 45, 300, 215),
    "top_right": (95, 30, 290, 225),
}


def panel_frames(folder):
    for path in sorted(folder.rglob("*_top_*.jpg")):
        name = path.stem.split("_", 1)[1]
        if name in panels:
            yield (
                str(path),
                name,
                cv2.resize(
                    cv2.imread(str(path)), view, interpolation=cv2.INTER_AREA
                ),
            )
    for path in sorted(folder.rglob("motion.mp4")):
        video = cv2.VideoCapture(str(path))
        step = max(1, round(video.get(cv2.CAP_PROP_FPS) / samples_per_s))
        index = 0
        while True:
            ok, image = video.read()
            if not ok:
                break
            if index % step == 0:
                for i, name in enumerate(panels):
                    yield (
                        f"{path}@{index / step / samples_per_s:.1f}s",
                        name,
                        image[:, i * view[0] : (i + 1) * view[0]].copy(),
                    )
            index += 1


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    hits, tiles, count = [], [], 0
    for folder in map(Path, sys.argv[2:]):
        everything = list(panel_frames(folder))
        count += len(everything)
        for name in panels:
            items = [(p, f) for p, n, f in everything if n == name]
            if not items:
                continue
            pick = items[:: max(1, len(items) // 150)]
            median = np.median([f for _, f in pick], axis=0).astype(np.uint8)
            x0, y0, x1, y1 = arm_area[name]
            for path, frame in items:
                a = cv2.GaussianBlur(frame, (5, 5), 0)
                b = cv2.GaussianBlur(median, (5, 5), 0)
                mask = (cv2.absdiff(a, b).max(axis=2) > diff_level).astype(
                    np.uint8
                )
                mask[y0:y1, x0:x1] = 0
                for a0, b0, a1, b1 in regions[name]:
                    mask[b0:b1, a0:a1] = 0
                _, _, stats, _ = cv2.connectedComponentsWithStats(mask)
                big = stats[1:][stats[1:, 4] >= min_blob_px]
                if not len(big):
                    continue
                x, y, w, h, area = big[big[:, 4].argmax()]
                hits.append(
                    {
                        "frame": path,
                        "camera": name,
                        "box": [int(v) for v in (x, y, w, h)],
                        "area": int(area),
                    }
                )
                tile = frame.copy()
                cv2.rectangle(tile, (x, y), (x + w, y + h), (0, 0, 255), 1)
                cv2.putText(
                    tile,
                    str(len(hits) - 1),
                    (5, 20),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    (0, 255, 255),
                    2,
                )
                tiles.append(tile)
    (out / "hits.json").write_text(json.dumps(hits, indent=1))
    np.save(out / "tiles.npy", np.array(tiles))
    print(f"{count} views checked, {len(hits)} changed outside the arm area")


if __name__ == "__main__":
    main()
