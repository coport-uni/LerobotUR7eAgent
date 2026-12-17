# Purpose: take one still of the current scene from all four cameras (the
# three ceiling RTSP loopback devices and the RealSense, colour plus a
# depth view) into docs/verification/<date>_<name>/ (CLAUDE.md,
# Verification Photos). No robot connection. Keep while the CaP-X setup
# is still changing.
#   .venv/bin/python claude_test/snapshot_cameras.py [--name scene_snapshot]
import argparse
import datetime
import json
import time
from pathlib import Path

import cv2
import numpy as np
from inspect_robots_ur7e_capx.realsense import RealSenseCamera, list_serials

ceiling_cameras = {
    "top_left": "/dev/video18",
    "top_right": "/dev/video19",
    "top_mid": "/dev/video20",
}
# The loopback devices replay the last frames; read past them so the
# saved frame is current.
flush_frames = 30
realsense_wait_s = 3.0
depth_view_m = (0.3, 1.2)


def grab_ceiling(device: str) -> np.ndarray | None:
    capture = cv2.VideoCapture(device, cv2.CAP_V4L2)
    frame = None
    for _ in range(flush_frames):
        ok, image = capture.read()
        if ok:
            frame = image
    capture.release()
    return frame


def depth_view(depth_m: np.ndarray) -> np.ndarray:
    near, far = depth_view_m
    scaled = np.clip((depth_m - near) / (far - near), 0, 1)
    view = cv2.applyColorMap((255 - scaled * 255).astype(np.uint8), 2)
    view[depth_m <= 0] = 0
    return view


def main(name: str) -> None:
    today = datetime.date.today().isoformat()
    out_dir = Path(f"docs/verification/{today}_{name}")
    out_dir.mkdir(parents=True, exist_ok=True)
    report: dict = {
        "taken": datetime.datetime.now().isoformat(timespec="seconds")
    }
    for camera, device in ceiling_cameras.items():
        frame = grab_ceiling(device)
        if frame is None:
            report[camera] = f"no frame from {device}"
            print(f"{camera}: NO FRAME from {device}")
            continue
        cv2.imwrite(str(out_dir / f"{camera}.jpg"), frame)
        report[camera] = {"device": device, "size": frame.shape[1::-1]}
        print(f"{camera}: {frame.shape[1]}x{frame.shape[0]} saved")
    serials = list_serials()
    if not serials:
        report["realsense"] = "no device"
        print("realsense: NO DEVICE")
    else:
        realsense = RealSenseCamera(serials[0])
        realsense.connect()
        try:
            time.sleep(realsense_wait_s)
            frame = realsense.read()
            color = cv2.cvtColor(frame.color, cv2.COLOR_RGB2BGR)
            depth = frame.depth_m()
            cv2.imwrite(str(out_dir / "realsense_color.png"), color)
            cv2.imwrite(str(out_dir / "realsense_depth.png"), depth_view(depth))
            valid = depth[depth > 0]
            report["realsense"] = {
                "size": color.shape[1::-1],
                "valid_depth_fraction": round(valid.size / depth.size, 3),
                "median_depth_m": round(float(np.median(valid)), 3),
            }
            print(f"realsense: {report['realsense']}")
        finally:
            realsense.disconnect()
    (out_dir / "snapshot.json").write_text(json.dumps(report, indent=2))
    print(f"saved to {out_dir}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--name", default="scene_snapshot")
    main(parser.parse_args().name)
