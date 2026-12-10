# One-off RealSense bring-up check: device info, color + depth streams,
# depth aligned to color, intrinsics, and one color/depth frame pair.
# Needs pyrealsense2 (not in the project venv yet; run from a venv that
# has it). Kept until the RealSense camera is wrapped for the embodiment.
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import pyrealsense2 as rs

default_out_dir = "docs/verification/2026-12-10_realsense_check"
resolutions = ((1280, 720), (640, 480))
frame_rate = 30
settle_frames = 30
timed_frames = 60
center_half = 10
colormap_range_m = 2.0


def print_devices() -> None:
    """Print name, serial, firmware and sensors of each device."""
    devices = rs.context().query_devices()
    print("devices:", len(devices))
    keys = (
        "name",
        "serial_number",
        "firmware_version",
        "recommended_firmware_version",
        "usb_type_descriptor",
    )
    for device in devices:
        for key in keys:
            info = getattr(rs.camera_info, key)
            if device.supports(info):
                print(f"  {key}: {device.get_info(info)}")
        for sensor in device.query_sensors():
            print("  sensor:", sensor.get_info(rs.camera_info.name))


def check_resolution(width: int, height: int, out_dir: Path) -> None:
    """Stream one resolution, print rate and depth stats, save frames."""
    pipeline = rs.pipeline()
    config = rs.config()
    config.enable_stream(
        rs.stream.color, width, height, rs.format.bgr8, frame_rate
    )
    config.enable_stream(
        rs.stream.depth, width, height, rs.format.z16, frame_rate
    )
    profile = pipeline.start(config)
    depth_scale = profile.get_device().first_depth_sensor().get_depth_scale()
    align = rs.align(rs.stream.color)
    for _ in range(settle_frames):
        pipeline.wait_for_frames()
    start = time.time()
    for _ in range(timed_frames):
        frames = align.process(pipeline.wait_for_frames())
    rate = timed_frames / (time.time() - start)
    color_frame = frames.get_color_frame()
    color = np.asanyarray(color_frame.get_data())
    raw_depth = np.asanyarray(frames.get_depth_frame().get_data())
    depth = raw_depth.astype(np.float32) * depth_scale
    pipeline.stop()

    intr = color_frame.profile.as_video_stream_profile().get_intrinsics()
    valid = depth > 0
    print(f"\n[{width}x{height}] fps={rate:.1f} depth_scale={depth_scale}")
    print(
        f"  color intrinsics fx={intr.fx:.1f} fy={intr.fy:.1f} "
        f"cx={intr.ppx:.1f} cy={intr.ppy:.1f} model={intr.model}"
    )
    print(
        f"  aligned depth valid={valid.mean() * 100:.1f}% "
        f"min={depth[valid].min():.3f} "
        f"median={np.median(depth[valid]):.3f} "
        f"max={depth[valid].max():.3f} m"
    )
    row, col = height // 2, width // 2
    center = depth[
        row - center_half : row + center_half,
        col - center_half : col + center_half,
    ]
    center = center[center > 0]
    if center.size:
        print(
            f"  center patch: median={np.median(center):.3f} m "
            f"std={center.std() * 1000:.1f} mm"
        )
    else:
        print("  center patch: no depth")

    if (width, height) == resolutions[0]:
        cv2.imwrite(str(out_dir / "rs_color.png"), color)
        scaled = cv2.convertScaleAbs(depth, alpha=255 / colormap_range_m)
        depth_view = cv2.applyColorMap(scaled, cv2.COLORMAP_JET)
        depth_view[~valid] = 0
        cv2.imwrite(str(out_dir / "rs_depth.png"), depth_view)


def main() -> None:
    out_dir = Path(sys.argv[1] if len(sys.argv) > 1 else default_out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    print_devices()
    for width, height in resolutions:
        check_resolution(width, height, out_dir)
    print("OK")


if __name__ == "__main__":
    main()
