# Compare cube-centre estimators against the TCP that had just placed the
# cube (C3 trials 1, 3, 4): the closed fingers centre the cube in base y,
# so the TCP y after the run is the cube's true y. One-off analysis for
# the trial 5 clearance fix; kept as the record of how the notes' advice
# was chosen.
import json
import os
import sys
from pathlib import Path

import cv2
import numpy as np

repo = Path(__file__).resolve().parents[1]
pick = repo / "docs/verification/2026-12-18_capx_C3_pick"
extrinsics = np.array(
    json.loads(
        (repo / "docs/calibration/realsense_camera_to_base.json").read_text()
    )["camera_to_base"]
)
cube_m = 0.040


def base_points(color_path, depth_path, sam3):
    color = cv2.cvtColor(cv2.imread(str(color_path)), cv2.COLOR_BGR2RGB)
    data = np.load(depth_path)
    depth, k = data["depth"], data["K"]
    best = max(sam3.segment(color, "orange cube"), key=lambda r: r["score"])
    mask = np.asarray(best["mask"], dtype=bool)
    vs, us = np.nonzero(mask & (depth > 0))
    z = depth[vs, us]
    cam = np.stack(
        [
            (us - k[0, 2]) * z / k[0, 0],
            (vs - k[1, 2]) * z / k[1, 1],
            z,
            np.ones_like(z),
        ]
    )
    return (extrinsics @ cam)[:3].T, float(best["score"])


def estimators(base):
    top_z = np.percentile(base[:, 2], 95)
    out = {}
    for band in (0.003, 0.008):
        top = base[base[:, 2] >= top_z - band]
        y = top[:, 1]
        (cx, cy), _, _ = cv2.minAreaRect(top[:, :2].astype(np.float32))
        lo, hi = np.percentile(y, [2, 98])
        out[f"median_b{band * 1000:.0f}"] = np.median(y)
        out[f"mean_b{band * 1000:.0f}"] = np.mean(y)
        out[f"rect_b{band * 1000:.0f}"] = cy
        out[f"mid2_98_b{band * 1000:.0f}"] = (lo + hi) / 2
        out[f"far_minus_half_b{band * 1000:.0f}"] = hi - cube_m / 2
        out[f"span_b{band * 1000:.0f}_mm"] = (hi - lo) * 1000
    return out


def main():
    if os.environ.get("IP"):
        os.environ.setdefault(
            "CAPX_SAM3_URL", f"http://{os.environ['IP']}:17042"
        )
    sys.path.insert(0, str(repo / "external/inspect-robots/plugins"))
    from inspect_robots_capx._servers import Sam3Client

    sam3 = Sam3Client(os.environ["CAPX_SAM3_URL"])
    results = json.loads((pick / "results.json").read_text())
    table = {}
    for trial in results:
        tcp = (trial.get("cleanup") or {}).get("tcp_after_run_m")
        folder = pick / trial["trial"]
        if not tcp or not (folder / "after_realsense.jpg").exists():
            continue
        base, score = base_points(
            folder / "after_realsense.jpg", folder / "depth_after.npz", sam3
        )
        est = estimators(base)
        row = {
            key: (
                round(value, 1)
                if key.endswith("_mm")
                else round((value - tcp[1]) * 1000, 1)
            )
            for key, value in est.items()
        }
        table[trial["trial"]] = {"score": round(score, 3), **row}
        print(trial["trial"], "tcp y", tcp[1], table[trial["trial"]])
    keys = [k for k in next(iter(table.values())) if k != "score"]
    print("mean error (mm, estimate - TCP y):")
    for key in keys:
        if key.endswith("_mm"):
            continue
        errors = [row[key] for row in table.values()]
        print(f"  {key:22s} {np.mean(errors):+6.1f}  {errors}")
    (pick / "cube_centre_estimators.json").write_text(
        json.dumps(table, indent=2) + "\n"
    )


if __name__ == "__main__":
    main()
