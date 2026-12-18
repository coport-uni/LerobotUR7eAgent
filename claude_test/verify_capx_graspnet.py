# GraspNet off since 2026-12-18 (user decision): kept as the record of
# spec B3; it needs a Contact-GraspNet server started by hand.
#
# Issue #36, spec item B3: call the CaP-X Contact-GraspNet server (/plan)
# from the robot side through the capx plugin's own GraspNetClient, with
# a depth map, intrinsics and an object mask, and check that the scored
# grasps sit on the object. No robot motion.
#
# Two input sources:
#   live (default): one RealSense frame through the ur7e_capx RealSense
#     module, the object mask from the SAM3 server (plugin Sam3Client)
#     for --prompt; inputs are saved next to the results.
#   --scene FILE.npz: a saved scene with depth (m), K, seg (object ids)
#     and rgb, planned for --segment-id (pre-check with the scene that
#     ships with contact_graspnet_pytorch, converted to a plain npz).
# A grasp counts as on the object when the point between its fingertips
# (grasp origin + 0.1034 m along its approach axis, the model's gripper
# depth) projects inside the mask grown by --margin-px and lies within
# --depth-tolerance-m of the depth there.
#   .venv/bin/python claude_test/verify_capx_graspnet.py \
#       --sam3-url http://HOST:17042 --graspnet-url http://HOST:17044 \
#       --prompt "cup" [--scene FILE.npz --segment-id 4] [--suffix _x]
# Saves color.png, mask.png, grasps.png, inputs.npz, summary.json into
# docs/verification/<date>_capx_B3_graspnet<suffix>/.
import argparse
import datetime
import json
import time
from pathlib import Path

import cv2
import numpy as np
from inspect_robots_capx._servers import GraspNetClient, Sam3Client

gripper_depth_m = 0.1034  # contact_graspnet build_6d_grasp default
finger_half_width_m = 0.04
drawn_grasps = 25
mask_alpha = 0.45


def capture_live() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """RGB, aligned depth (m) and intrinsics from one RealSense frame."""
    from inspect_robots_ur7e_capx.realsense import RealSenseCamera

    camera = RealSenseCamera()
    camera.connect()
    try:
        frame = camera.read()
        intrinsics = camera.intrinsics.copy()
    finally:
        camera.disconnect()
    return frame.color, frame.depth_m(), intrinsics


def project(points: np.ndarray, k: np.ndarray) -> np.ndarray:
    """Pixel coordinates (u, v) of camera-frame points."""
    return np.column_stack(
        [
            points[:, 0] * k[0, 0] / points[:, 2] + k[0, 2],
            points[:, 1] * k[1, 1] / points[:, 2] + k[1, 2],
        ]
    )


def grasp_check(grasps, depth, k, mask, margin_px, tolerance_m) -> dict:
    """How many grasp centres lie on the object, in image and depth."""
    if len(grasps) == 0:
        return {"grasps": 0, "on_object": 0, "on_object_fraction": 0.0}
    centre = grasps[:, :3, 3] + gripper_depth_m * grasps[:, :3, 2]
    pixels = np.round(project(centre, k)).astype(int)
    grown = cv2.dilate(
        mask.astype(np.uint8),
        np.ones((2 * margin_px + 1, 2 * margin_px + 1), np.uint8),
    )
    height, width = mask.shape
    on_object = 0
    for (u, v), point in zip(pixels, centre, strict=True):
        if not (0 <= u < width and 0 <= v < height) or not grown[v, u]:
            continue
        window = depth[
            max(0, v - margin_px) : v + margin_px + 1,
            max(0, u - margin_px) : u + margin_px + 1,
        ]
        valid = window[window > 0]
        if valid.size and np.min(np.abs(valid - point[2])) <= tolerance_m:
            on_object += 1
    return {
        "grasps": int(len(grasps)),
        "on_object": on_object,
        "on_object_fraction": round(on_object / len(grasps), 3),
        "centre_depth_m_median": round(float(np.median(centre[:, 2])), 3),
    }


