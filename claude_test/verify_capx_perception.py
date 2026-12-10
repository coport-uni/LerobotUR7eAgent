# Issue #36, spec item B2: grab one RealSense frame (color + aligned
# depth), send it to the CaP-X SAM3 server's /segment endpoint from the
# robot side, and save the frame, the depth and a mask overlay per text
# prompt into docs/verification/<date>_capx_B2_sam3/. No robot motion.
# Run from a venv with pyrealsense2, opencv and requests:
#   python claude_test/verify_capx_perception.py --sam3-url http://HOST:17042
import argparse
import base64
import datetime
import json
import time
from pathlib import Path

import cv2
import numpy as np
import pyrealsense2 as rs
import requests

frame_size = (640, 480)
frame_rate = 30
settle_frames = 30
default_prompts = ("robot arm", "gripper", "small bottle")
top_masks = 3
overlay_alpha = 0.5
mask_colors = ((0, 0, 255), (0, 255, 0), (255, 0, 0))
depth_view_range_m = 2.0
request_timeout_s = 60


def capture() -> tuple[np.ndarray, np.ndarray, dict]:
    """Return one BGR frame, its aligned depth in metres and intrinsics."""
    pipeline = rs.pipeline()
    config = rs.config()
    config.enable_stream(
        rs.stream.color, *frame_size, rs.format.bgr8, frame_rate
    )
    config.enable_stream(
        rs.stream.depth, *frame_size, rs.format.z16, frame_rate
    )
    profile = pipeline.start(config)
    depth_scale = profile.get_device().first_depth_sensor().get_depth_scale()
    align = rs.align(rs.stream.color)
    try:
        for _ in range(settle_frames):
            pipeline.wait_for_frames()
        frames = align.process(pipeline.wait_for_frames())
        color_frame = frames.get_color_frame()
        color = np.asanyarray(color_frame.get_data()).copy()
        raw = np.asanyarray(frames.get_depth_frame().get_data())
        depth = raw.astype(np.float32) * depth_scale
        intr = color_frame.profile.as_video_stream_profile().get_intrinsics()
    finally:
        pipeline.stop()
    intrinsics = {
        "fx": intr.fx,
        "fy": intr.fy,
        "cx": intr.ppx,
        "cy": intr.ppy,
        "width": intr.width,
        "height": intr.height,
    }
    return color, depth, intrinsics


def segment(url: str, color_bgr: np.ndarray, prompt: str) -> tuple[list, float]:
    """Call /segment and return decoded results and the round-trip time."""
    ok, png = cv2.imencode(".png", color_bgr)
    if not ok:
        raise RuntimeError("PNG encoding failed")
    body = {
        "image_base64": base64.b64encode(png.tobytes()).decode(),
        "text_prompt": prompt,
    }
    start = time.time()
    response = requests.post(
        f"{url}/segment", json=body, timeout=request_timeout_s
    )
    elapsed = time.time() - start
    response.raise_for_status()
    results = []
    for item in response.json()["results"]:
        mask = np.frombuffer(
            base64.b64decode(item["mask_base64"]), dtype=np.uint8
        ).reshape(item["shape"])
        results.append({"mask": mask.astype(bool), **item})
    return results, elapsed


def overlay(color_bgr: np.ndarray, results: list, prompt: str) -> np.ndarray:
    """Draw the top masks and boxes with their scores."""
    view = color_bgr.copy()
    for index, item in enumerate(results[:top_masks]):
        tint = np.zeros_like(view)
        tint[item["mask"]] = mask_colors[index]
        view = cv2.addWeighted(view, 1.0, tint, overlay_alpha, 0)
        x1, y1, x2, y2 = (int(v) for v in item["box"])
        cv2.rectangle(view, (x1, y1), (x2, y2), mask_colors[index], 2)
        cv2.putText(
            view,
            f"{item['score']:.2f}",
            (x1, max(y1 - 6, 12)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            mask_colors[index],
            1,
            cv2.LINE_AA,
        )
    cv2.putText(
        view,
        f"prompt: {prompt}",
        (8, 20),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.6,
        (255, 255, 255),
        2,
        cv2.LINE_AA,
    )
    return view


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sam3-url", required=True)
    parser.add_argument("--prompts", nargs="+", default=list(default_prompts))
    parser.add_argument("--out-dir", default=None)
    args = parser.parse_args()

    today = datetime.date.today().isoformat()
    out_dir = Path(args.out_dir or f"docs/verification/{today}_capx_B2_sam3")
    out_dir.mkdir(parents=True, exist_ok=True)

    color, depth, intrinsics = capture()
    cv2.imwrite(str(out_dir / "input_color.png"), color)
    np.save(out_dir / "input_depth_m.npy", depth)
    scaled = cv2.convertScaleAbs(depth, alpha=255 / depth_view_range_m)
    depth_view = cv2.applyColorMap(scaled, cv2.COLORMAP_JET)
    depth_view[depth <= 0] = 0
    cv2.imwrite(str(out_dir / "input_depth.png"), depth_view)

    summary = {"intrinsics": intrinsics, "prompts": {}}
    for prompt in args.prompts:
        results, elapsed = segment(args.sam3_url, color, prompt)
        scores = [round(item["score"], 3) for item in results[:top_masks]]
        print(
            f"{prompt!r}: {len(results)} masks, top scores {scores}, "
            f"round trip {elapsed:.2f} s"
        )
        name = prompt.replace(" ", "_")
        cv2.imwrite(
            str(out_dir / f"mask_{name}.png"), overlay(color, results, prompt)
        )
        summary["prompts"][prompt] = {
            "masks": len(results),
            "top_scores": scores,
            "top_boxes": [item["box"] for item in results[:top_masks]],
            "round_trip_s": round(elapsed, 3),
        }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2))
    print(f"saved to {out_dir}")


if __name__ == "__main__":
    main()
