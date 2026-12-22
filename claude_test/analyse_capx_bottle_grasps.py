# Purpose: issue #68, offline (no robot): why does the open Hand-E stop on
# the bottle above mount B while aiming within 3 mm of the measured top
# centre? For every Task 32 trial, compare the TCP at the lowest point of
# the first descent near the bottle with the bottle top centre measured
# before the trial (arm aside), and for every placed bottle the TCP at
# release with the bottle measured after. Lifetime: until the cause is
# settled on the robot.
#   .venv/bin/python claude_test/analyse_capx_bottle_grasps.py
# ruff: noqa: E501 (claude_test waiver)
import csv
import json
from pathlib import Path

import numpy as np

repo_dir = Path(__file__).resolve().parents[1]
near_bottle_m = 0.03
# A trial whose TCP stayed above this never reached the bottle (Sonnet
# trial 7 errored before descending).
descended_below_m = 0.10


def summaries():
    pattern = (
        "docs/verification/2026-12-2[12]_capx_bottle_*/trial*/summary.json"
    )
    for path in sorted(repo_dir.glob(pattern)):
        series = path.parent.parent.name.split("capx_bottle_")[1]
        yield series, path.parent, json.loads(path.read_text())


def lowest_near(trial_dir, centre):
    rows = list(csv.DictReader(open(trial_dir / "rtde.csv")))
    xy = np.array([[float(r["x_m"]), float(r["y_m"])] for r in rows])
    z = np.array([float(r["z_m"]) for r in rows])
    near = np.linalg.norm(xy - np.array(centre), axis=1) < near_bottle_m
    if not near.any():
        return None
    i = np.where(near)[0][np.argmin(z[near])]
    return xy[i], z[i]


def main():
    print(
        "Grasp attempts: lowest TCP near the bottle minus the measured top centre"
    )
    print(f"{'series':11s} {'trial':7s} mount pick  dx_mm  dy_mm  low_tcp_z")
    by_mount = {}
    for series, trial_dir, s in summaries():
        centre = s["bottle_before"].get("centre_m")
        low = centre and lowest_near(trial_dir, centre)
        if not low:
            continue
        (x, y), z = low
        if z > descended_below_m:
            continue
        dx, dy = (x - centre[0]) * 1000, (y - centre[1]) * 1000
        by_mount.setdefault((s["source"], s["pick_ok"]), []).append(dy)
        print(
            f"{series:11s} {s['trial']:7s} {s['source']:5s} {str(s['pick_ok']):5s} {dx:6.1f} {dy:6.1f}  {z:.4f}"
        )
    print("\ndy (mm) by mount and result:")
    for (mount, ok), values in sorted(by_mount.items()):
        print(
            f"  {mount} {'pick' if ok else 'fail'}: {sorted(round(float(v), 1) for v in values)}"
        )
    print(
        "\nPlaced bottles: measured top centre after minus the TCP at release"
    )
    for series, _, s in summaries():
        place = s["lift"].get("place_tcp_m")
        after = s["bottle_after"].get("centre_m")
        if s.get("place_ok") and place and after:
            print(
                f"  {series:11s} {s['trial']} into {s['target']}: dy {(after[1] - place[1]) * 1000:5.1f} mm, dx {(after[0] - place[0]) * 1000:5.1f} mm"
            )


if __name__ == "__main__":
    main()
