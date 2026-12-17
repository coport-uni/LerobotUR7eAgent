# Purpose: confirm LeRobot 0.7.0's opencv camera reads the loopback
# devices fed by scripts/camera/setup_camera.sh, and save one frame per
# camera under docs/verification/<date>_camera_check/ (CLAUDE.md,
# Verification Photos). Keep until the ur7e_follower camera config
# is verified (A01).
import datetime
import sys
import time
from pathlib import Path

import cv2
from lerobot.cameras.opencv import OpenCVCamera, OpenCVCameraConfig

cameras = {
    "top_left": "/dev/video18",
    "top_right": "/dev/video19",
    "top_mid": "/dev/video20",
}
repo_dir = Path(__file__).resolve().parents[1]
out_dir = (
    repo_dir
    / "docs"
    / "verification"
    / f"{datetime.date.today().isoformat()}_camera_check"
)
frames_to_time = 40

out_dir.mkdir(parents=True, exist_ok=True)
failed = False
for name, device in cameras.items():
    # With the default ANY backend OpenCV picks FFMPEG for a /dev path,
    # which rejects every property set on a loopback device; V4L2
    # accepts them.
    config = OpenCVCameraConfig(
        index_or_path=Path(device),
        width=1280,
        height=720,
        fps=20,
        backend=cv2.CAP_V4L2,
    )
    camera = OpenCVCamera(config)
    try:
        camera.connect()
        start = time.perf_counter()
        for _ in range(frames_to_time):
            frame = camera.read()
        elapsed = time.perf_counter() - start
        path = out_dir / f"{name}.jpg"
        cv2.imwrite(str(path), cv2.cvtColor(frame, cv2.COLOR_RGB2BGR))
        print(
            f"{name} ({device}): shape={frame.shape} "
            f"fps={frames_to_time / elapsed:.1f} saved={path}"
        )
    except Exception as exc:
        failed = True
        print(f"{name} ({device}): FAILED {exc!r}")
    finally:
        if camera.is_connected:
            camera.disconnect()

sys.exit(1 if failed else 0)
