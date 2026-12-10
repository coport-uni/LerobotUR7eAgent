# Issue #36, spec A2 distance check, board-based (user choice 2026-12-10,
# instead of a tape measure): the printed ChArUco board lies in the
# RealSense view; PnP on its known squares gives every interior corner's
# camera-frame position, and the aligned depth at that corner pixel must
# agree within 2 % (spec A2). No robot motion.
#
# Measure one printed square with a ruler first: printer scaling changes
# the 38 mm and PnP distance scales with it.
#   .venv/bin/python claude_test/verify_capx_board_depth.py --square-mm 38.0
# Saves color.png, overlay.png (corners coloured by error), depth npz and
# summary.json into docs/verification/<date>_capx_A2_board/.
import argparse
import datetime
import json
import time
from pathlib import Path

import cv2
import numpy as np
from inspect_robots_ur7e_capx.calibration import make_board
from inspect_robots_ur7e_capx.realsense import RealSenseCamera

depth_frames = 15
window_px = 3  # half size of the depth window around each corner
tolerance = 0.02  # spec A2: distance error within 2 %


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--square-mm", type=float, default=38.0)
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=480)
    args = parser.parse_args()
    today = datetime.date.today().isoformat()
    out_dir = Path(f"docs/verification/{today}_capx_A2_board")
    out_dir.mkdir(parents=True, exist_ok=True)

    board = make_board(args.square_mm / 1000)
    camera = RealSenseCamera(width=args.width, height=args.height)
    camera.connect()
    try:
        stack, color = [], None
        for _ in range(depth_frames):
            time.sleep(1 / 30)
            frame = camera.read()
            stack.append(frame.depth_m())
            color = frame.color
        k, dist = camera.intrinsics, camera.distortion
    finally:
        camera.disconnect()
    depth_stack = np.stack(stack)
    depth = np.median(np.where(depth_stack > 0, depth_stack, np.nan), 0)

    gray = cv2.cvtColor(color, cv2.COLOR_RGB2GRAY)
    corners, ids, _, _ = cv2.aruco.CharucoDetector(board).detectBoard(gray)
    if ids is None or len(ids) < 6:
        print("board not found (fewer than 6 corners); nothing measured")
        cv2.imwrite(
            str(out_dir / "color_not_found.png"),
            cv2.cvtColor(color, cv2.COLOR_RGB2BGR),
        )
        return
    object_points, image_points = board.matchImagePoints(corners, ids)
    ok, rvec, tvec = cv2.solvePnP(object_points, image_points, k, dist)
    rotation = cv2.Rodrigues(rvec)[0]
    camera_points = object_points.reshape(-1, 3) @ rotation.T + tvec.ravel()
    projected = cv2.projectPoints(object_points, rvec, tvec, k, dist)[0]
    reprojection_px = float(
        np.mean(
            np.linalg.norm(
                projected.reshape(-1, 2) - image_points.reshape(-1, 2), axis=1
            )
        )
    )

    rows = []
    for (u, v), point in zip(
        image_points.reshape(-1, 2), camera_points, strict=True
    ):
        x, y = int(round(u)), int(round(v))
        patch = depth[
            y - window_px : y + window_px + 1, x - window_px : x + window_px + 1
        ]
        measured = float(np.nanmedian(patch)) if np.isfinite(patch).any() else 0
        rows.append((u, v, float(point[2]), measured))
    table = np.array(rows)
    valid = table[:, 3] > 0
    relative = (table[valid, 3] - table[valid, 2]) / table[valid, 2]
    result = {
        "square_mm": args.square_mm,
        "resolution": [args.width, args.height],
        "corners": int(len(table)),
        "corners_with_depth": int(valid.sum()),
        "reprojection_px": round(reprojection_px, 3),
        "board_distance_m": round(float(np.linalg.norm(tvec)), 4),
        "pnp_z_m_median": round(float(np.median(table[:, 2])), 4),
        "depth_z_m_median": round(float(np.median(table[valid, 3])), 4),
        "relative_error_median_pct": round(float(np.median(relative)) * 100, 2),
        "relative_error_abs_max_pct": round(
            float(np.max(np.abs(relative))) * 100, 2
        ),
    }
    result["pass_2pct"] = bool(
        abs(result["relative_error_median_pct"]) <= tolerance * 100
    )
    for key, value in result.items():
        print(f"{key}: {value}")

    bgr = cv2.cvtColor(color, cv2.COLOR_RGB2BGR)
    cv2.imwrite(str(out_dir / "color.png"), bgr)
    overlay = bgr.copy()
    for (u, v, pnp_z, measured), ok_depth in zip(table, valid, strict=True):
        error = abs(measured - pnp_z) / pnp_z if ok_depth else 1.0
        tone = (0, 200, 0) if error <= tolerance else (0, 0, 255)
        cv2.circle(overlay, (int(u), int(v)), 4, tone, -1)
    cv2.putText(
        overlay,
        f"median {result['relative_error_median_pct']} %  "
        f"z {result['pnp_z_m_median']} m (PnP) / "
        f"{result['depth_z_m_median']} m (depth)",
        (10, 25),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.6,
        (0, 255, 255),
        2,
    )
    cv2.imwrite(str(out_dir / "overlay.png"), overlay)
    np.savez_compressed(out_dir / "depth.npz", depth=depth)
    (out_dir / "summary.json").write_text(json.dumps(result, indent=2))
    print(f"saved to {out_dir}")


if __name__ == "__main__":
    main()