def draw(color_rgb, mask, grasps, scores, k) -> np.ndarray:
    """Mask in blue, the best grasps as gripper outlines by score."""
    image = cv2.cvtColor(color_rgb, cv2.COLOR_RGB2BGR)
    tint = image.copy()
    tint[mask] = (255, 120, 0)
    image = cv2.addWeighted(tint, mask_alpha, image, 1 - mask_alpha, 0)
    if len(grasps) == 0:
        return image
    order = np.argsort(scores)[::-1][:drawn_grasps]
    low, high = float(scores[order].min()), float(scores[order].max())
    for index in order:
        pose = grasps[index]
        origin, axis_x, axis_z = pose[:3, 3], pose[:3, 0], pose[:3, 2]
        centre = origin + gripper_depth_m * axis_z
        points = np.array(
            [
                origin,
                centre,
                centre - finger_half_width_m * axis_x,
                centre + finger_half_width_m * axis_x,
            ]
        )
        if np.any(points[:, 2] <= 0):
            continue
        p = np.round(project(points, k)).astype(int)
        level = (scores[index] - low) / (high - low) if high > low else 1.0
        tone = (0, int(255 * level), int(255 * (1 - level)))
        cv2.line(image, tuple(p[0]), tuple(p[1]), tone, 1, cv2.LINE_AA)
        cv2.line(image, tuple(p[2]), tuple(p[3]), tone, 2, cv2.LINE_AA)
    return image


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sam3-url", default="")
    parser.add_argument("--graspnet-url", required=True)
    parser.add_argument("--prompt", default="")
    parser.add_argument("--scene", type=Path)
    parser.add_argument("--segment-id", type=int, default=1)
    parser.add_argument("--margin-px", type=int, default=6)
    parser.add_argument("--depth-tolerance-m", type=float, default=0.03)
    parser.add_argument("--suffix", default="")
    parser.add_argument(
        "--out-dir",
        type=Path,
        help="write here instead (third-party scenes stay out of docs/)",
    )
    args = parser.parse_args()
    today = datetime.date.today().isoformat()
    out_dir = args.out_dir or Path(
        f"docs/verification/{today}_capx_B3_graspnet{args.suffix}"
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    summary: dict = {"source": "scene" if args.scene else "live"}

    if args.scene:
        scene = np.load(args.scene)
        color, depth, k = scene["rgb"], scene["depth"], scene["K"]
        mask = scene["seg"] == args.segment_id
        summary["scene"] = args.scene.name
        summary["segment_id"] = args.segment_id
    else:
        color, depth, k = capture_live()
        start = time.monotonic()
        results = Sam3Client(args.sam3_url).segment(color, args.prompt)
        summary["sam3_s"] = round(time.monotonic() - start, 2)
        if not results:
            raise SystemExit(f"SAM3 found nothing for {args.prompt!r}")
        best = max(results, key=lambda r: r["score"])
        mask = np.asarray(best["mask"], dtype=bool)
        summary["prompt"] = args.prompt
        summary["sam3_score"] = round(float(best["score"]), 3)
    summary["mask_pixels"] = int(mask.sum())
    summary["mask_valid_depth_fraction"] = round(
        float((depth[mask] > 0).mean()) if mask.any() else 0.0, 3
    )
    print(
        f"mask {summary['mask_pixels']} px, valid depth "
        f"{summary['mask_valid_depth_fraction']}"
    )

    client = GraspNetClient(args.graspnet_url)
    start = time.monotonic()
    grasps, scores = client.plan(depth, k, mask)
    summary["plan_s"] = round(time.monotonic() - start, 2)
    grasps, scores = np.asarray(grasps), np.asarray(scores)
    summary["scores"] = {
        "max": round(float(scores.max()), 3) if len(scores) else None,
        "median": round(float(np.median(scores)), 3) if len(scores) else None,
    }
    summary.update(
        grasp_check(
            grasps, depth, k, mask, args.margin_px, args.depth_tolerance_m
        )
    )
    for key, value in summary.items():
        print(f"{key}: {value}")

    cv2.imwrite(
        str(out_dir / "color.png"), cv2.cvtColor(color, cv2.COLOR_RGB2BGR)
    )
    cv2.imwrite(str(out_dir / "mask.png"), mask.astype(np.uint8) * 255)
    cv2.imwrite(
        str(out_dir / "grasps.png"), draw(color, mask, grasps, scores, k)
    )
    np.savez_compressed(
        out_dir / "inputs.npz",
        depth=depth.astype(np.float32),
        K=k,
        mask=mask,
        grasps=grasps,
        scores=scores,
    )
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2))
    print(f"saved to {out_dir}")


if __name__ == "__main__":
    main()
