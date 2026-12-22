# Purpose: issue #68, robot (operator present, arm aside only, no descent): eight RealSense measurements of one untouched bottle from the aside pose, to tell the depth noise from frame to frame apart from the bias between seatings. Lifetime: until the Task 32 rim-stop cause is settled.
#   .venv/bin/python claude_test/repeat_capx_bottle_measure.py SETUP_NAME
# ruff: noqa: E501 (claude_test waiver)
import json
import sys
import time

sys.path.insert(0, "claude_test")
import numpy as np
import verify_capx_bottle as b

out = (
    b.repo_dir
    / "docs/verification"
    / f"{b.today}_capx_bottle_rim_probe"
    / sys.argv[1]
)
out.mkdir(parents=True, exist_ok=True)
sam3 = b.make_sam3()
b.c1.go_home()
b.move_tcp(b.aside_tcp_m)
rows = []
try:
    for i in range(8):
        s = b.measure_scene(sam3, out, f"repeat{i}")
        bt = s["bottle"]
        rows.append([*bt["centre_m"], bt["top_z_m"]])
        print(i, bt["centre_m"], bt["top_z_m"])
        time.sleep(0.5)
finally:
    b.c1.go_home()
a = np.array(rows)
stats = {
    "rows": rows,
    "mean": a.mean(0).round(4).tolist(),
    "std_mm": (a.std(0) * 1000).round(1).tolist(),
    "range_mm": ((a.max(0) - a.min(0)) * 1000).round(1).tolist(),
}
(out / "repeat.json").write_text(json.dumps(stats, indent=2))
print(stats)
