# Issue #36, spec item A2: check the RealSense module of
# inspect_robots_ur7e_capx (no robot motion). Measures the reader's frame
# rate, compares the module's intrinsics with the SDK's, and measures how
# far depth edges sit from colour edges for the aligned depth against the
# raw (unaligned) depth as a control. Saves frames and overlays into
# docs/verification/<date>_capx_A2_realsense/.
#   .venv/bin/python claude_test/verify_capx_realsense.py
import datetime
import json
import time
from pathlib import Path

import cv2
import numpy as np
import pyrealsense2 as rs
from inspect_robots_ur7e_capx.realsense import RealSenseCamera

rate_window_s = 3.0
depth_jump_m = 0.05  # a depth edge: neighbours differ by 5 cm or more
canny_low, canny_high = 50, 150
depth_view_range_m = 2.0


def color_edges(color_rgb: np.ndarray) -> np.ndarray:
    gray = cv2.cvtColor(color_rgb, cv2.COLOR_RGB2GRAY)
    return cv2.Canny(cv2.GaussianBlur(gray, (5, 5), 0), canny_low, canny_high)


def depth_edges(depth_m: np.ndarray) -> np.ndarray:
    valid = depth_m > 0
    jump_x = np.abs(np.diff(depth_m, axis=1)) > depth_jump_m
    jump_y = np.abs(np.diff(depth_m, axis=0)) > depth_jump_m
    jump_x &= valid[:, 1:] & valid[:, :-1]
    jump_y &= valid[1:, :] & valid[:-1, :]
    edges = np.zeros(depth_m.shape, dtype=bool)
    edges[:, 1:] |= jump_x
    edges[1:, :] |= jump_y
    return edges


def edge_offset_px(color_edge: np.ndarray, depth_edge: np.ndarray) -> dict:
    """Distance from each depth-edge pixel to the nearest colour edge."""
    distance = cv2.distanceTransform(
        (color_edge == 0).astype(np.uint8), cv2.DIST_L2, 5
    )
    values = distance[depth_edge]
    return {
        "depth_edge_pixels": int(values.size),
        "median_px": round(float(np.median(values)), 2),
        "p75_px": round(float(np.percentile(values, 75)), 2),
    }


def raw_depth_m() -> np.ndarray:
    """One unaligned depth frame on the depth sensor's own grid."""
    pipeline = rs.pipeline()
    config = rs.config()
    config.enable_stream(rs.stream.depth, 640, 480, rs.format.z16, 30)
    config.enable_stream(rs.stream.color, 640, 480, rs.format.rgb8, 30)
    profile = pipeline.start(config)
    scale = profile.get_device().first_depth_sensor().get_depth_scale()
    try:
        for _ in range(30):
            frames = pipeline.wait_for_frames()
        depth = np.asanyarray(frames.get_depth_frame().get_data())
        return depth.astype(np.float32) * scale
    finally:
        pipeline.stop()


def main() -> None:
    today = datetime.date.today().isoformat()
    out_dir = Path(f"docs/verification/{today}_capx_A2_realsense")
    out_dir.mkdir(parents=True, exist_ok=True)

    camera = RealSenseCamera()
    camera.connect()
    try:
        first = camera.read()
        time.sleep(rate_window_s)
        last = camera.read()
        rate = (last.number - first.number) / (
            last.timestamp_s - first.timestamp_s
        )
        frame = camera.read()
        intrinsics = camera.intrinsics
    finally:
        camera.disconnect()
    color = frame.color
    depth = frame.depth_m()
    print(f"reader rate {rate:.1f} fps over {rate_window_s:.0f} s")

    sdk = rs.pipeline()
    config = rs.config()
    config.enable_stream(rs.stream.color, 640, 480, rs.format.rgb8, 30)
    profile = sdk.start(config)
    sdk_intr = (
        profile.get_stream(rs.stream.color)
        .as_video_stream_profile()
        .get_intrinsics()
    )
    sdk.stop()
    sdk_matrix = np.array(
        [
            [sdk_intr.fx, 0, sdk_intr.ppx],
            [0, sdk_intr.fy, sdk_intr.ppy],
            [0, 0, 1],
        ]
    )
    intrinsics_match = bool(np.allclose(intrinsics, sdk_matrix))
    print(f"intrinsics equal to the SDK's: {intrinsics_match}")
    print(np.round(intrinsics, 2))

    colour_edge = color_edges(color)
    aligned = edge_offset_px(colour_edge, depth_edges(depth))
    raw = edge_offset_px(colour_edge, depth_edges(raw_depth_m()))
    print(f"aligned depth: {aligned}")
    print(f"raw depth (control): {raw}")
    valid = float((depth > 0).mean() * 100)
    print(f"valid depth {valid:.1f}%")

    bgr = cv2.cvtColor(color, cv2.COLOR_RGB2BGR)
    cv2.imwrite(str(out_dir / "color.png"), bgr)
    np.save(out_dir / "depth_m.npy", depth)
    scaled = cv2.convertScaleAbs(depth, alpha=255 / depth_view_range_m)
    view = cv2.applyColorMap(scaled, cv2.COLORMAP_JET)
    view[depth <= 0] = 0
    cv2.imwrite(str(out_dir / "depth.png"), view)
    overlay = bgr.copy()
    overlay[colour_edge > 0] = (0, 255, 0)
    overlay[depth_edges(depth)] = (0, 0, 255)
    cv2.imwrite(str(out_dir / "edges_aligned.png"), overlay)
    summary = {
        "reader_fps": round(rate, 2),
        "intrinsics": intrinsics.round(4).tolist(),
        "intrinsics_equal_sdk": intrinsics_match,
        "edge_offset_aligned": aligned,
        "edge_offset_raw_control": raw,
        "valid_depth_percent": round(valid, 1),
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2))
    print(f"saved to {out_dir}")


if __name__ == "__main__":
    main()
